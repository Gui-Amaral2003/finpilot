"""Prova local de privilégios com duas sessões e uma tabela descartável."""

from contextlib import ExitStack
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from finpilot.adapters.postgres.engine import create_app_engine, create_migrator_engine


class ProbeError(Exception):
    """Falha na prova de permissões."""


def _identity(conn: Connection, role: str) -> None:
    with conn.begin():
        identity = conn.exec_driver_sql(
            "SELECT session_user, current_user, current_database()"
        ).one()
        if tuple(identity) != (role, role, "finpilot"):
            raise ProbeError("Identidade ou banco inesperado.")


def _expect_denied(app: Connection, operation: str, statement: str) -> None:
    # Cada tentativa tem sua própria transação. Até um sucesso inesperado é revertido.
    with app.begin() as tx:
        try:
            app.exec_driver_sql(statement)
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) != "42501":
                raise
        else:
            raise ProbeError(f"Permissão excessiva para {operation}.")
        tx.rollback()
    print(f"OK | {operation} bloqueado (42501)")


def check_permissions(migrator: Connection, app: Connection) -> None:
    _identity(migrator, "finpilot_migrator")
    _identity(app, "finpilot_app")

    # Identificadores exclusivamente internos. Uma TEMP TABLE não seria visível à outra sessão.
    table = f"metadata.probe_{uuid4().hex}"
    lookup = text("SELECT to_regclass(:name)::oid")
    with migrator.begin():
        migrator.exec_driver_sql(f"CREATE TABLE {table} (id integer PRIMARY KEY)")
        oid = migrator.execute(lookup, {"name": table}).scalar_one()
    try:
        print(f"Prova | {table}")
        _expect_denied(app, "SELECT antes do GRANT", f"SELECT id FROM {table}")
        with migrator.begin():
            migrator.exec_driver_sql(f"GRANT SELECT, INSERT ON {table} TO finpilot_app")
        with app.begin():
            app.execute(text(f"INSERT INTO {table} (id) VALUES (:id)"), {"id": 1})
        with app.begin():
            if app.exec_driver_sql(f"SELECT id FROM {table}").scalars().all() != [1]:
                raise ProbeError("Registro sintético não confirmado.")
        print("OK | INSERT e SELECT autorizados")
        for operation, statement in (
            ("UPDATE", f"UPDATE {table} SET id = 2"),
            ("DELETE", f"DELETE FROM {table}"),
            ("TRUNCATE", f"TRUNCATE {table}"),
            ("ALTER TABLE", f"ALTER TABLE {table} ADD COLUMN extra integer"),
            ("DROP TABLE", f"DROP TABLE {table}"),
            ("CREATE TABLE", f"CREATE TABLE {table}_extra (id integer)"),
        ):
            _expect_denied(app, operation, statement)
    finally:
        with migrator.begin():
            migrator.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
            migrator.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
            if migrator.execute(lookup, {"name": table}).scalar_one() != oid:
                raise ProbeError("Objeto substituído. Limpeza cancelada.")
            migrator.exec_driver_sql(f"DROP TABLE {table}")
        print("OK | tabela de prova removida")


def main() -> int:
    try:
        with ExitStack() as stack:
            migrator = create_migrator_engine()
            stack.callback(migrator.dispose)
            app = create_app_engine()
            stack.callback(app.dispose)
            if app.url.port != migrator.url.port:
                raise ProbeError("Portas divergentes.")
            check_permissions(
                stack.enter_context(migrator.connect()), stack.enter_context(app.connect())
            )
    except ProbeError as error:
        print(f"ERRO | {error}")
        return 1
    except (SQLAlchemyError, ValidationError) as error:
        print(f"ERRO | verifique a configuração e a tabela de prova ({type(error).__name__})")
        return 1
    print("OK | permissões verificadas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
