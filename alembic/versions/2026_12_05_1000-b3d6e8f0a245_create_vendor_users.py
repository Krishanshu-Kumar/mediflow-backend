"""create vendor logins

Revision ID: b3d6e8f0a245
Revises: a2c5d7e9f134
Create Date: 2026-12-05 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b3d6e8f0a245'
down_revision: Union[str, Sequence[str], None] = 'a2c5d7e9f134'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the vendor logins table."""
    op.create_table('tb_vn_vendor_users',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('vendor_id', sa.UUID(), nullable=False),
    sa.Column('hashed_password', sa.Text(), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['vendor_id'], ['tb_vn_vendors.id'], name=op.f('fk_tb_vn_vendor_users_vendor_id_tb_vn_vendors')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tb_vn_vendor_users')),
    sa.UniqueConstraint('vendor_id', name=op.f('uq_tb_vn_vendor_users_vendor_id'))
    )


def downgrade() -> None:
    """Drop the vendor logins table."""
    op.drop_table('tb_vn_vendor_users')
