import argparse
import sys
from getpass import getpass

from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError

from .db import Database
from .demo import run_demo
from .errors import WorkshopError
from .migration_demo import run_migration_demo
from .seed import seed_demo
from .service import Workshop


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Ремонтная мастерская")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "seed", "demo", "migration-demo", "bootstrap-admin"):
        commands.add_parser(name)
    create_user = commands.add_parser(
        "create-user", help="Создать пользователя от имени администратора"
    )
    create_user.add_argument(
        "--role", choices=["client", "technician", "admin"], default="technician"
    )
    set_role = commands.add_parser("set-role", help="Изменить роль от имени администратора")
    set_role.add_argument("user_id", type=int)
    set_role.add_argument("role", choices=["client", "technician", "admin"])
    args = parser.parse_args()
    db = Database()
    try:
        if args.command == "check":
            with db.transaction() as session:
                print(session.scalar(text("SELECT version()")))
                print(
                    "Ревизия Alembic:",
                    session.scalar(text("SELECT version_num FROM alembic_version")),
                )
        elif args.command == "seed":
            with db.transaction() as session:
                data = seed_demo(session)
            print("Тестовые данные готовы:", data)
        elif args.command == "demo":
            run_demo(db)
        elif args.command == "migration-demo":
            run_migration_demo()
        elif args.command == "bootstrap-admin":
            email = input("Email первого администратора: ")
            name = input("Полное имя: ")
            password = getpass("Пароль: ")
            with db.transaction() as session:
                admin = Workshop(session).bootstrap_admin(email, name, password)
            print(f"Создан администратор #{admin.id}")
        elif args.command in {"create-user", "set-role"}:
            admin_email = input("Email администратора: ")
            admin_password = getpass("Пароль администратора: ")
            if args.command == "create-user":
                email = input("Email нового пользователя: ")
                name = input("Полное имя: ")
                password = getpass("Пароль нового пользователя: ")
            with db.transaction() as session:
                shop = Workshop(session)
                admin = shop.authenticate(admin_email, admin_password)
                if args.command == "create-user":
                    user = shop.create_user(admin.id, email, name, password, args.role)
                else:
                    user = shop.set_user_role(admin.id, args.user_id, args.role)
            print(f"Пользователь #{user.id}: {user.role}")
    except (WorkshopError, ValueError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    except OperationalError:
        print(
            "Нет подключения к PostgreSQL. Проверьте DATABASE_URL и запуск БД.",
            file=sys.stderr,
        )
        return 1
    except ProgrammingError as exc:
        if getattr(exc.orig, "sqlstate", None) != "42P01":
            raise
        print(
            "В БД нет нужных таблиц. Выполните: python -m alembic upgrade head",
            file=sys.stderr,
        )
        return 1
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
