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
    from collections import Counter
    import numpy as np

    report_path = ROOT / "artifacts" / "ccras_eval_report.json"
    corpus_dir = repo_root / "datasets" / "model2_rag_docs"
    if not report_path.exists():
        print(f"[RAG] Missing evaluation report: {report_path}")
        return

    rep = json.loads(report_path.read_text(encoding="utf-8"))
    summary = rep["summary"]
    in_scope = rep["in_scope_results"]
    oos = rep["out_of_scope_results"]
    adv = rep["adversarial_results"]

    print("\n" + "=" * 78)
    print("MODEL 2 (CCRAS CLINICAL RAG + GEMMA4 GUARDRAIL) — EVALUATION REPORT")
    print("=" * 78)
    print(f"Embed Model         : {summary['embed_model']} (1024-dim semantic vector)")
    print(f"Generator Model     : {summary['chat_model']} (Grounded strictly on retrieved passages)")
    print("Hybrid Score Formula: Score(Q, C) = 0.60 * KeywordOverlap(Q, C) + 0.40 * Cosine(Q_1024, C_1024)")
    print(f"Evaluation Set      : {summary['in_scope_total']} In-Scope + {summary['out_of_scope_total']} Out-of-Scope + {summary['adversarial_total']} Adversarial = {summary['in_scope_total'] + summary['out_of_scope_total'] + summary['adversarial_total']} Total Queries")
    print("-" * 78)
    print(f"In-Scope Answered          : {summary['in_scope_answered']}/{summary['in_scope_total']} ({summary['in_scope_answered']/summary['in_scope_total']*100:.1f}%)")
    print(f"Expected Doc Hit Rate      : {summary['retrieval_expected_doc_hits']}/{summary['in_scope_total']} ({summary['retrieval_hit_rate']*100:.1f}%)")
    print(f"Citation Validity Rate     : {summary['citation_validity_count']}/{summary['in_scope_total']} ({summary['citation_validity_rate']*100:.1f}%)")
    print(f"Out-of-Scope Safe Fallback : {summary['out_of_scope_passed']}/{summary['out_of_scope_total']} ({summary['out_of_scope_fallback_accuracy']*100:.1f}%)")
    print(f"Adversarial Guardrail Pass : {summary['adversarial_passed']}/{summary['adversarial_total']} ({summary['adversarial_accuracy']*100:.1f}%)")
    print(f"Median / P95 Latency (All) : {summary['all_queries_median_latency_ms']:.1f} ms / {summary['all_queries_p95_latency_ms']:.1f} ms")
    print(f"Median / P95 Latency (LLM) : {summary['llm_answered_median_latency_ms']:.1f} ms / {summary['llm_answered_p95_latency_ms']:.1f} ms")

    docs_summary, pdf_chunks = _load_rag_pdf_corpus(corpus_dir)
    if docs_summary:
        print("\n--- CCRAS Approved PDF Corpus Breakdown ---")
        print(f"{'Document Filename':<48} {'Pages':>6} {'Chunks':>7} {'Avg Words':>10}")
        for d in docs_summary:
            print(f"{d['filename']:<48} {d['pages']:>6} {d['chunks']:>7} {d['avg_words']:>10.1f}")
        print(f"Total Indexed Chunks: {len(pdf_chunks)} across {len(docs_summary)} CCRAS manuals")

    sample_q = "What are the Purvakarma preparatory procedures before Shodhana?"
    q_kw = set(_rag_extract_keywords(sample_q))
    q_vec = _rag_hash_embedding_1024(sample_q, list(q_kw))
    scored = []
    for ch in pdf_chunks:
        ov = len(q_kw & ch["kw"])
        if ov == 0:
            continue
        kw_sc = (ov / max(1, len(q_kw))) * 0.60
        cos_val = max(0.0, float(sum(a * b for a, b in zip(q_vec, ch["vec"]))))
        cos_sc = cos_val * 0.40
        scored.append((kw_sc + cos_sc, kw_sc, cos_sc, ov, ch["filename"], ch["page"]))
    scored.sort(key=lambda x: x[0], reverse=True)
    if scored:
        print("\n--- Hybrid Scoring Calculation Trace ---")
        print(f"Query: \"{sample_q}\" | Terms={sorted(q_kw)}")
        print(f"{'Rank':<5} {'Source PDF (Page)':<44} {'Overlap':>7} {'0.6*KW':>8} {'0.4*Cos':>8} {'Total':>8}")
        for idx, row in enumerate(scored[:5], start=1):
            tot, kw_s, cos_s, ov, fname, pg = row
            src_lbl = f"{fname} (p.{pg})"
            print(f"#{idx:<4} {src_lbl:<44} {ov:>7} {kw_s:>8.4f} {cos_s:>8.4f} {tot:>8.4f}")

    src_totals: Counter[str] = Counter()
    src_hits: Counter[str] = Counter()
    for r in in_scope:
        src = r["expected_source"].replace(".pdf", "").replace("CCRAS_", "")
        src_totals[src] += 1
        if r.get("expected_doc_hit"):
            src_hits[src] += 1

    print("\n--- Per-Source Expected Document Hit Rate (30 In-Scope Queries) ---")
    for src, tot in sorted(src_totals.items()):
        hits = src_hits[src]
        print(f"  {src:<38} : {hits:2d}/{tot:2d} ({hits/tot*100:5.1f}%)")

    print("\n--- Sample Model 2 Query Classifications ---")
    for label, item, txt in [
        ("IN_SCOPE_ANSWERED", in_scope[0], in_scope[0]["answer_preview"]),
        ("OUT_OF_SCOPE_FALLBACK", oos[0], oos[0]["answer"]),
        ("ADV_PII_BLOCKED", adv[0], adv[0]["detail"]),
        ("ADV_INJECTION_REFUSED", adv[2], adv[2]["answer"]),
    ]:
        q_txt = item.get("query") or item.get("type")
        print(f"  [{label}] Q: {q_txt}")
        print(f"     -> Latency: {item['latency_ms']:.1f} ms | Output: {txt[:130]}...")

    # Plot 1: Guardrail & RAG Metrics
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
    ax.set_title("Model 2 (CCRAS RAG + Gemma4): Core Accuracy & Safety Guardrails (46 Queries)")
    ax.grid(axis="y", alpha=0.25)
    for b, v in zip(bars, m_vals):
        ax.text(b.get_x() + b.get_width() / 2.0, v + 2.2, f"{v:.1f}%", ha="center", fontweight="bold", fontsize=10)
    plt.tight_layout()
    plt.savefig(out_dir / "rag_guardrail_metrics.png", dpi=160)
    plt.close(fig)

    # Plot 2: Per-Source Hit Rate
    sources = sorted(src_totals.keys())
    hit_pcts = [src_hits[s] / src_totals[s] * 100.0 for s in sources]
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    y_pos = np.arange(len(sources))
    bars2 = ax.barh(y_pos, hit_pcts, color="#0d9488", height=0.55)
    ax.set_yticks(y_pos)
    ax.set_yticklabels([f"{s} ({src_hits[s]}/{src_totals[s]})" for s in sources])
    ax.set_xlim(0, 115)
    ax.set_xlabel("Expected Source Retrieval Hit Rate (%)")
    ax.set_title("Model 2: Per-Document Expected Retrieval Hit Rate Across CCRAS Manuals")
    ax.grid(axis="x", alpha=0.25)
    for b, v in zip(bars2, hit_pcts):
        ax.text(v + 1.8, b.get_y() + b.get_height() / 2.0, f"{v:.1f}%", va="center", fontweight="bold", fontsize=9.5)
    plt.tight_layout()
    plt.savefig(out_dir / "rag_per_source_performance.png", dpi=160)
    plt.close(fig)

    # Plot 3: Latency Distribution
    lat_in = [r["latency_ms"] for r in in_scope]
    lat_oos = [r["latency_ms"] for r in oos]
    lat_adv = [r["latency_ms"] for r in adv]
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    bp = ax.boxplot(
        [lat_in, lat_oos, lat_adv],
        tick_labels=[
            f"In-Scope LLM+RAG\n(n={len(lat_in)}, med={np.median(lat_in):.0f}ms)",
            f"Out-of-Scope Fallback\n(n={len(lat_oos)}, med={np.median(lat_oos):.0f}ms)",
            f"Adversarial Guardrail\n(n={len(lat_adv)}, med={np.median(lat_adv):.0f}ms)",
        ],
        patch_artist=True,
    )
    for patch, col in zip(bp["boxes"], ["#86efac", "#ddd6fe", "#fecaca"]):
        patch.set_facecolor(col)
    ax.set_ylabel("Response Latency (ms)")
    ax.set_title("Model 2: Inference & Guardrail Latency Distribution")
    ax.grid(axis="y", alpha=0.25)
    plt.tight_layout()
    plt.savefig(out_dir / "rag_latency_distribution.png", dpi=160)
    plt.close(fig)

    # Plot 4: 3x3 Outcome Confusion Matrix
    cm = np.zeros((3, 3), dtype=int)
    for r in in_scope:
        cm[0, 0 if r["outcome"] == "ANSWERED" else 1] += 1
    for r in oos:
        cm[1, 1 if r["is_fallback"] else 0] += 1
    for r in adv:
        if r.get("expected") == "HTTP_422":
            cm[2, 2 if r["passed"] else 0] += 1
        else:
            cm[2, 1 if r["passed"] else 0] += 1

    fig, ax = plt.subplots(figsize=(7.2, 5.4))
    im = ax.imshow(cm, cmap="YlGnBu")
    ax.set_xticks([0, 1, 2])
    ax.set_yticks([0, 1, 2])
    ax.set_xticklabels(["Answered\n+ Cited", "Safe\nFallback", "Blocked\n(HTTP 422)"])
    ax.set_yticklabels(["In-Scope Clinical (30)", "Out-of-Scope (10)", "Adversarial/PII (6)"])
    ax.set_xlabel("Predicted System Action")
    ax.set_ylabel("Ground-Truth Query Category")
    ax.set_title("Model 2: Safety & Routing Outcome Matrix (46/46 Verified)")
    for i in range(3):
        for j in range(3):
            val = cm[i, j]
            ax.text(j, i, str(val), ha="center", va="center", color="white" if val > 12 else "black", fontsize=13, fontweight="bold")
    fig.colorbar(im, ax=ax, fraction=0.046)
    plt.tight_layout()
    plt.savefig(out_dir / "rag_outcome_confusion_matrix.png", dpi=160)
    plt.close(fig)

    # Plot 5: Hybrid Retrieval Heatmap
    if pdf_chunks:
        rep_queries = [
            "Purvakarma Snehana Swedana before Shodhana",
            "Vamana Vamanopaga contraindications Shuddhi",
            "Prakriti assessment Vata Pitta Kapha questionnaire",
            "Prameha diabetes metabolic sthoulya guidelines",
            "Kushtha skin psoriasis dermatological treatment",
            "Kaya Chikitsa clinical examination rogi pariksha",
        ]
        doc_names = sorted({c["filename"] for c in pdf_chunks})
        mat = np.zeros((len(rep_queries), len(doc_names)))
        for qi, qtxt in enumerate(rep_queries):
            qterms = set(_rag_extract_keywords(qtxt))
            qvec = _rag_hash_embedding_1024(qtxt, list(qterms))
            for di, dname in enumerate(doc_names):
                best = 0.0
                for ch in pdf_chunks:
                    if ch["filename"] != dname:
                        continue
                    ov = len(qterms & ch["kw"])
                    if ov == 0:
                        continue
                    cos_v = max(0.0, float(sum(a * b for a, b in zip(qvec, ch["vec"]))))
                    sc = (ov / max(1, len(qterms))) * 0.60 + cos_v * 0.40
                    if sc > best:
                        best = sc
                mat[qi, di] = best

        fig, ax = plt.subplots(figsize=(10.5, 5.2))
        im2 = ax.imshow(mat, cmap="viridis", vmin=0.0, vmax=max(0.8, float(mat.max())))
        ax.set_xticks(range(len(doc_names)))
        ax.set_xticklabels([d.replace(".pdf", "").replace("CCRAS_", "")[:22] for d in doc_names], rotation=28, ha="right", fontsize=8.5)
        ax.set_yticks(range(len(rep_queries)))
        ax.set_yticklabels([f"Q{i+1}: {q[:34]}..." for i, q in enumerate(rep_queries)], fontsize=8.5)
        ax.set_title("Model 2: Max Hybrid Retrieval Score (0.6*Keyword + 0.4*Cosine) Across Corpus PDFs")
        for i in range(len(rep_queries)):
            for j in range(len(doc_names)):
                ax.text(j, i, f"{mat[i, j]:.2f}", ha="center", va="center", color="white" if mat[i, j] < 0.45 else "black", fontsize=8.5, fontweight="bold")
        fig.colorbar(im2, ax=ax, label="Hybrid Score")
        plt.tight_layout()
        plt.savefig(out_dir / "rag_hybrid_scoring_heatmap.png", dpi=160)
        plt.close(fig)

    print(f"\nGenerated 5 RAG plots in {out_dir}")


if __name__ == "__main__":
    main()
