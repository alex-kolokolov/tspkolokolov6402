"""Сценарии ЛР №0 с проверками результата на настоящей БД."""

from contextlib import contextmanager
from uuid import uuid4

from sqlalchemy import select

from .errors import ConflictError, NotFoundError, PermissionDenied, ValidationError
from .models import User
from .seed import DEMO_PASSWORD, seed_demo
from .service import Estimate, EstimateLine, Workshop


@contextmanager
def expect_error(db, label, error):
    """Ошибка выходит из транзакции, поэтому изменения откатываются."""
    try:
        with db.transaction() as session:
            yield Workshop(session)
    except error as exc:
        print(f"  OK: {label}: {exc}")
    else:
        raise AssertionError(f"Не получена ожидаемая ошибка: {label}")


def run_demo(db):
    with db.transaction() as session:
        data = seed_demo(session)
    client = data.client_id
    master = data.technician_id
    admin = data.admin_id
    suffix = uuid4().hex[:10]

    print("1. Вход, создание мастера и управление ролями")
    with db.transaction() as session:
        shop = Workshop(session)
        assert shop.authenticate("client@demo.local", DEMO_PASSWORD).id == client
        candidate = shop.create_user(
            admin, f"master-{suffix}@demo.local", "Новый мастер", DEMO_PASSWORD
        )
        assert candidate.role == "technician"
        shop.set_user_role(admin, candidate.id, "admin")
        assert candidate.role == "admin"
        shop.set_user_role(admin, candidate.id, "technician")
        assert shop.list_users(admin)
        assert shop.get_user(admin, candidate.id).role == "technician"
        shop.delete_user(admin, candidate.id)
    with expect_error(db, "неверный пароль", PermissionDenied) as shop:
        shop.authenticate("client@demo.local", "wrong-password")
    with expect_error(db, "клиент не назначает роли", PermissionDenied) as shop:
        shop.set_user_role(client, client, "admin")
    with expect_error(db, "мастер не создаёт пользователей", PermissionDenied) as shop:
        shop.create_user(master, f"forbidden-{suffix}@demo.local", "Мастер", DEMO_PASSWORD)

    print("2. CRUD профиля и устройства")
    with db.transaction() as session:
        shop = Workshop(session)
        temp = shop.register_client(f"temp-{suffix}@demo.local", "Временный клиент", DEMO_PASSWORD)
        assert temp.role == "client" and temp.password_hash != DEMO_PASSWORD
        shop.update_user(temp.id, temp.id, full_name="Обновлённый клиент")
        assert shop.get_user(temp.id, temp.id).full_name == "Обновлённый клиент"
        device = shop.add_device(temp.id, "tablet", "Lenovo", "Tab M10")
        shop.update_device(temp.id, device.id, model="Tab M11")
        assert shop.get_device(temp.id, device.id).model == "Tab M11"
        assert [item.id for item in shop.list_devices(temp.id)] == [device.id]
        shop.delete_device(temp.id, device.id)
        shop.delete_user(temp.id, temp.id)
    with expect_error(db, "удалённое устройство отсутствует", NotFoundError) as shop:
        shop.get_device(client, device.id)
    print("  Создание, чтение, изменение и удаление выполнены")

    print("3. Каталог, расчёт и создание заявки")
    with db.transaction() as session:
        shop = Workshop(session)
        item = shop.add_service(
            admin,
            f"Тестовая диагностика {suffix}",
            "Диагностика для консольного сценария",
            50_000,
        )
        assert shop.get_service(client, item.id).price_kopecks == 50_000
        device = shop.add_device(client, "computer", "Lenovo", "ThinkPad", f"DEMO-{suffix}")
        estimate = shop.calculate_estimate(client, [item.id])
        order = shop.create_order(
            client, device.id, "Компьютер не включается после зарядки", estimate
        )
        assert order.total_kopecks == 50_000 and len(order.history) == 1
        shop.update_order(client, order.id, "Компьютер не включается, индикатор питания мигает")
        order_id = order.id
        device_id = device.id
    print(f"  Заявка #{order_id}, статус new, стоимость 500.00 руб.")
    with expect_error(db, "чужая заявка недоступна", PermissionDenied) as shop:
        shop.get_order(data.other_client_id, order_id)
    with expect_error(db, "вторая активная заявка запрещена", ConflictError) as shop:
        shop.create_order(client, device_id, "Ещё одна неисправность компьютера", estimate)
    with expect_error(db, "пустой расчёт запрещён", ValidationError) as shop:
        shop.calculate_estimate(client, [])
    with expect_error(db, "клиент не меняет каталог", PermissionDenied) as shop:
        shop.update_service(client, item.id, price_kopecks=1)

    print("4. Изменение цены и проверка актуальности расчёта")
    with db.transaction() as session:
        shop = Workshop(session)
        previous_version = shop.get_service(master, item.id).version
        shop.update_service(admin, item.id, price_kopecks=70_000)
        assert shop.get_service(client, item.id).version == previous_version + 1
        assert shop.get_order(client, order_id).total_kopecks == 50_000
        spare = shop.add_device(client, "phone", "Apple", "iPhone 13")
        spare_id = spare.id
    with expect_error(db, "устаревший расчёт отклонён", ConflictError) as shop:
        shop.create_order(client, spare_id, "Не работает сенсорный экран телефона", estimate)
    with expect_error(db, "подмена цены отклонена", ConflictError) as shop:
        fresh = shop.calculate_estimate(client, [item.id])
        forged = Estimate((EstimateLine(item.id, 1, fresh.lines[0].version),))
        shop.create_order(client, spare_id, "Не работает сенсорный экран телефона", forged)
    print("  Цена в каталоге: 700.00 руб.; в сохранённой заявке: 500.00 руб.")

    print("5. Диагностика, уточнение услуг и полный цикл ремонта")
    with expect_error(db, "недопустимый переход", ConflictError) as shop:
        shop.change_status(master, order_id, "ready")
    with expect_error(db, "администратор не меняет статус ремонта", PermissionDenied) as shop:
        shop.change_status(admin, order_id, "diagnostics")
    with expect_error(db, "услуги уточняются только на диагностике", ConflictError) as shop:
        fresh = shop.calculate_estimate(master, [item.id])
        shop.replace_order_services(master, order_id, fresh)
    with expect_error(
        db, "ошибка после смены статуса откатывает всю операцию", RuntimeError
    ) as shop:
        shop.change_status(master, order_id, "diagnostics")
        raise RuntimeError("Тестовый сбой до commit")
    with db.transaction() as session:
        shop = Workshop(session)
        unchanged = shop.get_order(client, order_id)
        assert unchanged.status == "new" and len(unchanged.history) == 1
        shop.change_status(master, order_id, "diagnostics", "Начата диагностика")
        fresh = shop.calculate_estimate(master, [item.id, data.service_ids[2]])
        updated = shop.replace_order_services(master, order_id, fresh)
        assert updated.total_kopecks == fresh.total_kopecks
    with expect_error(db, "описание после начала диагностики не меняется", ConflictError) as shop:
        shop.update_order(client, order_id, "Новое описание неисправности компьютера")
    with db.transaction() as session:
        shop = Workshop(session)
        for status in ("in_progress", "ready", "completed"):
            shop.change_status(master, order_id, status)
        history = shop.get_history(client, order_id)
        assert [entry.to_status for entry in history] == [
            "new",
            "diagnostics",
            "in_progress",
            "ready",
            "completed",
        ]
        for entry in history:
            print(
                f"  {entry.from_status or 'создание'} → {entry.to_status}, пользователь #{entry.actor_id}"
            )
    with expect_error(db, "завершённая заявка не возвращается в работу", ConflictError) as shop:
        shop.change_status(master, order_id, "diagnostics")
    with expect_error(db, "устройство с историей не удаляется", ConflictError) as shop:
        shop.delete_device(client, device_id)

    print("6. Отмена заявок и деактивация услуги")
    with db.transaction() as session:
        shop = Workshop(session)
        estimate = shop.calculate_estimate(client, [item.id])
        repeated = shop.create_order(
            client, device_id, "Повторная неисправность после ремонта", estimate
        )
        assert shop.delete_order(client, repeated.id, "Клиент передумал").status == "cancelled"
        rejected = shop.create_order(
            client, spare_id, "Повреждён разъём зарядки телефона", estimate
        )
        shop.change_status(master, rejected.id, "diagnostics")
        assert (
            shop.delete_order(master, rejected.id, "Ремонт нецелесообразен").status == "cancelled"
        )
        shop.delete_service(master, item.id)
        assert not shop.get_service(admin, item.id).is_active
        assert shop.get_order(client, order_id).total_kopecks == fresh.total_kopecks
        assert all(service.id != item.id for service in shop.list_services(client))
    with expect_error(db, "неактивная услуга исключена из расчёта", ConflictError) as shop:
        shop.calculate_estimate(client, [item.id])
    print("  Отмены записаны в историю; деактивация услуги сохранила стоимость ремонта")

    print("7. Списки и фильтры")
    with db.transaction() as session:
        shop = Workshop(session)
        completed = shop.list_orders(client, status="completed")
        assert any(order.id == order_id for order in completed)
        assert all(
            order.device.owner_id == client and order.status == "completed" for order in completed
        )
        assert any(order.id == order_id for order in shop.list_orders(admin))
        assert any(order.id == order_id for order in shop.list_orders(master))
        print(f"  Завершённых заявок клиента на странице: {len(completed)}")

    print("8. Откат всей транзакции при нарушении уникальности email")
    rollback_email = f"rollback-{suffix}@demo.local"
    with expect_error(
        db, "повторный email запрещён ограничением PostgreSQL", ConflictError
    ) as shop:
        shop.register_client(rollback_email, "Клиент для отката", DEMO_PASSWORD)
        shop.register_client("client@demo.local", "Дубликат клиента", DEMO_PASSWORD)
    with db.transaction() as session:
        assert session.scalar(select(User).where(User.email == rollback_email)) is None
    print("  Первая запись тоже отменилась; подключение работает после ошибки")
    print("Демонстрация завершена: все проверки пройдены.")
