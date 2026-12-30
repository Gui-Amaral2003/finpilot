"""Ativação inicial das duas roles do Compose. Não rotaciona senhas."""

import os
import secrets
from pathlib import Path

import psycopg
from psycopg import sql
from pydantic import ValidationError

from finpilot.config import AdminSettings, AppSettings, MigratorSettings

_ROLES = ("finpilot_app", "finpilot_migrator")


class SetupError(Exception):
    """Somente mensagens fixas, sem parâmetros de conexão."""


def _check_roles(conn: psycopg.Connection[tuple[object, ...]]) -> bool:
    conn.execute("SELECT pg_advisory_xact_lock(15301, 152)")
    rows = conn.execute(
        """
        SELECT rolname, rolcanlogin, rolpassword IS NOT NULL,
               shobj_description(oid, 'pg_authid') = 'finpilot local bootstrap v1'
               AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
               AND NOT EXISTS (SELECT FROM pg_auth_members m WHERE m.member = r.oid)
               AND NOT has_database_privilege(oid, current_database(), 'CREATE')
               AND has_schema_privilege(oid, 'metadata', 'USAGE')
               AND has_schema_privilege(oid, 'metadata', 'CREATE') = (rolname = 'finpilot_migrator')
               AND (SELECT nspowner FROM pg_namespace WHERE nspname = 'metadata')
                   = 'finpilot_migrator'::regrole
        FROM pg_authid r WHERE rolname IN ('finpilot_app', 'finpilot_migrator')
        """
    ).fetchall()
    if len(rows) != 2 or not all(row[3] for row in rows):
        raise SetupError("Revise o bootstrap e os privilégios das roles.")
    states = {(row[1], row[2]) for row in rows}
    if states == {(True, True)}:
        return True
    if states != {(False, False)}:
        raise SetupError("Estado parcial ou senha preexistente. Nenhuma rotação automática.")
    return False


def _prepare_files(port: int, active: bool) -> tuple[AppSettings, MigratorSettings]:
    for suffix in ("app", "migrator"):
        path = Path(f".env.{suffix}")
        prefix = f"FINPILOT_{suffix.upper()}_DB_"
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise SetupError("Caminho de credencial inválido.")
        if path.exists():
            continue
        if active:
            raise SetupError("Role ativa sem arquivo de credencial. Restaure o arquivo original.")
        content = f"{prefix}PORT={port}\n{prefix}PASSWORD={secrets.token_hex(32)}\n"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())

    credentials = AppSettings(), MigratorSettings()
    for item in credentials:
        password = item.db_password.get_secret_value()
        if (
            item.db_port != port
            or len(password) != 64
            or not all(c in "0123456789abcdef" for c in password)
        ):
            raise SetupError("Porta ou formato de credencial inesperado. Arquivos preservados.")
    return credentials


def activate() -> None:
    if not Path("compose.yaml").is_file() or not Path("src/finpilot/config.py").is_file():
        raise SetupError("Execute na raiz do FinPilot.")
    if any(k.upper().startswith(("FINPILOT_APP_", "FINPILOT_MIGRATOR_")) for k in os.environ):
        raise SetupError("Remova overrides de app e migrator desta sessão antes da ativação.")
    admin = AdminSettings()
    with psycopg.connect(
        host="127.0.0.1",
        hostaddr="127.0.0.1",
        dbname="finpilot",
        port=admin.db_port,
        connect_timeout=5,
        user="finpilot",
        password=admin.db_password.get_secret_value(),
    ) as conn:
        conn.execute("SET LOCAL search_path = pg_catalog")
        active = _check_roles(conn)
        credentials = _prepare_files(admin.db_port, active)
        if len({admin.db_password, *(item.db_password for item in credentials)}) != 3:
            raise SetupError("As senhas devem ser distintas.")
        if not active:
            conn.execute("SET LOCAL password_encryption = 'scram-sha-256'")
            for role, item in zip(_ROLES, credentials, strict=True):
                conn.pgconn.change_password(
                    role.encode(), item.db_password.get_secret_value().encode()
                )
                conn.execute(sql.SQL("ALTER ROLE {} LOGIN").format(sql.Identifier(role)))

    # As novas sessões só enxergam o LOGIN depois do commit administrativo.
    for role, item in zip(_ROLES, credentials, strict=True):
        with psycopg.connect(
            host="127.0.0.1",
            hostaddr="127.0.0.1",
            dbname="finpilot",
            port=admin.db_port,
            connect_timeout=5,
            user=role,
            password=item.db_password.get_secret_value(),
        ) as check:
            if check.execute("SELECT current_user").fetchone() != (role,):
                raise SetupError("Identidade inesperada.")
            print(f"OK | {role} | conexão confirmada")
    print("Credenciais mantidas." if active else "Roles ativadas.")


def main() -> int:
    try:
        activate()
    except SetupError as exc:
        print(str(exc))
        return 1
    except (psycopg.Error, OSError, ValidationError, ValueError) as exc:
        print(f"Falha na ativação ({type(exc).__name__}). Confira bootstrap, arquivos e conexão.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
