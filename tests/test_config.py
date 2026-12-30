import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from finpilot.config import AdminSettings, AppSettings, MigratorSettings, Settings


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


def test_independent_role_files() -> None:
    Path(".env.app").write_text("FINPILOT_APP_DB_PORT=5555\nFINPILOT_APP_DB_PASSWORD=test-app\n")
    Path(".env.migrator").write_text(
        "FINPILOT_MIGRATOR_DB_PORT=5556\nFINPILOT_MIGRATOR_DB_PASSWORD=test-migrator\n"
    )
    app = AppSettings()
    migrator = MigratorSettings()
    assert app.db_port == 5555 and app.db_password.get_secret_value() == "test-app"
    assert migrator.db_port == 5556 and migrator.db_password.get_secret_value() == "test-migrator"
    assert "test-app" not in repr(app)
    assert "test-migrator" not in repr(migrator)
    with pytest.raises(ValidationError):
        AdminSettings()


@pytest.mark.parametrize("settings", [AppSettings, MigratorSettings])
def test_no_admin_fallback(
    settings: type[AppSettings] | type[MigratorSettings], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FINPILOT_DB_PASSWORD", "admin-only")
    Path(".env").write_text("FINPILOT_DB_PASSWORD=admin-file\n")
    with pytest.raises(ValidationError):
        settings()


def test_app_does_not_read_migrator_or_admin_files() -> None:
    Path(".env").write_text("INVALID_KEY=1\n")
    Path(".env.migrator").write_text("INVALID_KEY=1\n")
    Path(".env.app").write_text("FINPILOT_APP_DB_PASSWORD=app-only\n")
    assert AppSettings().db_password.get_secret_value() == "app-only"


def test_distinct_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    for prefix in ("APP", "MIGRATOR"):
        monkeypatch.setenv(f"FINPILOT_{prefix}_DB_PASSWORD", prefix)
    assert AppSettings().db_password.get_secret_value() == "APP"
    assert MigratorSettings().db_password.get_secret_value() == "MIGRATOR"
