"""Conexões síncronas para o PostgreSQL local."""

from pydantic import SecretStr
from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.pool import NullPool

from finpilot.config import AdminSettings, AppSettings, MigratorSettings


def create_local_engine(*, username: str, password: SecretStr, port: int) -> Engine:
    """Constrói o engine sem abrir conexão ou escolher uma identidade privilegiada."""
    url = URL.create(
        "postgresql+psycopg",
        username=username,
        password=password.get_secret_value(),
        host="127.0.0.1",
        port=port,
        database="finpilot",
    )
    return create_engine(
        url,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"hostaddr": "127.0.0.1", "connect_timeout": 5, "options": "-c timezone=UTC"},
    )


def create_app_engine() -> Engine:
    """Usado pelos processos de ingestão."""
    settings = AppSettings()
    return create_local_engine(
        username="finpilot_app", password=settings.db_password, port=settings.db_port
    )


def create_migrator_engine() -> Engine:
    """Reservado para migrations e diagnóstico do migrator."""
    settings = MigratorSettings()
    return create_local_engine(
        username="finpilot_migrator", password=settings.db_password, port=settings.db_port
    )


def create_admin_engine() -> Engine:
    """Reservado para administração local."""
    settings = AdminSettings()
    return create_local_engine(
        username="finpilot", password=settings.db_password, port=settings.db_port
    )
