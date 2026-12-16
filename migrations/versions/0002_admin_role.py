from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("users_role_allowed", "users", type_="check")
    op.create_check_constraint("users_role_allowed", "users", "role IN ('client', 'technician', 'admin')")


def downgrade():
    op.drop_constraint("users_role_allowed", "users", type_="check")
    op.create_check_constraint("users_role_allowed", "users", "role IN ('client', 'technician')")
