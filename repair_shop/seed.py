"""Повторяемое заполнение учебной БД; существующие записи не перезаписываются."""

from dataclasses import dataclass

from sqlalchemy import select

from .errors import ConflictError
from .models import Device, RepairOrder, ServiceType, User
from .service import Workshop

DEMO_PASSWORD = "DemoPassword123!"


@dataclass(frozen=True)
class DemoData:
    admin_id: int
    technician_id: int
    client_id: int
    other_client_id: int
    device_id: int
    service_ids: tuple
    order_id: int


def seed_demo(session):
    shop = Workshop(session)

    def user(email, name, role):
        existing = session.scalar(select(User).where(User.email == email))
        if existing is not None:
            if existing.role != role:
                raise ConflictError(f"Учётная запись {email} уже существует с другой ролью.")
            return existing
        if role == "admin":
            return shop.bootstrap_admin(email, name, DEMO_PASSWORD)
        if role == "technician":
            return shop.create_user(admin.id, email, name, DEMO_PASSWORD)
        return shop.register_client(email, name, DEMO_PASSWORD)

    admin = user("admin@demo.local", "Администратор мастерской", "admin")
    technician = user("master@demo.local", "Сергей Мастер", "technician")
    client = user("client@demo.local", "Александр Клиент", "client")
    other = user("other@demo.local", "Мария Клиент", "client")
    services = []
    for name, description, price in (
        ("Диагностика", "Проверка устройства и поиск неисправности", 50_000),
        ("Замена экрана", "Замена повреждённого дисплейного модуля", 350_000),
        ("Чистка компьютера", "Удаление пыли и замена термопасты", 150_000),
    ):
        item = session.scalar(select(ServiceType).where(ServiceType.name == name))
        if item is None:
            item = shop.add_service(technician.id, name, description, price)
        services.append(item)
    device = session.scalar(
        select(Device).where(Device.owner_id == client.id, Device.serial_number == "DEMO-PHONE-001")
    )
    if device is None:
        device = shop.add_device(client.id, "phone", "Samsung", "Galaxy A54", "DEMO-PHONE-001")
    order = session.scalar(
        select(RepairOrder)
        .where(RepairOrder.device_id == device.id)
        .order_by(RepairOrder.id)
        .limit(1)
    )
    if order is None:
        estimate = shop.calculate_estimate(client.id, [item.id for item in services[:2]])
        order = shop.create_order(
            client.id, device.id, "После падения не работает экран телефона", estimate
        )
    return DemoData(
        admin.id,
        technician.id,
        client.id,
        other.id,
        device.id,
        tuple(item.id for item in services),
        order.id,
    )
