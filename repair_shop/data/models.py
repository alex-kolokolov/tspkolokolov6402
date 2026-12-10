from datetime import datetime
from decimal import Decimal
from typing import Optional, List

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

STATUSES = "'new', 'diagnostics', 'in_progress', 'ready', 'completed', 'cancelled'"
ACTIVE_STATUSES = ("new", "diagnostics", "in_progress", "ready")


class Base(DeclarativeBase):
    pass


class PendingNotification(Base):
    __tablename__ = "notification_outbox"
    __table_args__ = (
        CheckConstraint(
            "user_id IS NOT NULL OR event_type = 'order.created'",
            name="notification_outbox_recipient_required",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(32))
    user_id: Mapped[int | None] = mapped_column(BigInteger)
    order_id: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16))


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "email = lower(btrim(email)) AND char_length(email) BETWEEN 3 AND 254",
            name="users_email_normalized",
        ),
        CheckConstraint(
            "char_length(btrim(full_name)) BETWEEN 2 AND 100", name="users_name_length"
        ),
        CheckConstraint(
            "role IN ('client', 'technician', 'admin')", name="users_role_allowed"
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(16), server_default=text("'client'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    devices: Mapped[List["Device"]] = relationship(
        lazy="raise", back_populates="owner", passive_deletes="all"
    )


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint(
            "device_type IN ('phone', 'tablet', 'computer')",
            name="devices_type_allowed",
        ),
        CheckConstraint(
            "char_length(btrim(manufacturer)) BETWEEN 1 AND 80",
            name="devices_manufacturer_length",
        ),
        CheckConstraint(
            "char_length(btrim(model)) BETWEEN 1 AND 100", name="devices_model_length"
        ),
        CheckConstraint(
            "serial_number IS NULL OR char_length(btrim(serial_number)) BETWEEN 1 AND 100",
            name="devices_serial_length",
        ),
        Index("devices_owner_idx", "owner_id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    device_type: Mapped[str] = mapped_column(String(16))
    manufacturer: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(100))
    serial_number: Mapped[Optional[str]] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    owner: Mapped[User] = relationship(lazy="raise", back_populates="devices")
    orders: Mapped[List["RepairOrder"]] = relationship(
        lazy="raise", back_populates="device", passive_deletes="all"
    )


class ServiceType(Base):
    __tablename__ = "service_types"
    __table_args__ = (
        CheckConstraint(
            "name = btrim(name) AND char_length(name) BETWEEN 3 AND 120",
            name="services_name_length",
        ),
        CheckConstraint(
            "char_length(btrim(description)) BETWEEN 5 AND 2000",
            name="services_description_length",
        ),
        CheckConstraint("price_kopecks >= 0", name="services_price_nonnegative"),
        CheckConstraint("version > 0", name="services_version_positive"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text)
    price_kopecks: Mapped[int] = mapped_column(BigInteger)
    version: Mapped[int] = mapped_column(BigInteger, server_default=text("1"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class PromoCode(Base):
    __tablename__ = "promo_codes"
    __table_args__ = (
        CheckConstraint("code ~ '^[A-Z0-9_-]+$'", name="promo_codes_code_format"),
        CheckConstraint(
            "discount_percent BETWEEN 1 AND 100", name="promo_codes_percent_range"
        ),
    )

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    discount_percent: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class RepairOrder(Base):
    __tablename__ = "repair_orders"
    __table_args__ = (
        CheckConstraint(
            "char_length(btrim(problem_description)) BETWEEN 10 AND 3000",
            name="repairs_description_length",
        ),
        CheckConstraint(f"status IN ({STATUSES})", name="repairs_status_allowed"),
        CheckConstraint("updated_at >= created_at", name="repairs_timestamp_order"),
        CheckConstraint(
            "discount_kopecks >= 0 AND (promo_code IS NOT NULL OR discount_kopecks = 0)",
            name="repairs_promo_discount_valid",
        ),
        Index(
            "repairs_one_active_per_device",
            "device_id",
            unique=True,
            postgresql_where=text(
                "status IN ('new', 'diagnostics', 'in_progress', 'ready')"
            ),
        ),
        Index("repairs_device_idx", "device_id", text("created_at DESC")),
        Index("repairs_status_idx", "status", "created_at"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    device_id: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="RESTRICT")
    )
    problem_description: Mapped[str] = mapped_column(Text)
    promo_code: Mapped[str | None] = mapped_column(String(32))
    discount_kopecks: Mapped[Decimal] = mapped_column(
        Numeric(21, 0), server_default=text("0")
    )
    status: Mapped[str] = mapped_column(String(16), server_default=text("'new'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    device: Mapped[Device] = relationship(lazy="raise", back_populates="orders")
    services: Mapped[List["OrderService"]] = relationship(
        lazy="raise", back_populates="order", passive_deletes="all"
    )
    history: Mapped[List["OrderStatusHistory"]] = relationship(
        lazy="raise",
        back_populates="order",
        passive_deletes="all",
        order_by="(OrderStatusHistory.changed_at, OrderStatusHistory.id)",
    )

    @property
    def subtotal_kopecks(self) -> int:
        return sum(item.price_kopecks_snapshot for item in self.services)

    @property
    def total_kopecks(self) -> int:
        return self.subtotal_kopecks - int(self.discount_kopecks or 0)


class OrderService(Base):
    __tablename__ = "order_services"
    __table_args__ = (
        CheckConstraint(
            "price_kopecks_snapshot >= 0", name="order_services_price_nonnegative"
        ),
        Index("order_services_service_idx", "service_id", "order_id"),
    )
    order_id: Mapped[int] = mapped_column(
        ForeignKey("repair_orders.id", ondelete="RESTRICT"), primary_key=True
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("service_types.id", ondelete="RESTRICT"), primary_key=True
    )
    price_kopecks_snapshot: Mapped[int] = mapped_column(BigInteger)
    order: Mapped[RepairOrder] = relationship(lazy="raise", back_populates="services")
    service: Mapped[ServiceType] = relationship(
        lazy="raise",
    )


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"
    __table_args__ = (
        CheckConstraint(
            f"from_status IS NULL OR from_status IN ({STATUSES})",
            name="history_from_allowed",
        ),
        CheckConstraint(f"to_status IN ({STATUSES})", name="history_to_allowed"),
        CheckConstraint(
            "(from_status IS NULL AND to_status = 'new') OR (from_status IS NOT NULL AND from_status <> to_status)",
            name="history_initial_state",
        ),
        CheckConstraint(
            "comment IS NULL OR char_length(comment) <= 1000",
            name="history_comment_length",
        ),
        Index(
            "history_one_initial_per_order",
            "order_id",
            unique=True,
            postgresql_where=text("from_status IS NULL"),
        ),
        Index("history_order_idx", "order_id", "changed_at", "id"),
        Index("history_actor_idx", "actor_id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("repair_orders.id", ondelete="RESTRICT")
    )
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    from_status: Mapped[Optional[str]] = mapped_column(String(16))
    to_status: Mapped[str] = mapped_column(String(16))
    comment: Mapped[Optional[str]] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    order: Mapped[RepairOrder] = relationship(lazy="raise", back_populates="history")
    actor: Mapped[User] = relationship(
        lazy="raise",
    )
