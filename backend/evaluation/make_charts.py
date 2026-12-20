"""Generate bar charts (accuracy by category, latency by provider) from benchmark results."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def _find_latest_benchmark(results_dir: Path) -> Path:
    candidates = sorted(results_dir.glob("benchmark_2*.json"))
    if candidates:
        return candidates[-1]
    partial = results_dir / "benchmark_partial.json"
    if partial.exists():
        return partial
    raise FileNotFoundError(f"No benchmark JSON files found in {results_dir}")


def make_charts(input_json: Path | None = None, output_dir: Path = RESULTS_DIR) -> tuple[Path, Path]:
    src = input_json or _find_latest_benchmark(output_dir)
    data = json.loads(src.read_text(encoding="utf-8"))
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Accuracy by category
    by_cat = data.get("by_category", {})
    categories = list(by_cat.keys())
    accuracies = [by_cat[c].get("doc_type_accuracy", 0.0) * 100.0 for c in categories]

    fig1, ax1 = plt.subplots(figsize=(7, 4.2))
    bars = ax1.bar(categories, accuracies, color=["#298C76", "#D74732", "#E59D35", "#3283BA"][: len(categories)])
    ax1.set_ylim(0, 110)
    ax1.set_ylabel("Document-Type Accuracy (%)")
    ax1.set_title("Evaluation Accuracy by Document Category")
    for bar, val in zip(bars, accuracies):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 2, f"{val:.1f}%", ha="center", va="bottom", fontsize=9)
    fig1.tight_layout()
    acc_path = output_dir / "accuracy_by_category.png"
    fig1.savefig(acc_path, dpi=150)
    plt.close(fig1)

    # 2. Latency by provider
    lat_map = data.get("latency_by_provider_ms", {})
    providers = list(lat_map.keys()) or ["none"]
    means = [
        (lat_map[p]["mean"] if isinstance(lat_map[p], dict) else float(lat_map[p]))
        for p in providers
    ] if lat_map else [0.0]

    fig2, ax2 = plt.subplots(figsize=(6.5, 4.2))
    bars2 = ax2.bar(providers, means, color=["#3283BA", "#298C76"][: len(providers)])
    ax2.set_ylabel("Mean Latency (ms)")
    ax2.set_title("Average Latency by Vision Provider")
    for bar, val in zip(bars2, means):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + max(means) * 0.02, f"{val:.0f} ms", ha="center", va="bottom", fontsize=9)
    fig2.tight_layout()
    lat_path = output_dir / "latency_by_provider.png"
    fig2.savefig(lat_path, dpi=150)
    plt.close(fig2)

    return acc_path, lat_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate evaluation charts from benchmark JSON.")
    parser.add_argument("--input", type=Path, default=None, help="Path to benchmark JSON.")
    args = parser.parse_args()
    acc_path, lat_path = make_charts(input_json=args.input)
    print(f"Saved charts: {acc_path} and {lat_path}")


if __name__ == "__main__":
    main()
