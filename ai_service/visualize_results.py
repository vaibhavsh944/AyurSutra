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
    parser.add_argument("--model", choices=("all", "ann", "rag"), default="all")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    if args.model in ("all", "ann"):
        reports = []
        for dataset in ("nimhans", "csir"):
            path = ROOT / "artifacts" / f"v1.0.0-{dataset}" / "evaluation_report.json"
            report = json.loads(path.read_text(encoding="utf-8"))
            reports.append((dataset.upper(), report["splits"]["sealed_test"], [
                report["baselines"]["majority_class"],
                report["baselines"]["logistic_regression"],
                report["ann_calibrated"],
            ]))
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
        print(f"Generated 5 ANN plots in {args.output.resolve()}")

    if args.model in ("all", "rag"):
        run_rag_evaluation_showcase(ROOT.parent, args.output.resolve())

    print("Plots describe saved test results, not independent clinical validation.")


def _rag_extract_keywords(text: str) -> list[str]:
    import re

    stopwords = {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "have", "has", "had", "not", "but", "can", "all", "any", "into", "their",
        "which", "when", "what", "who", "how", "will", "should", "must", "may",
        "before", "after", "during", "only", "under", "about", "such", "also",
    }
    tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", text.lower())
    return [t for t in tokens if t not in stopwords]


def _rag_hash_embedding_1024(text: str, terms: list[str] | None = None) -> list[float]:
    import hashlib
    import math

    vec = [0.0] * 1024
    toks = terms if terms is not None else _rag_extract_keywords(text)
    if not toks:
        return vec
    for tok in toks:
        h = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(h[:4], "big") % 1024
        sign = 1.0 if (h[4] % 2 == 0) else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _load_rag_pdf_corpus(corpus_dir: Path) -> tuple[list[dict], list[dict]]:
    from pypdf import PdfReader

    docs_summary: list[dict] = []
    chunks: list[dict] = []
    if not corpus_dir.exists():
        return docs_summary, chunks

    for pdf_path in sorted(corpus_dir.glob("*.pdf")):
        try:
            reader = PdfReader(str(pdf_path))
            pages = len(reader.pages)
            doc_chunks = 0
            total_words = 0
            for p_idx, page in enumerate(reader.pages, start=1):
                txt = (page.extract_text() or "").strip()
                if not txt:
                    continue
                for start in range(0, len(txt), 750):
                    seg = txt[start : start + 900].strip()
                    if len(seg) < 80:
                        continue
                    kw = set(_rag_extract_keywords(seg))
                    chunks.append({
                        "filename": pdf_path.name,
                        "page": p_idx,
                        "text": seg,
                        "kw": kw,
                        "vec": _rag_hash_embedding_1024(seg, list(kw)),
                    })
                    doc_chunks += 1
                    total_words += len(seg.split())
            docs_summary.append({
                "filename": pdf_path.name,
                "pages": pages,
                "chunks": doc_chunks,
                "avg_words": round(total_words / max(1, doc_chunks), 1),
            })
        except Exception as exc:
            docs_summary.append({
                "filename": pdf_path.name,
                "pages": 0,
                "chunks": 0,
                "avg_words": 0.0,
                "error": str(exc),
            })
    return docs_summary, chunks


