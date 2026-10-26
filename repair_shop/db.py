import os
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from .errors import ConflictError, ValidationError

ROOT = Path(__file__).resolve().parent.parent


def database_url():
    load_dotenv(ROOT / ".env")
    return os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://repair_app:repair_lab_password@localhost:5432/repair_shop",
    )


class Database:
    def __init__(self, url=None):
        url = url or database_url()
        if not url.startswith("postgresql+psycopg://"):
            raise ValueError("Требуется PostgreSQL с драйвером psycopg.")
        self.engine = create_engine(
            url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 5},
            echo=os.getenv("SQL_ECHO", "false").lower() == "true",
        )
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def transaction(self):
        try:
            with self.sessions.begin() as session:
                yield session
        except IntegrityError as exc:
            code = getattr(exc.orig, "sqlstate", None)
            if code in {"23505", "23503"}:
                raise ConflictError(
                    "Нарушена уникальность или запись используется другими данными."
                ) from exc
            if code in {"23514", "23502", "22001"}:
                raise ValidationError("Данные нарушают ограничения схемы БД.") from exc
            raise

    def close(self):
        self.engine.dispose()
