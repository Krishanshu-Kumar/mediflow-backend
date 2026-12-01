"""add pdf_file and pdf_filename to tenants

Revision ID: e9a3b5c7d812
Revises: d8f2a4b6c790
Create Date: 2026-12-01 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e9a3b5c7d812'
down_revision: Union[str, Sequence[str], None] = 'd8f2a4b6c790'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('tb_gl_tenants', sa.Column('pdf_file', sa.LargeBinary(), nullable=True))
    op.add_column('tb_gl_tenants', sa.Column('pdf_filename', sa.String(length=255), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('tb_gl_tenants', 'pdf_filename')
    op.drop_column('tb_gl_tenants', 'pdf_file')
