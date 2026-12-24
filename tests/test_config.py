import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from finpilot.config import Settings


@pytest.fixture(autouse=True)
def isolate_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if name.upper().startswith("FINPILOT_"):
            monkeypatch.delenv(name)


def test_dotenv_and_override(monkeypatch: pytest.MonkeyPatch) -> None:
    Path(".env").write_text(
        "FINPILOT_DB_PORT=5433\nFINPILOT_DB_PASSWORD=test-only\n", encoding="utf-8"
    )
    settings = Settings()
    assert settings.db_port == 5433
    assert settings.db_password.get_secret_value() == "test-only"
    assert "test-only" not in repr(settings)
    monkeypatch.setenv("FINPILOT_DB_PORT", "5434")
    assert Settings().db_port == 5434


def test_empty_password(monkeypatch: pytest.MonkeyPatch) -> None:
    Path(".env").write_text("FINPILOT_DB_PASSWORD=fallback\n", encoding="utf-8")
    monkeypatch.setenv("FINPILOT_DB_PASSWORD", "")
    with pytest.raises(ValidationError, match="db_password"):
        Settings()


def test_missing_password() -> None:
    with pytest.raises(ValidationError, match="db_password"):
        Settings()


@pytest.mark.parametrize("port", ["0", "65536", "abc"])
def test_invalid_port(port: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FINPILOT_DB_PASSWORD", "test-only")
    monkeypatch.setenv("FINPILOT_DB_PORT", port)
    with pytest.raises(ValidationError, match="db_port"):
        Settings()


def test_default_port(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FINPILOT_DB_PASSWORD", "test-only")
    assert Settings().db_port == 5432


@pytest.mark.parametrize("port", [1, 65535])
def test_port_boundaries(port: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FINPILOT_DB_PASSWORD", "test-only")
    monkeypatch.setenv("FINPILOT_DB_PORT", str(port))
    assert Settings().db_port == port


def test_error_text_hides_input(monkeypatch: pytest.MonkeyPatch) -> None:
    marker = "synthetic-invalid-port"
    monkeypatch.setenv("FINPILOT_DB_PASSWORD", "test-only")
    monkeypatch.setenv("FINPILOT_DB_PORT", marker)
    with pytest.raises(ValidationError, match="db_port") as exc:
        Settings()
    assert marker not in str(exc.value)


def test_unknown_dotenv_key() -> None:
    Path(".env").write_text(
        "FINPILOT_DB_PASSWORD=test-only\nFINPILOT_DB_PROT=5433\n", encoding="utf-8"
    )
    with pytest.raises(ValidationError, match="extra_forbidden"):
        Settings()
