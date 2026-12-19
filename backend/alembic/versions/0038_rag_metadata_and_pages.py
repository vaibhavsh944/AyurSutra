"""Add page numbers, filename, clinical domain & authority tier metadata to AI documents and chunks.

Revision ID: 0038_rag_metadata_and_pages
Revises: 0037_avail_sync_notifications
Create Date: 2026-12-19 11:15:00.000000
"""

from typing import Sequence, Union
from alembic import op

revision: str = "0038_rag_metadata_and_pages"
down_revision: Union[str, None] = "0037_avail_sync_notifications"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE ai_document
            ADD COLUMN IF NOT EXISTS source_filename VARCHAR(256),
            ADD COLUMN IF NOT EXISTS authority_tier VARCHAR(32) NOT NULL DEFAULT 'GENERAL',
            ADD COLUMN IF NOT EXISTS authority_weight DOUBLE PRECISION NOT NULL DEFAULT 1.0,
            ADD COLUMN IF NOT EXISTS clinical_domain VARCHAR(64);

        ALTER TABLE ai_chunk
            ADD COLUMN IF NOT EXISTS source_filename VARCHAR(256),
            ADD COLUMN IF NOT EXISTS page_start INTEGER,
            ADD COLUMN IF NOT EXISTS page_end INTEGER,
            ADD COLUMN IF NOT EXISTS clinical_domain VARCHAR(64),
            ADD COLUMN IF NOT EXISTS authority_priority DOUBLE PRECISION NOT NULL DEFAULT 1.0,
            ADD COLUMN IF NOT EXISTS chunk_metadata JSONB;

        CREATE INDEX IF NOT EXISTS ix_ai_document_authority_tier ON ai_document (authority_tier);
        CREATE INDEX IF NOT EXISTS ix_ai_chunk_clinical_domain ON ai_chunk (clinical_domain);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS ix_ai_chunk_clinical_domain;
        DROP INDEX IF EXISTS ix_ai_document_authority_tier;

        ALTER TABLE ai_chunk
            DROP COLUMN IF EXISTS chunk_metadata,
            DROP COLUMN IF EXISTS authority_priority,
            DROP COLUMN IF EXISTS clinical_domain,
            DROP COLUMN IF EXISTS page_end,
            DROP COLUMN IF EXISTS page_start,
            DROP COLUMN IF EXISTS source_filename;

        ALTER TABLE ai_document
            DROP COLUMN IF EXISTS clinical_domain,
            DROP COLUMN IF EXISTS authority_weight,
            DROP COLUMN IF EXISTS authority_tier,
            DROP COLUMN IF EXISTS source_filename;
        """
    )
