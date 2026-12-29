"""Diagnóstico manual do Compose local. Execute na raiz com uv run --locked python scripts/check_postgres.py."""

from pydantic import ValidationError
from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from finpilot.adapters.postgres.engine import create_local_engine
from finpilot.config import Settings


def check_transactions(connection: Connection) -> None:
    insert = text("INSERT INTO pg_temp.finpilot_probe (id) VALUES (:id)")
    with connection.begin():
        version, database, username, timezone = connection.execute(
            text(
                "SELECT current_setting('server_version'), current_database(), "
                "current_user, current_setting('TimeZone')"
            )
        ).one()
        if (database, username, timezone) != ("finpilot", "finpilot", "UTC"):
            raise RuntimeError("Banco, identidade ou fuso inesperado.")
        print(f"PostgreSQL {version} | banco={database} | usuário={username} | fuso={timezone}")
        connection.execute(text("CREATE TEMP TABLE finpilot_probe (id integer PRIMARY KEY)"))
        connection.execute(insert, {"id": 1})

    # A violação da chave primária deve reverter também o INSERT do id 2.
    try:
        with connection.begin():
            connection.execute(insert, {"id": 2})
            connection.execute(insert, {"id": 1})
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) != "23505":
            raise
    else:
        raise RuntimeError("A violação de unicidade esperada não ocorreu.")

    with connection.begin():
        ids = connection.execute(text("SELECT id FROM pg_temp.finpilot_probe")).scalars().all()
        if ids != [1]:
            raise RuntimeError("Falha ao conferir commit e rollback.")
    print("OK | COMMIT preservou id=1 | ROLLBACK desfez id=2")


def main() -> int:
    try:
        settings = Settings()
        # O usuário do Compose é usado somente neste diagnóstico administrativo.
        engine = create_local_engine(
            username="finpilot", password=settings.db_password, port=settings.db_port
        )
        try:
            with engine.connect() as connection:
                check_transactions(connection)
        finally:
            engine.dispose()
    except ValidationError:
        print("Configuração inválida. Confira a porta e a senha no .env local.")
        return 1
    except SQLAlchemyError as error:
        print(f"Falha no diagnóstico PostgreSQL ({type(error).__name__}).")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
