"""Асинхронные сессии приложения и отдельный sync engine для Alembic."""

from contextlib import asynccontextmanager
from pathlib import Path
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ..errors import ConflictError, ValidationError

ROOT = Path(__file__).resolve().parents[2]


def database_url():
    load_dotenv(ROOT / ".env")
    return os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://repair_app:repair_lab_password@localhost:5432/repair_shop",
    )


def _engine_options(url=None):
    url = url or database_url()
    if not url.startswith("postgresql+psycopg://"):
        raise ValueError("Требуется PostgreSQL с драйвером psycopg.")
    return url, {
        "pool_pre_ping": True,
        "connect_args": {"connect_timeout": 5},
        "echo": os.getenv("SQL_ECHO", "false").lower() == "true",
    }


def make_engine(url=None, *, schema=None):
    url, options = _engine_options(url)
    if schema is not None:
        # Используется изолированной демонстрацией миграций.
        if not schema.isascii() or not schema.replace("_", "").isalnum():
            raise ValueError("Недопустимое имя схемы.")
        options["connect_args"]["options"] = f"-csearch_path={schema}"
    return create_async_engine(url, **options)


def make_sync_engine(url=None, **overrides):
    """Миграции запускаются отдельно; прикладной код использует AsyncEngine."""
    url, options = _engine_options(url)
    options.update(overrides)
    return create_engine(url, **options)


class Database:
    def __init__(self, url=None, *, schema=None):
        self.engine = make_engine(url, schema=schema)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    @asynccontextmanager
    async def transaction(self):
        """Одна транзакция для операции или нескольких связанных операций.

        Исключение из блока отменяет ВСЕ изменения. После ошибки нужно открыть
        новую транзакцию; методы Workshop не делают скрытых commit.
        """
        try:
            async with self.sessions.begin() as session:
                yield session
        except (IntegrityError, DataError) as exc:
            code = getattr(exc.orig, "sqlstate", None)
            if code in {"23505", "23503"}:
                raise ConflictError(
                    "Нарушена уникальность или запись используется другими данными."
                ) from exc
            if code in {"23514", "23502", "22001"}:
                raise ValidationError("Данные нарушают ограничения схемы БД.") from exc
            raise

    async def close(self):
        await self.engine.dispose()
