"""Conexões síncronas para o PostgreSQL local."""

from pydantic import SecretStr
from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.pool import NullPool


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
        connect_args={"connect_timeout": 5, "options": "-c timezone=UTC"},
    )
