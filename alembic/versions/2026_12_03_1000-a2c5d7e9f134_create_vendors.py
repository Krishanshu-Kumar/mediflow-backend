"""create vendors and seed vendor_status master codes

Revision ID: a2c5d7e9f134
Revises: f1b4c6d8e923
Create Date: 2026-12-03 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a2c5d7e9f134'
down_revision: Union[str, Sequence[str], None] = 'f1b4c6d8e923'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Seed category 6000 = vendor_status, then create the vendors table."""
    master_codes = sa.table(
        'tb_gl_master_codes',
        sa.column('code', sa.Integer),
        sa.column('category_name', sa.String),
        sa.column('value', sa.String),
        sa.column('display_name', sa.String),
    )
    op.bulk_insert(master_codes, [
        {"code": 6001, "category_name": "vendor_status", "value": "pending", "display_name": "Pending"},
        {"code": 6002, "category_name": "vendor_status", "value": "approved", "display_name": "Approved"},
        {"code": 6003, "category_name": "vendor_status", "value": "rejected", "display_name": "Rejected"},
        {"code": 6004, "category_name": "vendor_status", "value": "blacklisted", "display_name": "Blacklisted"},
    ])

    op.create_table('tb_vn_vendors',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('vendor_code', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('contact_person', sa.String(length=255), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('phone', sa.String(length=20), nullable=False),
    sa.Column('address', sa.Text(), nullable=False),
    sa.Column('city', sa.String(length=100), nullable=False),
    sa.Column('state', sa.String(length=100), nullable=True),
    sa.Column('postal_code', sa.String(length=20), nullable=True),
    sa.Column('country', sa.String(length=2), nullable=False),
    sa.Column('tax_id', sa.String(length=50), nullable=True),
    sa.Column('drug_license_no', sa.String(length=100), nullable=True),
    sa.Column('drug_license_expiry', sa.Date(), nullable=True),
    sa.Column('supplies_medicine', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('supplies_equipment', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('status_code', sa.Integer(), server_default='6001', nullable=False),
    sa.Column('status_reason', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('updated_by', sa.UUID(), nullable=True),
    sa.CheckConstraint("btrim(name) <> ''", name=op.f('ck_tb_vn_vendors_name_not_blank')),
    sa.CheckConstraint("btrim(contact_person) <> ''", name=op.f('ck_tb_vn_vendors_contact_person_not_blank')),
    sa.CheckConstraint('email = lower(email)', name=op.f('ck_tb_vn_vendors_email_lowercase')),
    sa.CheckConstraint("country ~ '^[A-Z]{2}$'", name=op.f('ck_tb_vn_vendors_country_format')),
    sa.CheckConstraint('supplies_medicine OR supplies_equipment', name=op.f('ck_tb_vn_vendors_supplies_something')),
    sa.CheckConstraint('NOT supplies_medicine OR (drug_license_no IS NOT NULL AND drug_license_expiry IS NOT NULL)', name=op.f('ck_tb_vn_vendors_medicine_needs_drug_license')),
    sa.CheckConstraint('status_code BETWEEN 6001 AND 6999', name=op.f('ck_tb_vn_vendors_status_code_is_vendor_status')),
    sa.ForeignKeyConstraint(['status_code'], ['tb_gl_master_codes.code'], name=op.f('fk_tb_vn_vendors_status_code_tb_gl_master_codes')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tb_vn_vendors')),
    sa.UniqueConstraint('vendor_code', name=op.f('uq_tb_vn_vendors_vendor_code')),
    sa.UniqueConstraint('email', name=op.f('uq_tb_vn_vendors_email')),
    sa.UniqueConstraint('country', 'tax_id', name=op.f('uq_tb_vn_vendors_country_tax_id'))
    )
    # Added separately: create_table skips use_alter foreign keys
    op.create_foreign_key(op.f('fk_tb_vn_vendors_created_by_tb_auth_users'), 'tb_vn_vendors', 'tb_auth_users', ['created_by'], ['id'], use_alter=True)
    op.create_foreign_key(op.f('fk_tb_vn_vendors_updated_by_tb_auth_users'), 'tb_vn_vendors', 'tb_auth_users', ['updated_by'], ['id'], use_alter=True)


def downgrade() -> None:
    """Drop the vendors table and the status codes."""
    op.drop_table('tb_vn_vendors')
    op.execute("DELETE FROM tb_gl_master_codes WHERE code BETWEEN 6001 AND 6999")