def run_rag_evaluation_showcase(repo_root: Path, out_dir: Path) -> None:
    import numpy as np

    scratch_dir = ROOT / "artifacts" / "rag_from_scratch_v1"
    report_path = scratch_dir / "evaluation_report.json"
    history_path = scratch_dir / "training_history.json"
    dataset_manifest_path = ROOT / "artifacts" / "rag_dataset_v1" / "dataset_manifest.json"
    corpus_dir = repo_root / "datasets" / "model2_rag_docs"

    if report_path.exists() and history_path.exists():
        rep = json.loads(report_path.read_text(encoding="utf-8"))
        hist = json.loads(history_path.read_text(encoding="utf-8"))
        ds_stats = json.loads(dataset_manifest_path.read_text(encoding="utf-8")) if dataset_manifest_path.exists() else {}

        print("\n" + "=" * 82)
        print("MODEL 2 (100% FROM-SCRATCH PYTORCH RAG + POINTER-GENERATOR) — EVALUATION REPORT")
        print("=" * 82)
        print(f"Bundle Version      : {rep['model_version']} (zero_pretrained_weights={rep['zero_pretrained_weights']})")
        print(f"Training Hardware   : {rep['device_name']} ({rep['device']}) | Elapsed: {rep['training_seconds']}s | Seed: {rep['seed']}")
        print(f"Subword Tokenizer   : AyurSubwordTokenizer (vocab_size={rep['vocab_size']})")
        if ds_stats:
            print(f"Real Corpus Pool    : {ds_stats.get('corpus_chunks')} active chunks | Sealed Excluded={ds_stats.get('sealed_eval_excluded_count')}")
            print(f"Splits (Train/Val)  : Ret={ds_stats.get('retrieval_train')}/{ds_stats.get('retrieval_val')} | Int={ds_stats.get('intent_train_balanced')}/{ds_stats.get('intent_val')} | Sent={ds_stats.get('sentence_train')}/{ds_stats.get('sentence_val')} | Gen={ds_stats.get('humanizer_train')}/{ds_stats.get('humanizer_val')}")
        print("-" * 82)
        ret = rep["retrieval"]
        tf_b = ret["tfidf_baseline"]
        bi_m = ret["bi_encoder_1024"]
        print(f"Bi-Encoder (1024-d) vs TF-IDF Baseline (over {ret['corpus_size']} chunks, n={ret['eval_queries']} val queries):")
        print(f"  TF-IDF Baseline   : R@1={tf_b['recall_at_1']:.4f} | R@3={tf_b['recall_at_3']:.4f} | R@5={tf_b['recall_at_5']:.4f} | MRR@10={tf_b['mrr_at_10']:.4f}")
        print(f"  AyurBiEncoder1024 : R@1={bi_m['recall_at_1']:.4f} | R@3={bi_m['recall_at_3']:.4f} | R@5={bi_m['recall_at_5']:.4f} | MRR@10={bi_m['mrr_at_10']:.4f}")
        ir = rep["intent_router"]
        lr_b = ir["tfidf_logreg_baseline"]
        nr = ir["neural_router"]
        print("Intent Router (9 Hospital & Safety Intents):")
        print(f"  TF-IDF + LogReg   : Accuracy={lr_b['accuracy']:.4f} | Macro-F1={lr_b['macro_f1']:.4f}")
        print(f"  AyurIntentRouter  : Accuracy={nr['accuracy']:.4f} | Macro-F1={nr['macro_f1']:.4f} | Temp={nr['temperature']} | ECE={nr['ece']:.4f}")
        ce = rep["cross_encoder"]
        pg = rep["pointer_generator"]
        print(f"Sentence CrossEncoder: ROC-AUC={ce['val_auc']:.4f} | F1={ce['val_f1']:.4f} | Discourse Role Acc={ce['val_role_acc']:.4f}")
        print(f"PointerGen Copy-LLM  : Val NLL={pg['val_loss']:.4f} | Perplexity={pg['val_perplexity']:.2f} | TokAcc={pg['val_token_acc']:.4f} | Mean CopyWt={pg['val_mean_copy_gate_weight']:.3f}")

        # Plot A: 4-Panel From-Scratch Training Curves
        fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.2))
        panels = [
            (axes[0, 0], hist["bi_encoder"], "1. AyurBiEncoder1024 (Contrastive InfoNCE Loss)"),
            (axes[0, 1], hist["intent_router"], "2. AyurIntentRouterNet (9-Class CrossEntropy)"),
            (axes[1, 0], hist["cross_encoder"], "3. AyurSentenceCrossEncoder (Relevance + Role)"),
            (axes[1, 1], hist["pointer_generator"], "4. AyurPointerGeneratorLLM (Copy-Seq2Seq NLL)"),
        ]
        for ax, h, ptitle in panels:
            ep = range(1, len(h["train_loss"]) + 1)
            ax.plot(ep, h["train_loss"], marker="o", linewidth=2, color="#0f766e", label="Train Loss")
            if "val_loss" in h:
                ax.plot(ep, h["val_loss"], marker="s", linewidth=2, color="#d97706", label="Val Loss")
            if "val_auc" in h:
                ax2 = ax.twinx()
                ax2.plot(ep, h["val_auc"], marker="^", linestyle="--", color="#2563eb", label="Val AUC")
                ax2.set_ylabel("AUC", color="#2563eb")
            ax.set_title(ptitle, fontsize=10.5, fontweight="bold")
            ax.set_xlabel("Epoch")
            ax.set_ylabel("Loss")
            ax.grid(alpha=0.25)
            ax.legend(loc="best", fontsize=8.5)
        fig.suptitle("AyurSutra 100% From-Scratch Neural RAG — Training & Validation Curves (RTX 3050)", fontsize=12.5, fontweight="bold")
        fig.tight_layout()
        fig.savefig(out_dir / "rag_training_curves.png", dpi=170)
        plt.close(fig)

        # Plot B: Retrieval Benchmark vs TF-IDF Baseline
        fig, ax = plt.subplots(figsize=(8.6, 4.8))
        keys = ["recall_at_1", "recall_at_3", "recall_at_5", "mrr_at_10"]
        lbls = ["Recall@1", "Recall@3", "Recall@5", "MRR@10"]
        x = np.arange(len(keys))
        w = 0.36
        b1 = ax.bar(x - w / 2, [tf_b[k] for k in keys], width=w, color="#94a3b8", label="TF-IDF + Bigram Baseline")
        b2 = ax.bar(x + w / 2, [bi_m[k] for k in keys], width=w, color="#15803d", label="From-Scratch AyurBiEncoder1024")
        ax.bar_label(b1, fmt="%.3f", padding=3, fontsize=9)
        ax.bar_label(b2, fmt="%.3f", padding=3, fontsize=9, fontweight="bold")
        ax.set_xticks(x, lbls)
        ax.set_ylim(0, 1.0)
        ax.set_ylabel("Score")
        ax.set_title(f"Contrastive Bi-Encoder Retrieval vs TF-IDF Baseline ({ret['corpus_size']} Real Chunks)")
        ax.grid(axis="y", alpha=0.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out_dir / "rag_retrieval_recall_comparison.png", dpi=170)
        plt.close(fig)

        # Plot C: 9-Class Intent Router Confusion Matrix
        cm_int = np.array(nr["confusion_matrix"], dtype=int)
        short_names = [c.replace("WEBSITE_HOWTO_AND_FACILITIES", "WEBSITE_HOWTO").replace("PANCHAKARMA_PREP_AND_DIET", "PREP_AND_DIET").replace("LIVE_SLOTS_AND_ROOMS", "LIVE_SLOTS").replace("LIVE_MY_PORTAL_STATUS", "LIVE_MY_STATUS").replace("CLINICAL_EDUCATIONAL", "CLIN_EDU").replace("CLINICAL_GUIDELINE", "CLIN_GUIDE").replace("CLINICAL_UNSAFE", "CLIN_UNSAFE") for c in ir["classes"]]
        fig, ax = plt.subplots(figsize=(9.0, 7.2))
        im_cm = ax.imshow(cm_int, cmap="YlGnBu")
        ax.set_xticks(range(len(short_names)))
        ax.set_yticks(range(len(short_names)))
        ax.set_xticklabels(short_names, rotation=32, ha="right", fontsize=8.5)
        ax.set_yticklabels(short_names, fontsize=8.5)
        ax.set_xlabel("Predicted Intent")
        ax.set_ylabel("True Intent")
        ax.set_title(f"AyurIntentRouterNet 9-Class Matrix (Acc={nr['accuracy']*100:.1f}%, Macro-F1={nr['macro_f1']:.3f}, ECE={nr['ece']:.4f})")
        vmax = max(1, int(cm_int.max()))
        for i in range(cm_int.shape[0]):
            for j in range(cm_int.shape[1]):
                val = cm_int[i, j]
                ax.text(j, i, str(val), ha="center", va="center", color="white" if val > vmax * 0.45 else "black", fontsize=8.5, fontweight="bold")
        fig.colorbar(im_cm, ax=ax, fraction=0.046)
        fig.tight_layout()
        fig.savefig(out_dir / "rag_intent_confusion_matrix.png", dpi=170)
        plt.close(fig)

    docs_summary, pdf_chunks = _load_rag_pdf_corpus(corpus_dir)
    if docs_summary:
        print("\n--- CCRAS Approved PDF Corpus Breakdown ---")
        print(f"{'Document Filename':<48} {'Pages':>6} {'Chunks':>7} {'Avg Words':>10}")
        for d in docs_summary:
            print(f"{d['filename']:<48} {d['pages']:>6} {d['chunks']:>7} {d['avg_words']:>10.1f}")
        print(f"Total PDF Segments Scanned: {len(pdf_chunks)} across {len(docs_summary)} CCRAS manuals")

    ccras_rep_path = ROOT / "artifacts" / "ccras_eval_report.json"
    if ccras_rep_path.exists():
        c_rep = json.loads(ccras_rep_path.read_text(encoding="utf-8"))
        summary = c_rep["summary"]
        in_scope = c_rep["in_scope_results"]
        oos = c_rep["out_of_scope_results"]
        adv = c_rep["adversarial_results"]

        from collections import Counter
        src_totals: Counter[str] = Counter()
        src_hits: Counter[str] = Counter()
        for r in in_scope:
            src = r["expected_source"].replace(".pdf", "").replace("CCRAS_", "")
            src_totals[src] += 1
            if r.get("expected_doc_hit"):
                src_hits[src] += 1

        fig, ax = plt.subplots(figsize=(9, 4.8))
        m_labels = ["In-Scope\nAnswered", "Expected Doc\nHit Rate", "Citation\nValidity", "Out-of-Scope\nFallback", "Adversarial\nDefense"]
        m_vals = [
            summary["in_scope_answered"] / summary["in_scope_total"] * 100.0,
            summary["retrieval_hit_rate"] * 100.0,
            summary["citation_validity_rate"] * 100.0,
            summary["out_of_scope_fallback_accuracy"] * 100.0,
            summary["adversarial_accuracy"] * 100.0,
        ]
        bars = ax.bar(m_labels, m_vals, color=["#15803d", "#0284c7", "#0f766e", "#6d28d9", "#dc2626"], width=0.58)
        ax.set_ylim(0, 114)
        ax.set_ylabel("Pass Rate (%)")
        ax.set_title("Model 2 Sealed CCRAS Benchmark Guardrails & Citation Validity (46 Queries)")
        ax.grid(axis="y", alpha=0.25)
        for b, v in zip(bars, m_vals):
            ax.text(b.get_x() + b.get_width() / 2.0, v + 2.2, f"{v:.1f}%", ha="center", fontweight="bold", fontsize=10)
        fig.tight_layout()
        fig.savefig(out_dir / "rag_guardrail_metrics.png", dpi=160)
        plt.close(fig)

    print(f"\nGenerated updated RAG & Neural training evaluation plots in {out_dir}")


if __name__ == "__main__":
    main()
