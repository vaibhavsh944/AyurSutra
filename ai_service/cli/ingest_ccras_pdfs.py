"""CLI & reusable ingester for CCRAS official PDFs and Hospital Logistics Markdown FAQs.

Extracts PDF pages one by one (no arbitrary 600k truncation), preserves real PDF
page numbers, splits cleanly on major Ayurvedic procedure headings and contiguous
tables, tags domain/authority metadata, and computes 1024-dim embeddings via the
from-scratch PyTorch Bi-Encoder in ai_service (/rag/embed).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_service.app.rag_chunking import (
    chunk_pages_structured,
    extract_pdf_pages,
    infer_doc_authority_and_domain,
)
from backend.app.db.session import SyncSessionLocal
from backend.app.models.ai import AiDocument
from backend.app.models.ai_governance import GovernanceRecord
from backend.app.services.assistant_service import _invalidate_rag_caches, ingest_document, retire_document

# Approved CCRAS Clinical Reference Manuals (all 6 retained intact)
CCRAS_DOCS: list[tuple[str, str, str]] = [
    ("CCRAS_Practical_Handbook_Panchakarma.pdf", "CCRAS Practical Handbook of Panchakarma Procedures", "SOP"),
    ("CCRAS_Evidence_Based_Ayurvedic_Practice.pdf", "CCRAS Evidence Based Ayurvedic Clinical Practice", "CLINICAL_GUIDELINE"),
    ("CCRAS_Clinical_Evaluation_Guidelines.pdf", "CCRAS General Guidelines for Clinical Evaluation", "CLINICAL_GUIDELINE"),
    ("CCRAS_Prakriti_SOP_Manual.pdf", "CCRAS Prakriti Assessment SOP Manual", "SOP"),
    ("CCRAS_STG_Dermatological_2026.pdf", "CCRAS Standard Treatment Guidelines - Dermatological (2026)", "CLINICAL_GUIDELINE"),
    ("CCRAS_STG_Metabolic_Disorders.pdf", "CCRAS Standard Treatment Guidelines - Metabolic Disorders", "CLINICAL_GUIDELINE"),
]


def verify_ai_service_embeddings_ready() -> None:
    """Ensure the from-scratch PyTorch RAG Bi-Encoder (/rag/embed) is reachable."""
    ai_url = os.environ.get("AI_SERVICE_URL", "http://127.0.0.1:8100").rstrip("/")
    try:
        r = httpx.post(
            f"{ai_url}/rag/embed",
            json={"texts": ["Ayurvedic Panchakarma Vamana Virechana Basti verification probe"]},
            timeout=10.0,
        )
        if r.status_code != 200 or not r.json().get("embeddings"):
            raise RuntimeError(f"ai_service returned HTTP {r.status_code}: {r.text[:200]}")
    except Exception as exc:
        ollama_url = os.environ.get("OLLAMA_URL", "").strip()
        if ollama_url and "59999" in ollama_url:
            raise RuntimeError(
                f"Real PDF ingestion refused: ai_service /rag/embed at {ai_url} is unreachable ({exc}). "
                "Start ai_service before ingesting real clinical guidelines."
            ) from exc
        raise RuntimeError(
            f"Real PDF ingestion refused: ai_service /rag/embed at {ai_url} is unreachable ({exc}). "
            "Start ai_service before ingesting real clinical guidelines."
        ) from exc


def _resolve_approver_id(db: Session, approved_by: str | None) -> str:
    if approved_by and approved_by.strip():
        return approved_by.strip()
    gov = db.scalars(select(GovernanceRecord).where(GovernanceRecord.is_active.is_(True))).first()
    return gov.updated_by if gov and gov.updated_by else "admin"


def ingest_ccras_directory(
    db: Session,
    pdf_dir: Path,
    approved_by: str | None = None,
    allow_hash_fallback: bool = False,
    version: str = "2.0",
    rechunk: bool = False,
) -> list[dict]:
    """Parse all 6 CCRAS PDFs page-by-page, assign domain/authority metadata, embed, and store."""
    if not pdf_dir.exists() or not pdf_dir.is_dir():
        raise FileNotFoundError(f"PDF directory not found: {pdf_dir}")

    if not allow_hash_fallback:
        verify_ai_service_embeddings_ready()

    use_ollama = not allow_hash_fallback
    user_id = _resolve_approver_id(db, approved_by)
    status_target = "ACTIVE" if (approved_by and approved_by.strip()) else "DRAFT"

    summary: list[dict] = []
    for filename, title, doc_type in CCRAS_DOCS:
        pdf_path = pdf_dir / filename
        if not pdf_path.exists():
            summary.append({"filename": filename, "title": title, "status": "MISSING"})
            continue

        existing_docs = db.scalars(
            select(AiDocument).where(
                AiDocument.title == title,
                AiDocument.status == "ACTIVE",
                AiDocument.corpus_type == "CLINICAL",
            )
        ).all()

        if existing_docs and not rechunk:
            summary.append(
                {
                    "filename": filename,
                    "title": title,
                    "status": "SKIPPED_ALREADY_ACTIVE",
                    "doc_id": str(existing_docs[0].id),
                }
            )
            continue

        pages = extract_pdf_pages(pdf_path)
        if not pages:
            summary.append({"filename": filename, "title": title, "status": "EMPTY_TEXT"})
            continue

        auth_tier, auth_weight, doc_domain = infer_doc_authority_and_domain(
            title=title,
            doc_type=doc_type,
            corpus_type="CLINICAL",
            source_filename=filename,
        )
        parsed_chunks = chunk_pages_structured(
            pages,
            doc_title=title,
            doc_type=doc_type,
            corpus_type="CLINICAL",
            source_filename=filename,
            target_words=240,
            max_words=330,
            overlap_words=40,
        )
        chunk_dicts = [
            {
                "section_title": c.section_title,
                "content": c.content,
                "token_count": c.token_count,
                "keywords_text": c.keywords_text,
                "source_filename": c.source_filename,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "clinical_domain": c.clinical_domain,
                "authority_priority": c.authority_priority,
                "chunk_metadata": c.chunk_metadata,
            }
            for c in parsed_chunks
        ]

        # Retire previous active versions only after new chunks parsed cleanly
        for old_doc in existing_docs:
            retire_document(db, old_doc.id, user_id=user_id)

        raw_joined = "\n\n".join(txt for _, txt in pages)
        doc = ingest_document(
            db=db,
            title=title,
            doc_type=doc_type,
            content=raw_joined,
            language="en",
            version=version,
            approved_by=approved_by if status_target == "ACTIVE" else None,
            section_title=title,
            is_demo=False,
            use_ollama=use_ollama,
            corpus_type="CLINICAL",
            parsed_chunks=chunk_dicts,
            source_filename=filename,
            authority_tier=auth_tier,
            authority_weight=auth_weight,
            clinical_domain=doc_domain,
        )
        if status_target == "DRAFT":
            doc.status = "DRAFT"
            doc.approved_by = approved_by or user_id
            db.commit()
            db.refresh(doc)

        summary.append(
            {
                "filename": filename,
                "title": title,
                "status": f"INGESTED_{status_target}",
                "doc_id": str(doc.id),
                "version": version,
                "pages_parsed": len(pages),
                "chunks": len(doc.chunks),
                "authority_tier": auth_tier,
                "clinical_domain": doc_domain,
            }
        )
    _invalidate_rag_caches()
    return summary


def ingest_faq_directory(
    db: Session,
    faq_dir: Path,
    approved_by: str | None = None,
    allow_hash_fallback: bool = False,
    version: str = "2.0",
    rechunk: bool = False,
) -> list[dict]:
    """Ingest patient-facing Markdown logistics & preparation guides into PATIENT_FAQ corpus."""
    if not faq_dir.exists() or not faq_dir.is_dir():
        raise FileNotFoundError(f"FAQ directory not found: {faq_dir}")

    if not allow_hash_fallback:
        verify_ai_service_embeddings_ready()

    use_ollama = not allow_hash_fallback
    user_id = _resolve_approver_id(db, approved_by)
    status_target = "ACTIVE" if (approved_by and approved_by.strip()) else "DRAFT"

    files = sorted(p for p in faq_dir.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".txt"})
    summary: list[dict] = []
    for path in files:
        raw_text = path.read_text(encoding="utf-8", errors="ignore").strip()
        if len(raw_text) < 50:
            summary.append({"filename": path.name, "status": "EMPTY_TEXT"})
            continue

        title = path.stem.replace("_", " ").title()
        for line in raw_text.splitlines():
            s = line.strip()
            if s.startswith("# "):
                cleaned_h1 = s[2:].strip()
                if not cleaned_h1.lower().startswith("patient guide"):
                    title = f"Patient Guide: {cleaned_h1}"
                else:
                    title = cleaned_h1
                break

        existing_docs = db.scalars(
            select(AiDocument).where(
                AiDocument.title == title,
                AiDocument.status == "ACTIVE",
                AiDocument.corpus_type == "PATIENT_FAQ",
            )
        ).all()
        if existing_docs and not rechunk:
            summary.append(
                {
                    "filename": path.name,
                    "title": title,
                    "status": "SKIPPED_ALREADY_ACTIVE",
                    "doc_id": str(existing_docs[0].id),
                }
            )
            continue

        auth_tier, auth_weight, doc_domain = infer_doc_authority_and_domain(
            title=title,
            doc_type="PATIENT_FAQ",
            corpus_type="PATIENT_FAQ",
            source_filename=path.name,
        )
        for old_doc in existing_docs:
            retire_document(db, old_doc.id, user_id=user_id)

        doc = ingest_document(
            db=db,
            title=title,
            doc_type="PATIENT_FAQ",
            content=raw_text,
            language="en",
            version=version,
            approved_by=approved_by if status_target == "ACTIVE" else None,
            section_title=title,
            is_demo=False,
            use_ollama=use_ollama,
            corpus_type="PATIENT_FAQ",
            source_filename=path.name,
            authority_tier=auth_tier,
            authority_weight=auth_weight,
            clinical_domain=doc_domain,
        )
        if status_target == "DRAFT":
            doc.status = "DRAFT"
            doc.approved_by = approved_by or user_id
            db.commit()
            db.refresh(doc)

        summary.append(
            {
                "filename": path.name,
                "title": title,
                "status": f"INGESTED_{status_target}",
                "doc_id": str(doc.id),
                "version": version,
                "chunks": len(doc.chunks),
            }
        )
    _invalidate_rag_caches()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest CCRAS PDFs or Patient FAQ docs into AyurSutra Model 2")
    parser.add_argument("--pdf-dir", default=Path("datasets/model2_rag_docs"), type=Path)
    parser.add_argument("--faq-dir", default=Path("datasets/patient_faq_docs"), type=Path)
    parser.add_argument("--corpus-type", choices=["CLINICAL", "PATIENT_FAQ", "WEBSITE_GUIDE"], default="CLINICAL")
    parser.add_argument("--approved-by", default=None, help="Approver staff ID; if omitted, stages as DRAFT.")
    parser.add_argument("--version", default="2.0", help="Document version tag for newly ingested corpus")
    parser.add_argument("--rechunk", action="store_true", help="Retire existing active copies and re-ingest with updated page chunks")
    parser.add_argument(
        "--allow-hash-fallback",
        action="store_true",
        help="Offline/unit-test only: allow deterministic hash embeddings if ai_service is offline.",
    )
    args = parser.parse_args()

    if not args.allow_hash_fallback:
        os.environ.setdefault("RAG_USE_AI_SERVICE", "true")

    with SyncSessionLocal() as db:
        if args.corpus_type == "WEBSITE_GUIDE":
            from backend.app.services.hospital_knowledge_sync import sync_website_knowledge_document

            res = sync_website_knowledge_document(
                db,
                approved_by=args.approved_by or "admin",
                use_model_embeddings=not args.allow_hash_fallback,
            )
            print([res])
        elif args.corpus_type == "PATIENT_FAQ":
            res = ingest_faq_directory(
                db,
                args.faq_dir,
                approved_by=args.approved_by,
                allow_hash_fallback=args.allow_hash_fallback,
                version=args.version,
                rechunk=args.rechunk,
            )
            print(res)
        else:
            res = ingest_ccras_directory(
                db,
                args.pdf_dir,
                approved_by=args.approved_by,
                allow_hash_fallback=args.allow_hash_fallback,
                version=args.version,
                rechunk=args.rechunk,
            )
            print(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
