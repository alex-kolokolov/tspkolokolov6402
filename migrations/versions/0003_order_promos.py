"""Добавить каталог промокодов и сохранить скидку в заявке.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import context, op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode() or not any(
        check["name"] == "repairs_promo_discount_valid"
        for check in sa.inspect(op.get_bind()).get_check_constraints("repair_orders")
    ):
        op.add_column("repair_orders", sa.Column("promo_code", sa.String(32), nullable=True))
        op.add_column(
            "repair_orders",
            sa.Column("discount_kopecks", sa.Numeric(21, 0), server_default=sa.text("0"), nullable=False),
        )
        op.create_check_constraint(
            "repairs_promo_discount_valid",
            "repair_orders",
            "discount_kopecks >= 0 AND (promo_code IS NOT NULL OR discount_kopecks = 0)",
        )

    promo_codes = op.create_table(
        "promo_codes",
        sa.Column("code", sa.String(32), primary_key=True),
        sa.Column("discount_percent", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint("code ~ '^[A-Z0-9_-]+$'", name="promo_codes_code_format"),
        sa.CheckConstraint(
            "discount_percent BETWEEN 1 AND 100", name="promo_codes_percent_range"
        ),
    )
    op.bulk_insert(promo_codes, [{"code": "REPAIR10", "discount_percent": 10}])


def downgrade():
    op.drop_table("promo_codes")
    op.drop_constraint("repairs_promo_discount_valid", "repair_orders", type_="check")
    op.drop_column("repair_orders", "discount_kopecks")
    op.drop_column("repair_orders", "promo_code")
