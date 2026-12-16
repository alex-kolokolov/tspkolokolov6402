import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("LOCK TABLE notification_outbox IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM notification_outbox) THEN
                RAISE EXCEPTION 'В notification_outbox есть события. Дождитесь их отправки старой версией API.';
            END IF;
        END $$;
    """)
    op.drop_table("notification_outbox")


def downgrade():
    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.CheckConstraint(
            "user_id IS NOT NULL OR event_type = 'order.created'",
            name="notification_outbox_recipient_required",
        ),
    )
