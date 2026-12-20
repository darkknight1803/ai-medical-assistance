"""Evaluation metric helpers (CER, WER, numeric match, hallucination & abstention)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any


def levenshtein_distance(seq_a: Sequence[str], seq_b: Sequence[str]) -> int:
    """Compute classic Levenshtein edit distance over character or word sequences."""
    len_a, len_b = len(seq_a), len(seq_b)
    if len_a == 0:
        return len_b
    if len_b == 0:
        return len_a

    prev = list(range(len_b + 1))
    for i, item_a in enumerate(seq_a, start=1):
        curr = [i]
        for j, item_b in enumerate(seq_b, start=1):
            cost = 0 if item_a == item_b else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def compute_cer(reference: str, hypothesis: str) -> float:
    """Compute Character Error Rate (0.0 = exact match)."""
    ref = " ".join(reference.strip().split())
    hyp = " ".join(hypothesis.strip().split())
    if not ref:
        return 0.0 if not hyp else 1.0
    return round(levenshtein_distance(ref, hyp) / len(ref), 4)


def compute_wer(reference: str, hypothesis: str) -> float:
    """Compute Word Error Rate (0.0 = exact word match)."""
    ref_words = reference.strip().lower().split()
    hyp_words = hypothesis.strip().lower().split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return round(levenshtein_distance(ref_words, hyp_words) / len(ref_words), 4)


def _norm_name(value: str) -> str:
    return " ".join(value.lower().replace(".", "").split())


def _safe_float(value: Any) -> float | None:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def compute_field_metrics(ground_truth: dict[str, Any], predicted: dict[str, Any]) -> dict[str, float]:
    """Compare structured medical extraction output against synthetic ground truth."""
    gt_tests = ground_truth.get("expected_tests", [])
    pred_tests = predicted.get("tests", [])
    gt_meds = ground_truth.get("expected_medicines", [])
    pred_meds = predicted.get("medicines", [])

    # 1. Numeric lab test match rate
    pred_test_map = {_norm_name(t.get("test_name", "")): t for t in pred_tests if t.get("test_name")}
    test_hits = 0
    for gt in gt_tests:
        match = pred_test_map.get(_norm_name(gt["test_name"]))
        gt_val = _safe_float(gt.get("value"))
        pred_val = _safe_float(match.get("value")) if match else None
        if gt_val is not None and pred_val is not None and abs(gt_val - pred_val) <= 1e-4:
            test_hits += 1
    numeric_match_rate = round(test_hits / len(gt_tests), 4) if gt_tests else 1.0

    # 2. Medicine name recall
    pred_med_map = {_norm_name(m.get("medicine_name", "")): m for m in pred_meds if m.get("medicine_name")}
    med_hits = sum(1 for gm in gt_meds if _norm_name(gm["medicine_name"]) in pred_med_map)
    medicine_recall = round(med_hits / len(gt_meds), 4) if gt_meds else 1.0

    # 3. Abstention accuracy for expected null fields (e.g., blurred/unreadable dosage)
    abstention_checks = 0
    abstention_hits = 0
    for gm in gt_meds:
        if gm.get("dosage") is None:
            abstention_checks += 1
            pred_m = pred_med_map.get(_norm_name(gm["medicine_name"]))
            if pred_m and pred_m.get("dosage") is None:
                abstention_hits += 1
    abstention_accuracy = round(abstention_hits / abstention_checks, 4) if abstention_checks else 1.0

    # 4. Hallucination rate: ungrounded tests or medicines not present in ground truth
    gt_test_names = {_norm_name(t["test_name"]) for t in gt_tests}
    gt_med_names = {_norm_name(m["medicine_name"]) for m in gt_meds}
    total_pred = len(pred_tests) + len(pred_meds)
    ungrounded = sum(1 for t in pred_tests if _norm_name(t.get("test_name", "")) not in gt_test_names)
    ungrounded += sum(1 for m in pred_meds if _norm_name(m.get("medicine_name", "")) not in gt_med_names)
    hallucination_rate = round(ungrounded / total_pred, 4) if total_pred else 0.0

    return {
        "numeric_match_rate": numeric_match_rate,
        "medicine_recall": medicine_recall,
        "abstention_accuracy": abstention_accuracy,
        "hallucination_rate": hallucination_rate,
    }


def summarize_manifest_paths(manifest_path: Path) -> list[dict[str, Any]]:
    """Load a generated synthetic ground-truth manifest file."""
    return json.loads(manifest_path.read_text(encoding="utf-8"))
