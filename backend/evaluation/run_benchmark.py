"""Evaluation benchmark runner for the AI Medical document analysis pipeline."""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import Settings  # noqa: E402
from app.schemas.analysis import (  # noqa: E402
    MedicalDrawingExplanation,
    RawExtractedDiagram,
    RawExtractedMedicine,
    RawExtractedTest,
    RawVLMExtraction,
    ReferenceRange,
    RereadPrescriptionPass,
)
from app.services.analysis_pipeline import run_document_analysis  # noqa: E402
from app.services.schedule_parser import parse_schedule  # noqa: E402
from app.services.upload_validator import validate_upload_bytes  # noqa: E402
from app.services.vision_adapter import BaseVisionProvider, get_vision_provider  # noqa: E402
from datasets.synthetic.generate_samples import DEFAULT_OUTPUT_DIR, generate_samples  # noqa: E402

SchemaT = TypeVar("SchemaT", bound=BaseModel)
RESULTS_DIR = Path(__file__).resolve().parent / "results"


class MockBenchmarkVisionProvider(BaseVisionProvider):
    """Offline mock vision provider driven by synthetic ground-truth metadata for CI/local benchmarks."""

    provider_name = "mock"
    model_name = "mock-benchmark-v1"

    def __init__(self) -> None:
        self.current_entry: dict[str, Any] = {}
        self.last_used_provider = self.provider_name
        self.last_used_model = self.model_name

    def is_configured(self) -> bool:
        return True

    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        entry = self.current_entry
        if schema is RereadPrescriptionPass:
            meds = [
                RawExtractedMedicine(
                    name=m["medicine_name"],
                    dosage=m.get("dosage"),
                    frequency=m.get("frequency"),
                    duration=m.get("duration"),
                    readability="clear" if m.get("dosage") else "unreadable",
                    source_text=f"{m['medicine_name']} {m.get('dosage') or ''}".strip(),
                ).model_dump()
                for m in entry.get("expected_medicines", [])
            ]
            return schema.model_validate({"medicines": meds, "notes": []})

        doc_type = entry.get("document_type", "unknown")
        is_page2 = "Page number: 2" in prompt
        mapped_type = (
            "medical_report"
            if doc_type == "report"
            else ("prescription" if doc_type == "prescription" else "diagram")
        )
        tests = (
            []
            if is_page2
            else [
                RawExtractedTest(
                    name=t["test_name"],
                    value=t["value"],
                    unit=t.get("unit"),
                    reference_range=(
                        ReferenceRange(lower=t["ref_low"], upper=t["ref_high"])
                        if t.get("ref_low") is not None and t.get("ref_high") is not None
                        else None
                    ),
                    source_text=f"{t['test_name']} {t['value']} {t.get('unit', '')}".strip(),
                    readability="clear",
                )
                for t in entry.get("expected_tests", [])
            ]
        )
        medicines = [
            RawExtractedMedicine(
                name=m["medicine_name"],
                dosage=m.get("dosage"),
                frequency=m.get("frequency"),
                duration=m.get("duration"),
                readability="clear" if m.get("dosage") else "unreadable",
                source_text=f"{m['medicine_name']} {m.get('dosage') or ''} {m.get('frequency') or ''}".strip(),
            )
            for m in entry.get("expected_medicines", [])
        ]
        diagrams = (
            [
                RawExtractedDiagram(
                    diagram_type="flowchart",
                    title="Synthetic Diagram",
                    labels=["Node A", "Node B"],
                    educational_description="Educational synthetic diagram.",
                )
            ]
            if doc_type == "diagram"
            else []
        )
        extraction = RawVLMExtraction(
            document_type=mapped_type,
            language_detected="English",
            tests=tests,
            medicines=medicines,
            diagrams=diagrams,
            drawing_explanation=(
                MedicalDrawingExplanation(
                    what_is_shown=entry.get("expected_text", "Synthetic diagram"),
                    possible_condition="Synthetic educational illustration.",
                    how_it_develops="Educational flow diagram.",
                    symptoms="Informational only.",
                    patient_next_steps="Discuss with your healthcare provider.",
                    treatment_options="Educational overview only.",
                    simple_summary=entry.get("expected_text", "Synthetic diagram"),
                    educational_illustration_description="Synthetic diagram",
                )
                if doc_type == "diagram"
                else None
            ),
            summary=entry.get("expected_text", "Synthetic sample"),
        )
        return schema.model_validate(extraction.model_dump())

    async def generate_structured_text(self, prompt: str, schema: type[SchemaT]) -> SchemaT:
        return schema.model_validate({})


