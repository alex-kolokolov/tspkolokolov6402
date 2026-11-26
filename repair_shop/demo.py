"""Консольная демонстрация; каждый запуск сохраняет отдельный набор заявок."""

import asyncio
from uuid import uuid4
from .errors import ConflictError, PermissionDenied, ValidationError
from .seed import DEMO_PASSWORD, seed_demo
from .service import Workshop


async def run_demo(db):

    async def run(action):
        async with db.transaction() as session:
            return await action(Workshop(session))

    async def expect(label, error, action):
        try:
            await run(action)
        except error as exc:
            print(f"  OK: {label}: {exc}")
        else:
            raise AssertionError(f"Не получена ожидаемая ошибка: {label}")

    async with db.transaction() as session:
        data = await seed_demo(session)
    c, t, a = (data.client_id, data.technician_id, data.admin_id)
    suffix = uuid4().hex[:10]
    print("1. Вход и права пользователей")
    logged_in = await run(
        lambda shop: shop.authenticate("client@demo.local", DEMO_PASSWORD)
    )
    assert logged_in.id == c
    candidate = await run(
        lambda shop: shop.register_client(
            f"master-{suffix}@demo.local", "Новый мастер", DEMO_PASSWORD
        )
    )
    await expect(
        "клиент не назначает мастера",
        PermissionDenied,
        lambda shop: shop.appoint_technician(c, candidate.id),
    )
    promoted = await run(lambda shop: shop.appoint_technician(a, candidate.id))
    assert promoted.role == "technician"
    print(f"  Администратор назначил пользователю #{candidate.id} роль {promoted.role}")
    print("2. CRUD профиля и устройства")
    temp = await run(
        lambda shop: shop.register_client(
            f"temp-{suffix}@demo.local", "Временный клиент", DEMO_PASSWORD
        )
    )
    await run(
        lambda shop: shop.update_user(
            temp.id,
            temp.id,
            full_name="Обновлённый клиент",
            password="ChangedPassword123!",
        )
    )
    assert (
        await run(lambda shop: shop.get_user(temp.id, temp.id))
    ).full_name == "Обновлённый клиент"
    assert (
        await run(lambda shop: shop.authenticate(temp.email, "ChangedPassword123!"))
    ).id == temp.id
    await expect(
        "неверный пароль отклонён",
        PermissionDenied,
        lambda shop: shop.authenticate(temp.email, DEMO_PASSWORD),
    )
    disposable = await run(
        lambda shop: shop.add_device(temp.id, "tablet", "Lenovo", "Tab M10", "TEMP-001")
    )
    await run(lambda shop: shop.update_device(temp.id, disposable.id, model="Tab M11"))
    changed_device = await run(lambda shop: shop.get_device(temp.id, disposable.id))
    assert (
        changed_device.model == "Tab M11" and changed_device.serial_number == "TEMP-001"
    )
    cleared = await run(
        lambda shop: shop.update_device(temp.id, disposable.id, serial_number=None)
    )
    assert cleared.serial_number is None
    await run(lambda shop: shop.delete_device(temp.id, disposable.id))
    await run(lambda shop: shop.delete_user(temp.id, temp.id))
    print("  Создание, чтение, изменение и удаление свободных записей выполнены")
    print("3. Каталог, расчёт и создание заявки")
    item = await run(
        lambda shop: shop.add_service(
            t,
            f"Тестовая диагностика {suffix}",
            "Диагностика для консольного сценария",
            50000,
        )
    )
    device = await run(
        lambda shop: shop.add_device(
            c, "computer", "Lenovo", "ThinkPad", f"DEMO-{suffix}"
        )
    )
    estimate = await run(lambda shop: shop.calculate_estimate(c, [item.id]))
    order = await run(
        lambda shop: shop.create_order(
            c, device.id, "Компьютер не включается после зарядки", [item.id],
            expected_total_kopecks=estimate.total_kopecks,
        )
    )
    assert order.total_kopecks == 50000 and len(order.history) == 1
    print(
        f"  Заявка #{order.id}, статус {order.status}, стоимость {order.total_kopecks / 100:.2f} руб."
    )
    await run(
        lambda shop: shop.update_order(
            c, order.id, "Компьютер не включается, индикатор питания мигает"
        )
    )
    await expect(
        "чужая заявка недоступна",
        PermissionDenied,
        lambda shop: shop.get_order(data.other_client_id, order.id),
    )
    await expect(
        "вторая активная заявка запрещена",
        ConflictError,
        lambda shop: shop.create_order(
            c, device.id, "Ещё одна неисправность компьютера", [item.id],
            expected_total_kopecks=estimate.total_kopecks,
        ),
    )
    await expect(
        "пустой расчёт запрещён",
        ValidationError,
        lambda shop: shop.calculate_estimate(c, []),
    )
    print("4. Изменение цены и защита от устаревшего расчёта")
    await run(lambda shop: shop.update_service(t, item.id, price_kopecks=70000))
    assert (await run(lambda shop: shop.get_order(c, order.id))).total_kopecks == 50000
    stale_device = await run(
        lambda shop: shop.add_device(c, "phone", "Apple", "iPhone 13")
    )
    await expect(
        "устаревший расчёт отклонён",
        ConflictError,
        lambda shop: shop.create_order(
            c, stale_device.id, "Не работает сенсорный экран телефона", [item.id],
            expected_total_kopecks=estimate.total_kopecks,
        ),
    )
    print("  Снимок цены старой заявки сохранился: 500.00 руб.")
    print("5. Диагностика, уточнение услуг и полный цикл ремонта")
    await expect(
        "недопустимый переход",
        ConflictError,
        lambda shop: shop.change_status(t, order.id, "ready"),
    )
    await run(
        lambda shop: shop.change_status(
            t, order.id, "diagnostics", "Начата диагностика"
        )
    )
    replacement_ids = [item.id, data.service_ids[2]]
    fresh = await run(lambda shop: shop.calculate_estimate(t, replacement_ids))
    updated = await run(
        lambda shop: shop.replace_order_services(
            t, order.id, replacement_ids, expected_total_kopecks=fresh.total_kopecks
        )
    )
    assert updated.total_kopecks == fresh.total_kopecks
    await expect(
        "клиент не редактирует заявку на диагностике",
        ConflictError,
        lambda shop: shop.update_order(
            c, order.id, "Новое описание неисправности компьютера"
        ),
    )
    for status in ("in_progress", "ready", "completed"):
        await run(lambda shop: shop.change_status(t, order.id, status))
    history = await run(lambda shop: shop.get_history(c, order.id))
    assert [h.to_status for h in history] == [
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
    await expect(
        "завершённая заявка не возвращается в работу",
        ConflictError,
        lambda shop: shop.change_status(t, order.id, "diagnostics"),
    )
    await expect(
        "устройство с историей не удаляется",
        ConflictError,
        lambda shop: shop.delete_device(c, device.id),
    )
    print("6. Отмена заявок и логическое удаление услуги")
    repeat_estimate = await run(lambda shop: shop.calculate_estimate(c, [item.id]))
    new_order = await run(
        lambda shop: shop.create_order(
            c, device.id, "Повторная неисправность после ремонта", [item.id],
            expected_total_kopecks=repeat_estimate.total_kopecks,
        )
    )
    cancelled = await run(
        lambda shop: shop.delete_order(c, new_order.id, "Клиент передумал")
    )
    assert cancelled.status == "cancelled"
    master_order = await run(
        lambda shop: shop.create_order(
            c, stale_device.id, "Повреждён разъём зарядки телефона", [item.id],
            expected_total_kopecks=repeat_estimate.total_kopecks,
        )
    )
    await run(lambda shop: shop.change_status(t, master_order.id, "diagnostics"))
    await run(
        lambda shop: shop.delete_order(t, master_order.id, "Ремонт нецелесообразен")
    )
    await run(lambda shop: shop.delete_service(t, item.id))
    await expect(
        "неактивная услуга исключена из расчёта",
        ConflictError,
        lambda shop: shop.calculate_estimate(c, [item.id]),
    )
    assert (
        await run(lambda shop: shop.get_order(c, order.id))
    ).total_kopecks == fresh.total_kopecks
    print("  Отмена клиентом и мастером сохранена в истории; старые цены сохранены")
    print("7. Списки и фильтры")
    own = await run(lambda shop: shop.list_orders(c, status="completed"))
    all_orders = await run(lambda shop: shop.list_orders(t))
    catalog = await run(lambda shop: shop.list_services(c))
    print(
        f"  Завершённых заявок клиента: {len(own)}, заявок мастерской (страница): {len(all_orders)}, активных услуг: {len(catalog)}"
    )

    print("8. Повторное заполнение и параллельное создание заявки")
    async with db.transaction() as session:
        assert await seed_demo(session) == data
    parallel_device = await run(
        lambda shop: shop.add_device(c, "computer", "Asus", "Zenbook")
    )
    parallel_estimate = await run(
        lambda shop: shop.calculate_estimate(c, [data.service_ids[0]])
    )

    async def create_parallel():
        try:
            return await run(
                lambda shop: shop.create_order(
                    c,
                    parallel_device.id,
                    "Компьютер не включается после обновления",
                    [data.service_ids[0]],
                    expected_total_kopecks=parallel_estimate.total_kopecks,
                )
            )
        except ConflictError:
            return None

    # Каждый вызов run получает собственную AsyncSession и транзакцию.
    created = await asyncio.gather(create_parallel(), create_parallel())
    successful = [value for value in created if value is not None]
    assert len(successful) == 1
    concurrent_order = successful[0]
    print("  Две одновременные операции создали ровно одну активную заявку")

    print("9. Откат транзакции и параллельная смена статуса")
    try:
        async with db.transaction() as session:
            await Workshop(session).change_status(t, concurrent_order.id, "diagnostics")
            raise RuntimeError("Демонстрационный сбой перед commit")
    except RuntimeError:
        pass
    unchanged = await run(lambda shop: shop.get_order(c, concurrent_order.id))
    assert unchanged.status == "new" and len(unchanged.history) == 1
    print("  После сбоя одновременно восстановлены статус и история")

    async def transition_parallel():
        try:
            await run(
                lambda shop: shop.change_status(t, concurrent_order.id, "diagnostics")
            )
            return True
        except ConflictError:
            return False

    transitioned = await asyncio.gather(transition_parallel(), transition_parallel())
    assert sum(transitioned) == 1
    changed = await run(lambda shop: shop.get_order(c, concurrent_order.id))
    assert changed.status == "diagnostics" and len(changed.history) == 2
    print("  Две одновременные смены статуса добавили одну запись истории")
    print("Демонстрация завершена: все проверки пройдены.")
