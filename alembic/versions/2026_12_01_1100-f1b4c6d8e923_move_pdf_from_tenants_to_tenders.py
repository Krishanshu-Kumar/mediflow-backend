"""move pdf_file and pdf_filename from tenants to tenders

Revision ID: f1b4c6d8e923
Revises: e9a3b5c7d812
Create Date: 2026-12-01 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1b4c6d8e923'
down_revision: Union[str, Sequence[str], None] = 'e9a3b5c7d812'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column('tb_gl_tenants', 'pdf_filename')
    op.drop_column('tb_gl_tenants', 'pdf_file')
    op.add_column('tb_tn_tenders', sa.Column('pdf_file', sa.LargeBinary(), nullable=True))
    op.add_column('tb_tn_tenders', sa.Column('pdf_filename', sa.String(length=255), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('tb_tn_tenders', 'pdf_filename')
    op.drop_column('tb_tn_tenders', 'pdf_file')
    op.add_column('tb_gl_tenants', sa.Column('pdf_file', sa.LargeBinary(), nullable=True))
    op.add_column('tb_gl_tenants', sa.Column('pdf_filename', sa.String(length=255), nullable=True))
