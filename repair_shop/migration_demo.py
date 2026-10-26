"""Проверка upgrade/downgrade Alembic в отдельной временной схеме."""

from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from .db import ROOT, database_url
from .seed import DEMO_PASSWORD
from .service import Workshop


def run_migration_demo():
    schema = "lab1_migration_demo_" + uuid4().hex
    engine = create_engine(
        database_url(),
        connect_args={
            "options": f"-csearch_path={schema}",
            "connect_timeout": 5,
        },
    )
    sessions = sessionmaker(engine, expire_on_commit=False)

    def migrate(revision, *, downgrade=False):
        with engine.begin() as connection:
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            if downgrade:
                command.downgrade(config, revision)
            else:
                command.upgrade(config, revision)

    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        print("Демонстрация Alembic во временной схеме")
        migrate("0001")
        with sessions.begin() as session:
            client = Workshop(session).register_client(
                "migration@demo.local",
                "Клиент миграции",
                DEMO_PASSWORD,
            )
        print("  0001: созданы таблицы и тестовый клиент")

        migrate("head")
        with sessions.begin() as session:
            admin = Workshop(session).bootstrap_admin(
                "admin@migration.local",
                "Администратор",
                DEMO_PASSWORD,
            )
            assert session.scalar(text("SELECT count(*) FROM users")) == 2
        print("  0002: добавлена роль admin, клиент сохранён")

        try:
            migrate("0001", downgrade=True)
        except IntegrityError:
            print("  OK: откат при наличии администратора запрещён")
        else:
            raise AssertionError("Откат не должен удалять роль администратора")

        with sessions.begin() as session:
            assert session.scalar(text("SELECT version_num FROM alembic_version")) == "0002"
            session.execute(text("DELETE FROM users WHERE id = :id"), {"id": admin.id})
        migrate("0001", downgrade=True)
        with sessions.begin() as session:
            assert session.scalar(text("SELECT version_num FROM alembic_version")) == "0001"
            assert (
                session.scalar(text("SELECT email FROM users WHERE id = :id"), {"id": client.id})
                == "migration@demo.local"
            )
        print("  0001: откат выполнен, клиент сохранён")

        migrate("head")
        with sessions.begin() as session:
            assert session.scalar(text("SELECT version_num FROM alembic_version")) == "0002"
        print("  0002: повторное применение выполнено")
        migrate("base", downgrade=True)
        with sessions.begin() as session:
            assert session.scalar(text("SELECT to_regclass('users')")) is None
        print("  base: все таблицы приложения удалены")
    finally:
        try:
            with engine.begin() as connection:
                connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        finally:
            engine.dispose()
    print("Проверка Alembic пройдена; временная схема удалена.")
