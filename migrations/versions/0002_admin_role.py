"""Добавить администратора, назначающего пользователям роль мастера.

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("users_role_allowed", "users", type_="check")
    op.create_check_constraint("users_role_allowed", "users", "role IN ('client', 'technician', 'admin')")


def downgrade():
    # Не превращаем администратора в клиента молча. При наличии администраторов
    # PostgreSQL отвергнет старое ограничение и откатит всю транзакцию миграции.
    op.drop_constraint("users_role_allowed", "users", type_="check")
    op.create_check_constraint("users_role_allowed", "users", "role IN ('client', 'technician')")
