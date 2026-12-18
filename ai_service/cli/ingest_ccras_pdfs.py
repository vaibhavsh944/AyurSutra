"""Batch CCRAS PDF Ingestion CLI for Model 2 (1024-dim pgvector + DocumentRegister).

Registers official CCRAS PDFs from D:\\DL\\datasets\\model2_rag_docs\\ into
document_register (DRAFT -> chunk preview -> ACTIVE only when --approved-by is set)
and indexes 1024-dim chunks into ai_document / ai_chunk.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

import httpx
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.session import SyncSessionLocal
from backend.app.models.ai import AiChunk, AiDocument
from backend.app.models.ai_governance import DocumentRegister
from backend.app.schemas.ai_governance import DocumentRegisterCreate
from backend.app.services.ai_governance_service import assert_governance_valid
from backend.app.services.assistant_service import EMBEDDING_DIM, ingest_document
from backend.app.services.model2_rag_service import register_document

CCRAS_DOCS = [
    ("CCRAS_Practical_Handbook_Panchakarma.pdf", "CCRAS Practical Handbook of Panchakarma Procedures", "SOP"),
    ("CCRAS_Evidence_Based_Ayurvedic_Practice.pdf", "CCRAS Evidence Based Ayurvedic Clinical Practice", "CLINICAL_GUIDELINE"),
    ("CCRAS_Clinical_Evaluation_Guidelines.pdf", "CCRAS General Guidelines for Clinical Evaluation", "CLINICAL_GUIDELINE"),
    ("CCRAS_Prakriti_SOP_Manual.pdf", "CCRAS Prakriti Assessment SOP Manual", "SOP"),
    ("CCRAS_STG_Dermatological_2026.pdf", "CCRAS Standard Treatment Guidelines - Dermatological (2026)", "CLINICAL_GUIDELINE"),
    ("CCRAS_STG_Metabolic_Disorders.pdf", "CCRAS Standard Treatment Guidelines - Metabolic Disorders", "CLINICAL_GUIDELINE"),
]


def verify_ai_service_embeddings_ready() -> None:
    """Refuse real PDF ingestion if self-trained 1024-dim PyTorch BiEncoder in ai_service is unreachable."""
    ai_url = os.environ.get("AI_SERVICE_URL", "http://127.0.0.1:8100").rstrip("/")
    try:
        r = httpx.post(
            f"{ai_url}/rag/embed",
            json={"texts": ["AyurSutra from-scratch embedding readiness check"]},
            timeout=15.0,
        )
        if r.status_code != 200:
            raise RuntimeError(f"ai_service returned HTTP {r.status_code}: {r.text[:200]}")
        vecs = r.json().get("embeddings") or []
        vec = vecs[0] if vecs else []
        if len(vec) != EMBEDDING_DIM:
            raise RuntimeError(
                f"ai_service /rag/embed returned dim={len(vec)}, expected {EMBEDDING_DIM}."
            )
    except Exception as exc:
        raise RuntimeError(
            f"Real PDF ingestion refused: ai_service ({ai_url}/rag/embed) is unreachable or invalid ({exc}). "
            "Start ayursutra-ai (port 8100) with trained rag_from_scratch_v1 bundle, or pass --allow-hash-fallback for tests."
        ) from exc


# Backwards-compatible alias
verify_ollama_embeddings_ready = verify_ai_service_embeddings_ready


def ingest_ccras_directory(
    db: Session,
    pdf_dir: Path,
    approved_by: str | None = None,
    user_id: str = "admin",
    device_id: str = "DEV-ADMIN-01",
    allow_hash_fallback: bool = False,
) -> list[dict]:
    assert_governance_valid(db, "document:register")
    if not allow_hash_fallback:
        verify_ollama_embeddings_ready()

    use_ollama = not allow_hash_fallback
    results = []
    for filename, title, doc_type in CCRAS_DOCS:
        pdf_path = pdf_dir / filename
        if not pdf_path.exists():
            raise FileNotFoundError(f"Missing CCRAS PDF: {pdf_path}")

        status_target = "ACTIVE" if (approved_by and approved_by.strip()) else "DRAFT"
        if status_target == "ACTIVE":
            existing_ai = db.scalars(
                select(AiDocument).where(
                    AiDocument.title == title,
                    AiDocument.status == "ACTIVE",
                    AiDocument.voided_at.is_(None),
                )
            ).first()
            if existing_ai is not None:
                existing_reg = db.scalars(
                    select(DocumentRegister).where(
                        DocumentRegister.title == title,
                        DocumentRegister.status == "ACTIVE",
                        DocumentRegister.voided_at.is_(None),
                    )
                ).first()
                existing_chunks = len(
                    db.scalars(
                        select(AiChunk.id).where(
                            AiChunk.document_id == existing_ai.id,
                            AiChunk.voided_at.is_(None),
                        )
                    ).all()
                )
                results.append(
                    {
                        "filename": filename,
                        "document_register_id": str(existing_reg.id) if existing_reg else "existing",
                        "ai_document_id": str(existing_ai.id),
                        "status": "SKIPPED_ALREADY_ACTIVE",
                        "chunks": existing_chunks,
                        "sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
                    }
                )
                continue

        reader = PdfReader(str(pdf_path))
        full_text = "\n\n".join((page.extract_text() or "").strip() for page in reader.pages if (page.extract_text() or "").strip())
        if not full_text:
            continue

        doc_text = full_text[:600000]
        req = DocumentRegisterCreate(
            title=title,
            doc_type=doc_type,
            language="en",
            version="1.0",
            source=f"CCRAS Official Publication ({filename})",
            approved_by=approved_by if status_target == "ACTIVE" else None,
            copyright_note="CCRAS Official Clinical Guideline — Institutional Educational & Clinical Reference Permission Verified",
            transliteration_enabled=True,
            status=status_target,
            content=doc_text,
            is_demo=False,
        )
        doc_reg, preview = register_document(db, req, user_id=user_id, device_id=device_id)

        ai_doc_id = None
        if status_target == "ACTIVE":
            ai_doc = ingest_document(
                db=db,
                title=title,
                doc_type=doc_type,
                content=doc_text,
                language="en",
                version="1.0",
                approved_by=approved_by or user_id,
                section_title=title,
                is_demo=False,
                user_id=user_id,
                device_id=device_id,
                use_ollama=use_ollama,
            )
            ai_doc_id = str(ai_doc.id)

        results.append(
            {
                "filename": filename,
                "document_register_id": str(doc_reg.id),
                "ai_document_id": ai_doc_id,
                "status": status_target,
                "chunks": preview.total_chunks,
                "sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
            }
        )
    return results


def ingest_faq_directory(
    db: Session,
    faq_dir: Path,
    approved_by: str | None = None,
    user_id: str = "admin",
    device_id: str = "DEV-ADMIN-01",
    allow_hash_fallback: bool = False,
) -> list[dict]:
    """Ingest patient-facing Markdown/TXT FAQ documents with corpus_type='PATIENT_FAQ'."""
    assert_governance_valid(db, "document:register")
    if not allow_hash_fallback:
        verify_ollama_embeddings_ready()

    if not faq_dir.exists():
        raise FileNotFoundError(f"Missing Patient FAQ directory: {faq_dir}")

    files = sorted(p for p in faq_dir.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".txt"})
    use_ollama = not allow_hash_fallback
    status_target = "ACTIVE" if (approved_by and approved_by.strip()) else "DRAFT"
    results = []
    for faq_path in files:
        text = faq_path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        first_line = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.strip()), faq_path.stem)
        title = (
            first_line[:180]
            if first_line.lower().startswith("patient guide")
            else f"Patient Guide: {first_line}"[:180]
        )
        if status_target == "ACTIVE":
            existing_ai = db.scalars(
                select(AiDocument).where(
                    AiDocument.title == title,
                    AiDocument.corpus_type == "PATIENT_FAQ",
                    AiDocument.status == "ACTIVE",
                    AiDocument.voided_at.is_(None),
                )
            ).first()
            if existing_ai is not None:
                existing_chunks = len(
                    db.scalars(
                        select(AiChunk.id).where(
                            AiChunk.document_id == existing_ai.id,
                            AiChunk.voided_at.is_(None),
                        )
                    ).all()
                )
                results.append(
                    {
                        "filename": faq_path.name,
                        "document_register_id": "existing",
                        "ai_document_id": str(existing_ai.id),
                        "status": "SKIPPED_ALREADY_ACTIVE",
                        "chunks": existing_chunks,
                        "sha256": hashlib.sha256(faq_path.read_bytes()).hexdigest(),
                    }
                )
                continue

        req = DocumentRegisterCreate(
            title=title,
            doc_type="PATIENT_FAQ",
            language="en",
            version="1.0",
            source=f"KLE AyurSutra Patient Logistics Guide ({faq_path.name})",
            approved_by=approved_by if status_target == "ACTIVE" else None,
            copyright_note="KLE Ayurvedic Hospital Patient Orientation & Logistics Guide",
            transliteration_enabled=True,
            status=status_target,
            content=text,
            is_demo=False,
        )
        doc_reg, preview = register_document(db, req, user_id=user_id, device_id=device_id)
        ai_doc_id = None
        if status_target == "ACTIVE":
            ai_doc = ingest_document(
                db=db,
                title=title,
                doc_type="PATIENT_FAQ",
                content=text,
                language="en",
                version="1.0",
                approved_by=approved_by or user_id,
                section_title=None,
                is_demo=False,
                user_id=user_id,
                device_id=device_id,
                use_ollama=use_ollama,
                corpus_type="PATIENT_FAQ",
            )
            ai_doc_id = str(ai_doc.id)
        results.append(
            {
                "filename": faq_path.name,
                "document_register_id": str(doc_reg.id),
                "ai_document_id": ai_doc_id,
                "status": status_target,
                "chunks": preview.total_chunks,
                "sha256": hashlib.sha256(faq_path.read_bytes()).hexdigest(),
            }
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest CCRAS PDFs or Patient FAQ docs into AyurSutra Model 2 (1024-dim)")
    parser.add_argument("--pdf-dir", default=Path("datasets/model2_rag_docs"), type=Path)
    parser.add_argument("--faq-dir", default=Path("datasets/patient_faq_docs"), type=Path)
    parser.add_argument("--corpus-type", choices=["CLINICAL", "PATIENT_FAQ", "WEBSITE_GUIDE"], default="CLINICAL")
    parser.add_argument("--approved-by", default=None, help="Approver staff ID; if omitted, stages as DRAFT")
    parser.add_argument(
        "--allow-hash-fallback",
        action="store_true",
        help="Allow deterministic hash fallback when ai_service is unreachable (for automated tests only)",
    )
    args = parser.parse_args()

    with SyncSessionLocal() as db:
        try:
            if args.corpus_type == "WEBSITE_GUIDE":
                from backend.app.services.hospital_knowledge_sync import sync_website_knowledge_document

                if not args.allow_hash_fallback:
                    verify_ai_service_embeddings_ready()
                doc = sync_website_knowledge_document(
                    db,
                    approved_by=args.approved_by or "admin",
                    use_model_embeddings=not args.allow_hash_fallback,
                )
                print(f"WEBSITE_GUIDE synced: id={doc.id} title={doc.title!r} chunks={len(doc.chunks)}")
                return 0
            if args.corpus_type == "PATIENT_FAQ":
                res = ingest_faq_directory(
                    db,
                    args.faq_dir,
                    approved_by=args.approved_by,
                    allow_hash_fallback=args.allow_hash_fallback,
                )
            else:
                res = ingest_ccras_directory(
                    db,
                    args.pdf_dir,
                    approved_by=args.approved_by,
                    allow_hash_fallback=args.allow_hash_fallback,
                )
            for r in res:
                print(f"{r['filename']}: status={r['status']} chunks={r['chunks']} doc_reg={r['document_register_id']}")
            return 0
        except Exception as exc:
            db.rollback()
            print(f"INGESTION FAILED: {exc}", file=sys.stderr)
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
