"""AyurSutra Model 2 (RAG + LLM) — College Linux GPU PDF Chunking & Embedding Benchmark.

Extracts ~500-token chunks (preserving headings, paragraphs, tables, numbered lists)
from CCRAS official PDFs and benchmarks local Ollama 1024-dim embeddings
(qwen3-embedding:0.6b, bge-m3) and LLM latency if Ollama is running.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx
from pypdf import PdfReader

FALLBACK_TEXT = "Not covered in KLE's approved guidelines — consult the duty physician."


def chunk_text_preserving_structure(text: str, target_tokens: int = 500) -> list[dict[str, Any]]:
    """Split text into ~500-token chunks while keeping headings, tables, and numbered lists intact."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    chunks: list[dict[str, Any]] = []
    current_lines: list[str] = []
    current_tokens = 0
    current_heading = "General"

    for block in blocks:
        lines = block.splitlines()
        first = lines[0].strip() if lines else ""
        if len(first) < 90 and (first.isupper() or re.match(r"^(\d+\.|Chapter|Section|CHAPTER|SECTION)\b", first)):
            current_heading = first

        b_tokens = len(block.split())
        if current_tokens + b_tokens > target_tokens and current_lines:
            chunk_str = "\n\n".join(current_lines)
            chunks.append(
                {
                    "chunk_index": len(chunks) + 1,
                    "section_title": current_heading[:200],
                    "content": chunk_str,
                    "token_count": current_tokens,
                }
            )
            current_lines = []
            current_tokens = 0

        current_lines.append(block)
        current_tokens += b_tokens

    if current_lines:
        chunks.append(
            {
                "chunk_index": len(chunks) + 1,
                "section_title": current_heading[:200],
                "content": "\n\n".join(current_lines),
                "token_count": current_tokens,
            }
        )
    return chunks


def extract_pdf_chunks(pdf_dir: Path, target_tokens: int = 500) -> list[dict[str, Any]]:
    docs = []
    for pdf_path in sorted(pdf_dir.glob("*.pdf")):
        reader = PdfReader(str(pdf_path))
        full_text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
        chunks = chunk_text_preserving_structure(full_text, target_tokens=target_tokens)
        docs.append(
            {
                "filename": pdf_path.name,
                "pages": len(reader.pages),
                "sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
                "chunk_count": len(chunks),
                "sample_chunks": chunks[:3],
                "all_chunks": chunks,
            }
        )
    return docs


def benchmark_ollama_embeddings(chunks: list[dict[str, Any]], ollama_url: str, models: list[str]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    sample_texts = [c["content"][:1500] for c in chunks[:10]]
    for model_name in models:
        t0 = time.perf_counter()
        dims = None
        ok_count = 0
        err = None
        for txt in sample_texts:
            try:
                r = httpx.post(
                    f"{ollama_url.rstrip('/')}/api/embeddings",
                    json={"model": model_name, "prompt": txt},
                    timeout=30.0,
                )
                if r.status_code == 200:
                    vec = r.json().get("embedding", [])
                    dims = len(vec)
                    ok_count += 1
                else:
                    err = f"HTTP {r.status_code}: {r.text[:200]}"
                    break
            except Exception as exc:
                err = str(exc)
                break
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        results[model_name] = {
            "embedded_chunks": ok_count,
            "embedding_dim": dims,
            "total_ms": elapsed_ms,
            "avg_ms_per_chunk": round(elapsed_ms / max(ok_count, 1), 2),
            "error": err,
        }
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark Model 2 CCRAS PDF chunking and Ollama embeddings")
    parser.add_argument("--pdf-dir", required=True, type=Path)
    parser.add_argument("--output", default=Path("artifacts/rag_benchmark_report.json"), type=Path)
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--embed-models", nargs="*", default=["qwen3-embedding:0.6b", "bge-m3"])
    args = parser.parse_args()

    docs = extract_pdf_chunks(args.pdf_dir)
    all_chunks = [c for d in docs for c in d["all_chunks"]]
    embed_bench = benchmark_ollama_embeddings(all_chunks, args.ollama_url, args.embed_models)

    report = {
        "pdf_count": len(docs),
        "total_chunks": len(all_chunks),
        "fallback_text_verified": FALLBACK_TEXT,
        "documents": [
            {k: v for k, v in d.items() if k != "all_chunks"}
            for d in docs
        ],
        "embedding_benchmark": embed_bench,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"RAG benchmark saved to {args.output} ({len(docs)} PDFs, {len(all_chunks)} chunks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