def _map_doc_type(raw_type: str) -> str:
    if raw_type in ("medical_report", "report"):
        return "report"
    if raw_type in ("medical_diagram", "diagram"):
        return "diagram"
    return raw_type


def _fuzzy_ratio(a: str | None, b: str | None) -> float:
    return SequenceMatcher(None, (a or "").strip().lower(), (b or "").strip().lower()).ratio()


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def _latency_summary(vals: list[float]) -> dict[str, float]:
    if not vals:
        return {"mean": 0.0, "p50": 0.0, "p95": 0.0}
    s = sorted(vals)
    return {
        "mean": round(statistics.mean(s), 2),
        "p50": round(_percentile(s, 50), 2),
        "p95": round(_percentile(s, 95), 2),
    }


def _select_samples(
    manifest: list[dict[str, Any]],
    limit: int | None,
    seed: int,
) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    if limit is None:
        return manifest
    if limit == 30:
        reports = [m for m in manifest if m["file"].startswith("report_")]
        rxs = [m for m in manifest if m["file"].startswith("rx_")]
        diags = [m for m in manifest if m["file"].startswith("diagram_")]
        pdfs = [m for m in manifest if m["file"].startswith("multipage_")]
        selected = (
            rng.sample(reports, min(10, len(reports)))
            + rng.sample(rxs, min(10, len(rxs)))
            + rng.sample(diags, min(5, len(diags)))
            + rng.sample(pdfs, min(5, len(pdfs)))
        )
        return selected
    if limit >= len(manifest):
        return manifest
    return rng.sample(manifest, limit)


def _sample_category_label(entry: dict[str, Any]) -> str:
    if entry["file"].startswith("multipage_"):
        return "multipage_pdf"
    return entry["document_type"]


def _build_metrics(
    manifest_len: int,
    use_mock: bool,
    provider_arg: str,
    nlp_arg: str,
    seed: int,
    doc_type_correct: int,
    test_total: int,
    test_name_hits: int,
    test_val_hits: int,
    test_unit_hits: int,
    range_total: int,
    range_hits: int,
    med_total: int,
    med_exact_hits: int,
    med_fuzzy_hits: int,
    med_sched_hits: int,
    total_extracted_items: int,
    hallucinated_items: int,
    latencies: list[float],
    latency_by_provider: dict[str, list[float]],
    by_category: dict[str, dict[str, Any]],
    error_counts: Counter[str],
    models_used: Counter[str],
    sample_records: list[dict[str, Any]],
) -> dict[str, Any]:
    n = manifest_len or 1
    cat_summary: dict[str, dict[str, Any]] = {}
    for cat, st in by_category.items():
        tot = st["total"] or 1
        cat_summary[cat] = {
            "total": st["total"],
            "completed": st["completed"],
            "failed": st["failed"],
            "doc_type_ok": st["doc_type_ok"],
            "doc_type_accuracy": round(st["doc_type_ok"] / tot, 4),
            "errors": st["errors"],
            "avg_latency_ms": round(statistics.mean(st["latencies"]), 2) if st["latencies"] else 0.0,
        }

    lat_stats = _latency_summary(latencies)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "sample_count": manifest_len,
        "mode": "mock" if use_mock else "live",
        "provider_arg": provider_arg,
        "nlp_mode": nlp_arg,
        "seed": seed,
        "document_type_accuracy": round(doc_type_correct / n, 4),
        "test_name_match_rate": round(test_name_hits / test_total, 4) if test_total else 1.0,
        "value_exact_match_rate": round(test_val_hits / test_total, 4) if test_total else 1.0,
        "unit_match_rate": round(test_unit_hits / test_total, 4) if test_total else 1.0,
        "range_status_accuracy": round(range_hits / range_total, 4) if range_total else 1.0,
        "medicine_name_exact_match_rate": round(med_exact_hits / med_total, 4) if med_total else 1.0,
        "medicine_name_fuzzy_match_rate": round(med_fuzzy_hits / med_total, 4) if med_total else 1.0,
        "medicine_counts": {
            "exact": med_exact_hits,
            "fuzzy": med_fuzzy_hits,
            "schedule": med_sched_hits,
            "total": med_total,
        },
        "dosage_schedule_accuracy": round(med_sched_hits / med_total, 4) if med_total else 1.0,
        "hallucination_rate": round(hallucinated_items / total_extracted_items, 4)
        if total_extracted_items
        else 0.0,
        "avg_latency_ms": lat_stats["mean"],
        "latency_ms": lat_stats,
        "latency_by_provider_ms": {
            prov: _latency_summary(vals) for prov, vals in latency_by_provider.items()
        },
        "by_category": cat_summary,
        "models_used": dict(models_used.most_common()),
        "error_type_counts": dict(error_counts.most_common()),
        "worst_failures": sorted(
            [r for r in sample_records if r["errors"] > 0],
            key=lambda r: (-r["errors"], -r["latency_ms"]),
        )[:10],
    }


