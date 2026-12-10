"""WP-AI-INT-1 Migration Up/Down & Schema Integrity Tests.

Verifies `0031_ai_portal_integration`:
- Upgrade creates `ai_corpus_type`, adds `ai_document.corpus_type`, creates `patient_prakriti_intake`,
  creates partial indexes, grants `ayursutra_app` privileges, and seeds patient AI permissions.
- Downgrade cleanly removes all `0031` schema objects and seeded permissions without disturbing
  existing `0030` data (`ai_document`, `ai_chunk`).
- Re-upgrade restores everything cleanly and aligns with SQLAlchemy ORM models.
"""

from pathlib import Path
import uuid

import psycopg2
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from backend.app.core.config import get_settings
from backend.app.db.session import SyncSessionLocal
from backend.app.models import AiDocument, PatientPrakritiIntake

settings = get_settings()

REV_0030 = "0030_ai_chunk_1024_integrity"
REV_0031 = "0031_ai_portal_integration"


def _alembic_cfg() -> Config:
    root_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(root_dir / "backend" / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", settings.migration_sync_url)
    return cfg


def _pg_conn():
    return psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_OWNER_USER,
        password=settings.DB_OWNER_PASSWORD,
    )


def _assert_upgraded_state(expected_doc_count: int, expected_chunk_count: int) -> None:
    conn = _pg_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version_num FROM alembic_version;")
            assert cur.fetchall() == [(REV_0031,)]

            # 1. Enum ai_corpus_type
            cur.execute("""
                SELECT e.enumlabel
                FROM pg_type t
                JOIN pg_enum e ON t.oid = e.enumtypid
                WHERE t.typname = 'ai_corpus_type'
                ORDER BY e.enumsortorder;
            """)
            assert [r[0] for r in cur.fetchall()] == ["CLINICAL", "PATIENT_FAQ"]

            # 2. ai_document.corpus_type + partial index + preserved data
            cur.execute("""
                SELECT data_type, udt_name, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'ai_document' AND column_name = 'corpus_type';
            """)
            col = cur.fetchone()
            assert col is not None
            assert col[1] == "ai_corpus_type"
            assert col[2] == "NO"
            assert "CLINICAL" in (col[3] or "")

            cur.execute("SELECT COUNT(*), COUNT(*) FILTER (WHERE corpus_type = 'CLINICAL') FROM ai_document;")
            doc_cnt, clinical_cnt = cur.fetchone()
            assert doc_cnt == expected_doc_count
            assert clinical_cnt >= expected_doc_count

            cur.execute("SELECT COUNT(*) FROM ai_chunk;")
            assert cur.fetchone()[0] == expected_chunk_count

            cur.execute("""
                SELECT indexname FROM pg_indexes
                WHERE schemaname = 'public' AND indexname IN (
                    'ix_ai_document_corpus',
                    'ix_prakriti_intake_lookup',
                    'ix_prakriti_intake_prereg'
                );
            """)
            found_indexes = {r[0] for r in cur.fetchall()}
            assert found_indexes == {
                "ix_ai_document_corpus",
                "ix_prakriti_intake_lookup",
                "ix_prakriti_intake_prereg",
            }

            # 3. patient_prakriti_intake columns
            cur.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'patient_prakriti_intake';
            """)
            cols = {r[0] for r in cur.fetchall()}
            expected_cols = {
                "id",
                "created_at",
                "created_by",
                "created_device",
                "updated_at",
                "updated_by",
                "version",
                "voided_at",
                "voided_by",
                "void_reason_code",
                "prereg_id",
                "visit_id",
                "uhid",
                "form_version",
                "answers",
                "who_answered",
                "acute_illness",
                "language",
                "is_consumed",
                "consumed_at",
                "consumed_by",
            }
            assert expected_cols.issubset(cols)

            # 4. Seeded permissions & RECEPTION role mapping
            cur.execute("""
                SELECT code FROM permission
                WHERE code IN ('ai:patient_faq', 'prakriti:patient_submit')
                ORDER BY code;
            """)
            assert [r[0] for r in cur.fetchall()] == ["ai:patient_faq", "prakriti:patient_submit"]

            cur.execute("""
                SELECT role_id, permission_code
                FROM role_permission
                WHERE role_id = 'RECEPTION' AND permission_code = 'prakriti:patient_submit';
            """)
            assert cur.fetchall() == [("RECEPTION", "prakriti:patient_submit")]
    finally:
        conn.close()


def _assert_downgraded_state(expected_doc_count: int, expected_chunk_count: int) -> None:
    conn = _pg_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version_num FROM alembic_version;")
            assert cur.fetchall() == [(REV_0030,)]

            cur.execute("SELECT to_regclass('public.patient_prakriti_intake');")
            assert cur.fetchone()[0] is None

            cur.execute("""
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'ai_document' AND column_name = 'corpus_type';
            """)
            assert cur.fetchone() is None

            cur.execute("SELECT 1 FROM pg_type WHERE typname = 'ai_corpus_type';")
            assert cur.fetchone() is None

            cur.execute("""
                SELECT code FROM permission
                WHERE code IN ('ai:patient_faq', 'prakriti:patient_submit');
            """)
            assert cur.fetchall() == []

            cur.execute("""
                SELECT 1 FROM role_permission
                WHERE permission_code IN ('ai:patient_faq', 'prakriti:patient_submit');
            """)
            assert cur.fetchall() == []

            # Existing corpus rows & chunks preserved
            cur.execute("SELECT COUNT(*) FROM ai_document;")
            assert cur.fetchone()[0] == expected_doc_count
            cur.execute("SELECT COUNT(*) FROM ai_chunk;")
            assert cur.fetchone()[0] == expected_chunk_count
    finally:
        conn.close()


def test_wp_ai_int_1_migration_up_down_and_orm() -> None:
    """Test 0031_ai_portal_integration up -> down -> up and verify ORM + constraints."""
    cfg = _alembic_cfg()

    conn = _pg_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM ai_document;")
            doc_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM ai_chunk;")
            chunk_count = cur.fetchone()[0]
    finally:
        conn.close()

    # 1. Upgrade to 0031
    command.upgrade(cfg, REV_0031)
    _assert_upgraded_state(doc_count, chunk_count)

    # 2. Downgrade cleanly back to 0030 without data loss
    command.downgrade(cfg, REV_0030)
    _assert_downgraded_state(doc_count, chunk_count)

    # 3. Re-upgrade to 0031 (head)
    command.upgrade(cfg, REV_0031)
    _assert_upgraded_state(doc_count, chunk_count)

    # 4. Verify ORM models and DB check constraint work cleanly
    session = SyncSessionLocal()
    try:
        doc = session.query(AiDocument).first()
        if doc is not None:
            assert doc.corpus_type == "CLINICAL"

        # Invalid who_answered must fail CHECK constraint
        with pytest.raises(Exception):
            session.execute(
                text("""
                    INSERT INTO patient_prakriti_intake (id, answers, who_answered)
                    VALUES (:id, '{}'::jsonb, 'BOT')
                """),
                {"id": str(uuid.uuid4())},
            )
            session.commit()
        session.rollback()

        # Valid ORM insert + rollback cleanup
        intake = PatientPrakritiIntake(
            visit_id="V-TEST-0001",
            uhid="AS-2026-000001-1",
            answers={"q001": "V"},
            who_answered="PATIENT",
            acute_illness=False,
            language="kn",
        )
        session.add(intake)
        session.flush()
        assert intake.id is not None
        assert intake.form_version == "NIMHANS_BPI_V1"
        assert intake.is_consumed is False
        session.rollback()
    finally:
        session.close()
