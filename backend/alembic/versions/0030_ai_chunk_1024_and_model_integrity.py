"""AI Chunk 1024-dim vector + tsvector index and ModelRegistry integrity columns.

Revision ID: 0030_ai_chunk_1024_and_model_integrity
Revises: 0029_v2_wp3_patient_kiosk
Create Date: 2026-11-27 00:42:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0030_ai_chunk_1024_integrity"
down_revision: Union[str, None] = "0029_v2_wp3_patient_kiosk"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. ModelRegistry integrity & demo isolation columns
    op.execute("""
        ALTER TABLE model_registry
            ADD COLUMN IF NOT EXISTS is_demo BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS sha256_hash VARCHAR(64),
            ADD COLUMN IF NOT EXISTS artifact_path VARCHAR(512);
    """)

    # 2. Upgrade ai_chunk.embedding from vector(384) to vector(1024) for qwen3-embedding:0.6b / bge-m3
    op.execute("""
        UPDATE ai_chunk SET embedding = NULL WHERE embedding IS NOT NULL;
        ALTER TABLE ai_chunk
            ALTER COLUMN embedding TYPE vector(1024);
    """)

    # 3. Add tsvector keyword column + GIN index on ai_chunk
    op.execute("""
        ALTER TABLE ai_chunk
            ADD COLUMN IF NOT EXISTS content_tsv tsvector
            GENERATED ALWAYS AS (
                to_tsvector('english', coalesce(section_title, '') || ' ' || content || ' ' || coalesce(keywords_text, ''))
            ) STORED;
        CREATE INDEX IF NOT EXISTS ix_ai_chunk_content_tsv ON ai_chunk USING GIN (content_tsv);
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_ai_chunk_content_tsv;")
    op.execute("ALTER TABLE ai_chunk DROP COLUMN IF EXISTS content_tsv;")
    op.execute("""
        UPDATE ai_chunk SET embedding = NULL WHERE embedding IS NOT NULL;
        ALTER TABLE ai_chunk
            ALTER COLUMN embedding TYPE vector(384);
    """)
    op.execute("""
        ALTER TABLE model_registry
            DROP COLUMN IF EXISTS artifact_path,
            DROP COLUMN IF EXISTS sha256_hash,
            DROP COLUMN IF EXISTS is_demo;
    """)
