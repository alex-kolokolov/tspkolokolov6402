"""Повторяемое заполнение учебной БД; существующие записи не перезаписываются."""

from dataclasses import dataclass

from sqlalchemy import select

from repair_shop.data.models import Device, RepairOrder, ServiceType, User
from repair_shop.errors import ConflictError

from . import DemoServices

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


async def seed_demo(session):
    shop = DemoServices(session)

    async def user(email, name, role):
        existing = await session.scalar(select(User).where(User.email == email))
        if existing is not None:
            if existing.role != role:
                raise ConflictError(f"Учётная запись {email} уже существует с другой ролью.")
            return existing
        if role == "admin":
            return await shop.users.bootstrap_admin(email, name, DEMO_PASSWORD)
        new = await shop.users.register_client(email, name, DEMO_PASSWORD)
        if role == "technician":
            await shop.users.appoint_technician(admin.id, new.id)
        return new

    admin = await user("admin@demo.local", "Администратор мастерской", "admin")
    technician = await user("master@demo.local", "Сергей Мастер", "technician")
    client = await user("client@demo.local", "Александр Клиент", "client")
    other = await user("other@demo.local", "Мария Клиент", "client")
    services = []
    for name, description, price in (
        ("Диагностика", "Проверка устройства и поиск неисправности", 50000),
        ("Замена экрана", "Замена повреждённого дисплейного модуля", 350000),
        ("Чистка компьютера", "Удаление пыли и замена термопасты", 150000),
    ):
        item = await session.scalar(select(ServiceType).where(ServiceType.name == name))
        if item is None:
            item = await shop.catalog.add_service(technician.id, name, description, price)
        services.append(item)
    device = await session.scalar(
        select(Device).where(Device.owner_id == client.id, Device.serial_number == "DEMO-PHONE-001")
    )
    if device is None:
        device = await shop.devices.add_device(
            client.id, "phone", "Samsung", "Galaxy A54", "DEMO-PHONE-001"
        )
    order = await session.scalar(
        select(RepairOrder)
        .where(RepairOrder.device_id == device.id)
        .order_by(RepairOrder.id)
        .limit(1)
    )
    if order is None:
        service_ids = [item.id for item in services[:2]]
        estimate = await shop.estimates.calculate_estimate(client.id, service_ids)
        order = await shop.orders.create_order(
            client.id,
            device.id,
            "После падения не работает экран телефона",
            service_ids,
            expected_total_kopecks=estimate.total_kopecks,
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
