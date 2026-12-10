"""Visualize saved Prakriti evaluation results.

Run: python ai_service/visualize_results.py
Requires: matplotlib. No model training or running services required.
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
MODELS = ("Majority class", "Logistic regression", "ANN")
CLASSES = ("Vata", "Pitta", "Kapha")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation_plots")
    args = parser.parse_args()
    reports = []
    for dataset in ("nimhans", "csir"):
        path = ROOT / "artifacts" / f"v1.0.0-{dataset}" / "evaluation_report.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        reports.append((dataset.upper(), report["splits"]["sealed_test"], [
            report["baselines"]["majority_class"],
            report["baselines"]["logistic_regression"],
            report["ann_calibrated"],
        ]))
    args.output.mkdir(parents=True, exist_ok=True)
    for metric, title, filename in (
        ("accuracy", "Test accuracy", "accuracy.png"),
        ("macro_f1", "Macro F1-score", "macro_f1.png"),
        ("ece", "Expected calibration error (lower is better)", "calibration.png"),
    ):
        fig, ax = plt.subplots(figsize=(9, 5))
        for i, (name, n, results) in enumerate(reports):
            bars = ax.bar([j + (i - 0.5) * 0.36 for j in range(3)],
                          [r[metric] for r in results], width=0.36,
                          label=f"{name} (n={n})")
            ax.bar_label(bars, fmt="%.4f" if metric == "ece" else "%.3f", padding=3)
        ax.set_xticks(range(3), MODELS)
        ax.set_ylim(0, 1.15)
        ax.set_title(title)
        ax.set_ylabel(metric.replace("_", " ").upper())
        ax.legend()
        fig.tight_layout()
        fig.savefig(args.output / filename, dpi=180)
        plt.close(fig)
    for name, n, results in reports:
        matrix = results[-1]["confusion_matrix"]
        fig, ax = plt.subplots(figsize=(6, 5))
        image = ax.imshow(matrix, cmap="Blues", vmin=0)
        threshold = max(max(row) for row in matrix) / 2
        for i, row in enumerate(matrix):
            for j, value in enumerate(row):
                ax.text(j, i, str(value), ha="center", va="center",
                        color="white" if value > threshold else "black")
        ax.set_xticks(range(3), CLASSES)
        ax.set_yticks(range(3), CLASSES)
        ax.set(xlabel="Predicted class", ylabel="Actual class",
               title=f"{name} ANN confusion matrix (n={n})")
        fig.colorbar(image, ax=ax)
        fig.tight_layout()
        fig.savefig(args.output / f"confusion_{name.lower()}.png", dpi=180)
        plt.close(fig)
    print(f"Generated 5 plots in {args.output.resolve()}")
    print("Plots describe saved test results, not independent clinical validation.")


if __name__ == "__main__":
    main()
