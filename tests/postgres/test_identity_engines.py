import os
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine

from finpilot.adapters.postgres.engine import (
    create_admin_engine,
    create_app_engine,
    create_migrator_engine,
)


@pytest.fixture(autouse=True)
def isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if name.upper().startswith("FINPILOT_"):
            monkeypatch.delenv(name)


@pytest.mark.parametrize(
    ("factory", "filename", "prefix", "username"),
    [
        (create_admin_engine, ".env", "FINPILOT_", "finpilot"),
        (create_app_engine, ".env.app", "FINPILOT_APP_", "finpilot_app"),
        (create_migrator_engine, ".env.migrator", "FINPILOT_MIGRATOR_", "finpilot_migrator"),
    ],
)
def test_identity_uses_only_own_file(
    factory: Callable[[], Engine], filename: str, prefix: str, username: str
) -> None:
    Path(filename).write_text(
        f"{prefix}DB_PORT=5533\n{prefix}DB_PASSWORD=test-only\n", encoding="utf-8"
    )
    engine = factory()
    try:
        assert engine.url.username == username
        assert engine.url.password == "test-only"
        assert engine.url.port == 5533
        assert "test-only" not in repr(engine)
    finally:
        engine.dispose()


@pytest.mark.parametrize("factory", [create_app_engine, create_migrator_engine])
def test_no_admin_fallback(factory: Callable[[], Engine], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FINPILOT_DB_PASSWORD", "admin-only")
    Path(".env").write_text("FINPILOT_DB_PASSWORD=admin-file\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        factory()
