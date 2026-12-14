import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "database" / "agentconnect.db"
DEFAULT_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.getenv(
	"DATABASE_URL", f"sqlite:///{DEFAULT_DATABASE_PATH.as_posix()}"
)

engine_options = {"connect_args": {"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
	"""Base class for all SQLAlchemy models."""


def get_db() -> Generator[Session, None, None]:
	"""Yield one database session per request and always close it."""
	with SessionLocal() as session:
		yield session


def init_db() -> None:
	"""Create missing tables in the configured SQLite database."""
	from . import models  # noqa: F401
	from .migrations import apply_additive_migrations

	Base.metadata.create_all(bind=engine)
	apply_additive_migrations(engine)
