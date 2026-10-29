"""Создать таблицы пользователей, устройств, услуг, заявок и истории.

Revision ID: 0001
Revises: None
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute(sa.text("""CREATE TABLE service_types (
	id BIGINT GENERATED ALWAYS AS IDENTITY,
	name VARCHAR(120) NOT NULL,
	description TEXT NOT NULL,
	price_kopecks BIGINT NOT NULL,
	version BIGINT DEFAULT 1 NOT NULL,
	is_active BOOLEAN DEFAULT true NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (name),
	CONSTRAINT services_version_positive CHECK (version > 0),
	CONSTRAINT services_price_nonnegative CHECK (price_kopecks >= 0),
	CONSTRAINT services_description_length CHECK (char_length(btrim(description)) BETWEEN 5 AND 2000),
	CONSTRAINT services_name_length CHECK (name = btrim(name) AND char_length(name) BETWEEN 3 AND 120)
)"""))
    op.execute(sa.text("""CREATE TABLE users (
	id BIGINT GENERATED ALWAYS AS IDENTITY,
	email VARCHAR(254) NOT NULL,
	password_hash VARCHAR(255) NOT NULL,
	full_name VARCHAR(100) NOT NULL,
	role VARCHAR(16) DEFAULT 'client' NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (email),
	CONSTRAINT users_name_length CHECK (char_length(btrim(full_name)) BETWEEN 2 AND 100),
	CONSTRAINT users_email_normalized CHECK (email = lower(btrim(email)) AND char_length(email) BETWEEN 3 AND 254),
	CONSTRAINT users_role_allowed CHECK (role IN ('client', 'technician'))
)"""))
    op.execute(sa.text("""CREATE TABLE devices (
	id BIGINT GENERATED ALWAYS AS IDENTITY,
	owner_id BIGINT NOT NULL,
	device_type VARCHAR(16) NOT NULL,
	manufacturer VARCHAR(80) NOT NULL,
	model VARCHAR(100) NOT NULL,
	serial_number VARCHAR(100),
	created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT devices_type_allowed CHECK (device_type IN ('phone', 'tablet', 'computer')),
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE RESTRICT,
	CONSTRAINT devices_model_length CHECK (char_length(btrim(model)) BETWEEN 1 AND 100),
	CONSTRAINT devices_manufacturer_length CHECK (char_length(btrim(manufacturer)) BETWEEN 1 AND 80),
	CONSTRAINT devices_serial_length CHECK (serial_number IS NULL OR char_length(btrim(serial_number)) BETWEEN 1 AND 100)
)"""))
    op.execute(sa.text("""CREATE INDEX devices_owner_idx ON devices (owner_id)"""))
    op.execute(sa.text("""CREATE TABLE repair_orders (
	id BIGINT GENERATED ALWAYS AS IDENTITY,
	device_id BIGINT NOT NULL,
	problem_description TEXT NOT NULL,
	status VARCHAR(16) DEFAULT 'new' NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT repairs_timestamp_order CHECK (updated_at >= created_at),
	FOREIGN KEY(device_id) REFERENCES devices (id) ON DELETE RESTRICT,
	CONSTRAINT repairs_status_allowed CHECK (status IN ('new', 'diagnostics', 'in_progress', 'ready', 'completed', 'cancelled')),
	CONSTRAINT repairs_description_length CHECK (char_length(btrim(problem_description)) BETWEEN 10 AND 3000)
)"""))
    op.execute(sa.text("""CREATE INDEX repairs_device_idx ON repair_orders (device_id, created_at DESC)"""))
    op.execute(sa.text("""CREATE UNIQUE INDEX repairs_one_active_per_device ON repair_orders (device_id) WHERE status IN ('new', 'diagnostics', 'in_progress', 'ready')"""))
    op.execute(sa.text("""CREATE INDEX repairs_status_idx ON repair_orders (status, created_at)"""))
    op.execute(sa.text("""CREATE TABLE order_services (
	order_id BIGINT NOT NULL,
	service_id BIGINT NOT NULL,
	price_kopecks_snapshot BIGINT NOT NULL,
	PRIMARY KEY (order_id, service_id),
	CONSTRAINT order_services_price_nonnegative CHECK (price_kopecks_snapshot >= 0),
	FOREIGN KEY(service_id) REFERENCES service_types (id) ON DELETE RESTRICT,
	FOREIGN KEY(order_id) REFERENCES repair_orders (id) ON DELETE RESTRICT
)"""))
    op.execute(sa.text("""CREATE INDEX order_services_service_idx ON order_services (service_id, order_id)"""))
    op.execute(sa.text("""CREATE TABLE order_status_history (
	id BIGINT GENERATED ALWAYS AS IDENTITY,
	order_id BIGINT NOT NULL,
	actor_id BIGINT NOT NULL,
	from_status VARCHAR(16),
	to_status VARCHAR(16) NOT NULL,
	comment TEXT,
	changed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT history_comment_length CHECK (comment IS NULL OR char_length(comment) <= 1000),
	CONSTRAINT history_to_allowed CHECK (to_status IN ('new', 'diagnostics', 'in_progress', 'ready', 'completed', 'cancelled')),
	FOREIGN KEY(order_id) REFERENCES repair_orders (id) ON DELETE RESTRICT,
	FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE RESTRICT,
	CONSTRAINT history_from_allowed CHECK (from_status IS NULL OR from_status IN ('new', 'diagnostics', 'in_progress', 'ready', 'completed', 'cancelled')),
	CONSTRAINT history_initial_state CHECK ((from_status IS NULL AND to_status = 'new') OR (from_status IS NOT NULL AND from_status <> to_status))
)"""))
    op.execute(sa.text("""CREATE INDEX history_actor_idx ON order_status_history (actor_id)"""))
    op.execute(sa.text("""CREATE UNIQUE INDEX history_one_initial_per_order ON order_status_history (order_id) WHERE from_status IS NULL"""))
    op.execute(sa.text("""CREATE INDEX history_order_idx ON order_status_history (order_id, changed_at, id)"""))


def downgrade():
    op.drop_table('order_status_history')
    op.drop_table('order_services')
    op.drop_table('repair_orders')
    op.drop_table('devices')
    op.drop_table('users')
    op.drop_table('service_types')