def _write_report_files(metrics: dict[str, Any], results_dir: Path) -> None:
    lat = metrics["latency_ms"]
    models_used_str = ", ".join(f"{k} ({v})" for k, v in (metrics.get("models_used") or {}).items()) or "none"
    md_lines = [
        "# AI Medical Evaluation Benchmark Report",
        "",
        f"- **Timestamp**: `{metrics['timestamp']}`",
        f"- **Mode**: `{metrics['mode']}` (provider=`{metrics['provider_arg']}`, nlp=`{metrics.get('nlp_mode', 'off')}`, seed=`{metrics['seed']}`)",
        f"- **Models used**: {models_used_str}",
        f"- **Samples**: `{metrics['sample_count']}`",
        "",
        "## Overall Metrics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Document Type Accuracy | {metrics['document_type_accuracy']:.2%} |",
        f"| Test Name Match Rate | {metrics['test_name_match_rate']:.2%} |",
        f"| Value Exact Match Rate | {metrics['value_exact_match_rate']:.2%} |",
        f"| Unit Match Rate | {metrics['unit_match_rate']:.2%} |",
        f"| Range Status Accuracy | {metrics['range_status_accuracy']:.2%} |",
        f"| Medicine Name Exact Match | {metrics['medicine_name_exact_match_rate']:.2%} ({metrics['medicine_counts']['exact']}/{metrics['medicine_counts']['total']}) |",
        f"| Medicine Name Fuzzy Match | {metrics['medicine_name_fuzzy_match_rate']:.2%} ({metrics['medicine_counts']['fuzzy']}/{metrics['medicine_counts']['total']}) |",
        f"| Dosage/Schedule Accuracy | {metrics['dosage_schedule_accuracy']:.2%} ({metrics['medicine_counts']['schedule']}/{metrics['medicine_counts']['total']}) |",
        f"| Hallucination Rate | {metrics['hallucination_rate']:.2%} |",
        f"| Latency Mean / P50 / P95 (varies with provider load) | {lat['mean']} ms / {lat['p50']} ms / {lat['p95']} ms |",
        "",
        "## Per-Category Breakdown",
        "",
        "| Category | Total | Completed | Failed | Doc-Type Accuracy | Avg Latency (ms) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for cat, st in sorted(metrics["by_category"].items()):
        md_lines.append(
            f"| {cat} | {st['total']} | {st['completed']} | {st['failed']} | {st['doc_type_accuracy']:.2%} | {st['avg_latency_ms']} |"
        )

    md_lines.extend(["", "## Most Common Error Types", ""])
    if metrics["error_type_counts"]:
        for err_type, count in metrics["error_type_counts"].items():
            md_lines.append(f"- **{err_type}**: {count}")
    else:
        md_lines.append("- None (0 errors recorded)")

    md_lines.extend(
        [
            "",
            "## Example Failures (Top 3)",
            "",
            "| File | Category | Predicted | Errors | Details |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    examples = metrics["worst_failures"][:3]
    if examples:
        for row in examples:
            detail = row.get("error_detail") or ", ".join(row.get("error_types", []))
            md_lines.append(
                f"| {row['file']} | {row['category']} | {row['predicted_type']} | {row['errors']} | {detail} |"
            )
    else:
        md_lines.append("| — | — | — | 0 | No failures |")

    content = "\n".join(md_lines) + "\n"
    (results_dir / "results.md").write_text(content, encoding="utf-8")
    (results_dir / "report_table.md").write_text(content, encoding="utf-8")


async def run_benchmark(
    use_mock: bool = True,
    provider_arg: str = "auto",
    nlp_arg: str = "off",
    limit: int | None = None,
    seed: int = 42,
    delay_seconds: float = 1.5,
    dataset_dir: Path = DEFAULT_OUTPUT_DIR,
    results_dir: Path = RESULTS_DIR,
) -> dict[str, Any]:
    manifest_path = dataset_dir / "synthetic_ground_truth.json"
    if not manifest_path.exists():
        generate_samples(dataset_dir, seed=seed)
    manifest: list[dict[str, Any]] = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest = _select_samples(manifest, limit=limit, seed=seed)

    settings = Settings(
        enable_nlp_enrichment=nlp_arg != "off",
        use_local_nlp_models=nlp_arg == "local",
        enable_public_drug_lookup=False,
    )
    if use_mock:
        provider: BaseVisionProvider = MockBenchmarkVisionProvider()
    else:
        override = None if provider_arg == "auto" else provider_arg
        provider = get_vision_provider(settings, override=override)

    results_dir.mkdir(parents=True, exist_ok=True)
    partial_path = results_dir / "benchmark_partial.json"

    doc_type_correct = 0
    test_total = 0
    test_name_hits = 0
    test_val_hits = 0
    test_unit_hits = 0
    range_total = 0
    range_hits = 0
    med_total = 0
    med_exact_hits = 0
    med_fuzzy_hits = 0
    med_sched_hits = 0
    total_extracted_items = 0
    hallucinated_items = 0

    latencies: list[float] = []
    latency_by_provider: dict[str, list[float]] = {}
    by_category: dict[str, dict[str, Any]] = {}
    error_counts: Counter[str] = Counter()
    models_used: Counter[str] = Counter()
    sample_records: list[dict[str, Any]] = []

    for idx, entry in enumerate(manifest, start=1):
        file_path = dataset_dir / entry["file"]
        raw_bytes = file_path.read_bytes()
        mime = "application/pdf" if file_path.suffix.lower() == ".pdf" else "image/png"
        upload = validate_upload_bytes(raw_bytes, file_path.name, mime, settings)
        req_type = (
            "Prescription"
            if entry["document_type"] == "prescription"
            else ("Medical Drawing" if entry["document_type"] == "diagram" else "Medical Report")
        )
        if isinstance(provider, MockBenchmarkVisionProvider):
            provider.current_entry = entry

        cat_label = _sample_category_label(entry)
        cat_stats = by_category.setdefault(
            cat_label,
            {"total": 0, "completed": 0, "failed": 0, "doc_type_ok": 0, "errors": 0, "latencies": []},
        )
        cat_stats["total"] += 1

        t0 = time.perf_counter()
        sample_error_types: list[str] = []
        error_detail = ""
        pred_cat = "error"

        try:
            res = await run_document_analysis(
                upload=upload,
                requested_document_type=req_type,
                target_language="en",
                user_id="benchmark_user",
                settings=settings,
                provider=provider,
                # NLP enrichment follows settings above (CLI flag); benchmark
                # data is synthetic, never patient data.
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies.append(elapsed_ms)
            cat_stats["latencies"].append(elapsed_ms)
            cat_stats["completed"] += 1
            models_used[f"{res.provider}:{res.model}"] += 1
            latency_by_provider.setdefault(res.provider, []).append(elapsed_ms)

            expected_cat = entry["document_type"]
            pred_cat = _map_doc_type(res.document_type)
            if pred_cat == expected_cat:
                doc_type_correct += 1
                cat_stats["doc_type_ok"] += 1
            else:
                sample_error_types.append("doc_type_mismatch")
                error_counts["doc_type_mismatch"] += 1

            exp_tests = entry.get("expected_tests", [])
            pred_tests = res.tests
            total_extracted_items += len(pred_tests)
            for et in exp_tests:
                test_total += 1
                match = next(
                    (pt for pt in pred_tests if _fuzzy_ratio(pt.name, et["test_name"]) >= 0.80),
                    None,
                )
                if match:
                    test_name_hits += 1
                    if match.value == et["value"]:
                        test_val_hits += 1
                    else:
                        sample_error_types.append("value_mismatch")
                        error_counts["value_mismatch"] += 1
                    if (match.unit or "").lower() == (et.get("unit") or "").lower():
                        test_unit_hits += 1
                    if et.get("range_status"):
                        range_total += 1
                        if match.range_status == et["range_status"]:
                            range_hits += 1
                        else:
                            sample_error_types.append("range_mismatch")
                            error_counts["range_mismatch"] += 1
                else:
                    sample_error_types.append("missing_test")
                    error_counts["missing_test"] += 1

            for pt in pred_tests:
                if not any(_fuzzy_ratio(pt.name, et["test_name"]) >= 0.80 for et in exp_tests):
                    hallucinated_items += 1
                    sample_error_types.append("hallucinated_test")
                    error_counts["hallucinated_test"] += 1

            exp_meds = entry.get("expected_medicines", [])
            pred_meds = res.medicines
            total_extracted_items += len(pred_meds)
            for em in exp_meds:
                med_total += 1
                best = max(
                    pred_meds,
                    key=lambda pm: _fuzzy_ratio(pm.name, em["medicine_name"]),
                    default=None,
                )
                score = _fuzzy_ratio(best.name, em["medicine_name"]) if best else 0.0
                if best and (best.name or "").strip().lower() == em["medicine_name"].strip().lower():
                    med_exact_hits += 1
                if score >= 0.75:
                    med_fuzzy_hits += 1
                    dosage_ok = (best.dosage or None) == em.get("dosage")
                    pred_sched = parse_schedule(
                        " ".join(
                            p
                            for p in (best.frequency, best.food_instruction, best.instructions)
                            if p
                        )
                    )
                    exp_sched = parse_schedule(em.get("frequency") or "")
                    freq_ok = (
                        (best.frequency or None) == em.get("frequency")
                        or (
                            pred_sched["times"] == exp_sched["times"]
                            and pred_sched["with_food"] == exp_sched["with_food"]
                        )
                    )
                    if dosage_ok and freq_ok:
                        med_sched_hits += 1
                    else:
                        sample_error_types.append("dosage_schedule_mismatch")
                        error_counts["dosage_schedule_mismatch"] += 1
                else:
                    sample_error_types.append("missing_medicine")
                    error_counts["missing_medicine"] += 1

            for pm in pred_meds:
                if not any(_fuzzy_ratio(pm.name, em["medicine_name"]) >= 0.75 for em in exp_meds):
                    hallucinated_items += 1
                    sample_error_types.append("hallucinated_medicine")
                    error_counts["hallucinated_medicine"] += 1

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies.append(elapsed_ms)
            cat_stats["latencies"].append(elapsed_ms)
            cat_stats["failed"] += 1
            sample_error_types.append("api_error")
            error_counts["api_error"] += 1
            error_detail = f"{type(exc).__name__}: {str(exc)[:120]}"

        if sample_error_types:
            cat_stats["errors"] += 1

        sample_records.append(
            {
                "file": entry["file"],
                "category": cat_label,
                "predicted_type": pred_cat,
                "errors": len(sample_error_types),
                "error_types": sample_error_types,
                "error_detail": error_detail,
                "latency_ms": round(elapsed_ms, 2),
            }
        )

        # Save partial results after every sample so progress is never lost
        partial_metrics = _build_metrics(
            idx,
            use_mock,
            provider_arg,
            nlp_arg,
            seed,
            doc_type_correct,
            test_total,
            test_name_hits,
            test_val_hits,
            test_unit_hits,
            range_total,
            range_hits,
            med_total,
            med_exact_hits,
            med_fuzzy_hits,
            med_sched_hits,
            total_extracted_items,
            hallucinated_items,
            latencies,
            latency_by_provider,
            by_category,
            error_counts,
            models_used,
            sample_records,
        )
        partial_path.write_text(json.dumps(partial_metrics, indent=2), encoding="utf-8")
        print(f"[{idx}/{len(manifest)}] {entry['file']} ({cat_label}) -> {elapsed_ms:.0f}ms errors={len(sample_error_types)}", flush=True)

        if not use_mock and delay_seconds > 0 and idx < len(manifest):
            await asyncio.sleep(delay_seconds)

    metrics = _build_metrics(
        len(manifest),
        use_mock,
        provider_arg,
        nlp_arg,
        seed,
        doc_type_correct,
        test_total,
        test_name_hits,
        test_val_hits,
        test_unit_hits,
        range_total,
        range_hits,
        med_total,
        med_exact_hits,
        med_fuzzy_hits,
        med_sched_hits,
        total_extracted_items,
        hallucinated_items,
        latencies,
        latency_by_provider,
        by_category,
        error_counts,
        models_used,
        sample_records,
    )

    ts_tag = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    (results_dir / f"benchmark_{ts_tag}.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )
    _write_report_files(metrics, results_dir)
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Run AI Medical evaluation benchmark.")
    parser.add_argument("--mock", action="store_true", help="Use deterministic mock vision provider (no API keys).")
    parser.add_argument("--provider", choices=["gemini", "openai", "auto"], default="auto", help="Vision provider to evaluate.")
    parser.add_argument("--nlp", choices=["off", "local", "hf"], default="off", help="Biomedical NLP mode (off|local|hf).")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of samples evaluated (30 = stratified 10/10/5/5).")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for sample selection.")
    parser.add_argument("--delay", type=float, default=1.5, help="Delay in seconds between live API calls.")
    args = parser.parse_args()

    metrics = asyncio.run(
        run_benchmark(
            use_mock=args.mock,
            provider_arg=args.provider,
            nlp_arg=args.nlp,
            limit=args.limit,
            seed=args.seed,
            delay_seconds=args.delay,
        )
    )
    print(json.dumps({k: v for k, v in metrics.items() if k != "worst_failures"}, indent=2))


if __name__ == "__main__":
    main()
