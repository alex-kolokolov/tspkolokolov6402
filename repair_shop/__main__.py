"""Консольные команды ЛР №1 поверх асинхронного слоя данных."""

import argparse
import sys
from getpass import getpass

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from .data.db import Database
from .demo.database import run_demo
from .demo.migrations import run_migration_demo
from .demo.seed import seed_demo
from .errors import WorkshopError
from .runtime import run
from .services.users import UserService


async def execute(command):
    if command == "migration-demo":
        await run_migration_demo()
        return 0

    db = Database()
    try:
        if command == "check":
            async with db.transaction() as session:
                print(await session.scalar(text("SELECT version()")))
                revision = await session.scalar(text("SELECT version_num FROM alembic_version"))
                print("Ревизия Alembic:", revision)
        elif command == "seed":
            async with db.transaction() as session:
                data = await seed_demo(session)
            print("Тестовые данные готовы:", data)
        elif command == "demo":
            await run_demo(db)
        elif command == "bootstrap-admin":
            email = input("Email первого администратора: ")
            name = input("Полное имя: ")
            password = getpass("Пароль: ")
            async with db.transaction() as session:
                admin = await UserService(session).bootstrap_admin(email, name, password)
            print(f"Создан администратор #{admin.id}")
        elif command == "appoint-technician":
            email = input("Email администратора: ")
            password = getpass("Пароль администратора: ")
            user_id = int(input("ID пользователя для назначения мастером: "))
            async with db.transaction() as session:
                users = UserService(session)
                admin = await users.authenticate(email, password)
                user = await users.appoint_technician(admin.id, user_id)
            print(f"Пользователь #{user.id}: {user.role}")
    finally:
        await db.close()
    return 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Ремонтная мастерская — async DB Service")
    parser.add_argument(
        "command",
        choices=[
            "check",
            "seed",
            "demo",
            "migration-demo",
            "bootstrap-admin",
            "appoint-technician",
        ],
    )
    args = parser.parse_args()
    try:
        return run(execute(args.command))
    except (WorkshopError, ValueError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    except OperationalError:
        print(
            "Нет подключения к PostgreSQL. Проверьте DATABASE_URL и запуск БД.",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
