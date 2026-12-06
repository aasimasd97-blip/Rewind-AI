"""Pytest configuration and isolated runtime fixtures."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Redirect runtime directory and SQLite database to a fresh temp folder per test."""
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    db_file = runtime_dir / "test_rewind.db"

    monkeypatch.setenv("REWIND_RUNTIME_DIR", str(runtime_dir))
    monkeypatch.setenv("REWIND_DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    from app.config import get_settings

    get_settings.cache_clear()

    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    import app.database.session as db_session

    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragma(conn, _rec):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    db_session.engine = engine
    db_session.SessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, future=True
    )
    db_session.init_db()
    yield tmp_path
    engine.dispose()
    get_settings.cache_clear()
