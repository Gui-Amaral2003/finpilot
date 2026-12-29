import psycopg
import pytest
from pydantic import SecretStr
from sqlalchemy.pool import NullPool

from finpilot.adapters.postgres.engine import create_local_engine


def test_local_engine_is_lazy_and_uses_explicit_role(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Creating the engine should not connect")

    monkeypatch.setattr(psycopg, "connect", forbidden)
    engine = create_local_engine(username="finpilot_app", password=SecretStr("fake"), port=5433)
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.url.host == "127.0.0.1"
        assert engine.url.port == 5433
        assert engine.url.database == "finpilot"
        assert engine.url.username == "finpilot_app"
        assert isinstance(engine.pool, NullPool)
        assert engine.hide_parameters
        assert not engine.echo
    finally:
        engine.dispose()


def test_password_is_preserved_and_masked_in_repr() -> None:
    secret = "synthetic@:/%#"
    engine = create_local_engine(username="test", password=SecretStr(secret), port=5432)
    try:
        assert engine.url.password == secret
        assert "synthetic" not in repr(engine)
        assert "synthetic" not in str(engine.url)
    finally:
        engine.dispose()
