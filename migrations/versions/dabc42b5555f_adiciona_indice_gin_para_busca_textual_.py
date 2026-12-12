"""adiciona indice gin para busca textual em document_chunks

Revision ID: dabc42b5555f
Revises: c4754b85558e
Create Date: 2026-12-12 11:28:50.577663

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'dabc42b5555f'
down_revision: Union[str, Sequence[str], None] = 'c4754b85558e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_document_chunks_content_fts
        ON fastapi_crud.document_chunks
        USING gin (to_tsvector('portuguese', content))
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "DROP INDEX IF EXISTS fastapi_crud.ix_document_chunks_content_fts"
    )