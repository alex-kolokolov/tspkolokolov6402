"""Upgrade/downgrade Alembic в собственной временной схеме PostgreSQL."""

from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from repair_shop.data.db import ROOT, Database, database_url
from repair_shop.services.users import UserService

from .seed import DEMO_PASSWORD


async def run_migration_demo():
    url = database_url()
    schema = "lab1_migration_demo_" + uuid4().hex
    control = Database(url)
    db = Database(url, schema=schema)
    created = False

    async def migrate(revision, *, downgrade=False):
        def apply(connection):
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            operation = command.downgrade if downgrade else command.upgrade
            operation(config, revision)

        async with db.engine.begin() as connection:
            # Alembic остаётся sync; run_sync адаптирует операции к AsyncConnection.
            await connection.run_sync(apply)

    try:
        async with control.transaction() as session:
            await session.execute(text(f'CREATE SCHEMA "{schema}"'))
        created = True
        print("Демонстрация Alembic в отдельной временной схеме")
        await migrate("0001")
        async with db.transaction() as session:
            client = await UserService(session).register_client(
                "migration@demo.local",
                "Клиент миграции",
                DEMO_PASSWORD,
            )
        print(f"  0001: создана исходная схема и клиент #{client.id}")

        await migrate("head")
        async with db.transaction() as session:
            admin = await UserService(session).bootstrap_admin(
                "admin@migration.local",
                "Администратор",
                DEMO_PASSWORD,
            )
            assert await session.scalar(text("SELECT count(*) FROM users")) == 2
        print(
            "  0005: каталог промокодов создан, таблица отправки удалена, прежний клиент сохранён"
        )
        try:
            await migrate("0001", downgrade=True)
        except IntegrityError:
            print("  OK: откат с существующим admin запрещён; данные и ревизия сохранены")
        else:
            raise AssertionError("Откат не должен молча изменять администратора")

        async with db.transaction() as session:
            assert await session.scalar(text("SELECT version_num FROM alembic_version")) == "0005"
            await session.execute(text("DELETE FROM users WHERE id = :id"), {"id": admin.id})
        await migrate("0001", downgrade=True)
        async with db.transaction() as session:
            email = await session.scalar(
                text("SELECT email FROM users WHERE id = :id"),
                {"id": client.id},
            )
            assert email == "migration@demo.local"
        print("  0001: откат выполнен, данные клиента сохранены")
        await migrate("head")
        async with db.transaction() as session:
            assert await session.scalar(text("SELECT version_num FROM alembic_version")) == "0005"
        print("  0005: повторное применение выполнено")
    finally:
        await db.close()
        try:
            if created:
                async with control.transaction() as session:
                    await session.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await control.close()
    print("Демонстрация Alembic завершена; временная схема удалена.")
