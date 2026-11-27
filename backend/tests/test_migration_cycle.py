"""Reversible Alembic Migration Cycle Tests.

PRD Section 6.1 (P0-ENV-4) & Section 9:
- Continuous checks on every change: migration up and down test.
- Every migration is reversible.
"""

from pathlib import Path

import psycopg2
from alembic.config import Config
from backend.app.core.config import get_settings

from alembic import command

settings = get_settings()


def test_migration_up_and_down_cycle() -> None:
    """Verify migrations cleanly downgrade to base and upgrade back to head."""
    root_dir = Path(__file__).resolve().parents[2]
    alembic_ini_path = root_dir / "backend" / "alembic.ini"
    alembic_cfg = Config(str(alembic_ini_path))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.migration_sync_url)

    # 1. Downgrade to base
    command.downgrade(alembic_cfg, "base")

    # Verify tables dropped in base
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_OWNER_USER,
        password=settings.DB_OWNER_PASSWORD,
    )
    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name IN ('business_record', 'setting', 'reason_code');
        """)
        tables_at_base = cur.fetchall()
        assert len(tables_at_base) == 0, f"Expected 0 tables at base, found {tables_at_base}"
    conn.close()

    # 2. Upgrade back to head
    command.upgrade(alembic_cfg, "head")

    # Verify tables restored at head
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_OWNER_USER,
        password=settings.DB_OWNER_PASSWORD,
    )
    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name IN ('business_record', 'setting', 'reason_code', 'login_session');
        """)
        tables_at_head = [r[0] for r in cur.fetchall()]
        assert "business_record" in tables_at_head
        assert "setting" in tables_at_head
        assert "reason_code" in tables_at_head
        assert "login_session" in tables_at_head
    conn.close()
