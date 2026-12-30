"""Confere identidades locais por SELECT. Uso opcional com --role app, migrator ou admin."""

import argparse

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from finpilot.adapters.postgres.engine import (
    create_admin_engine,
    create_app_engine,
    create_migrator_engine,
)

_IDENTITIES = {
    "app": ("finpilot_app", create_app_engine),
    "migrator": ("finpilot_migrator", create_migrator_engine),
    "admin": ("finpilot", create_admin_engine),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=_IDENTITIES)
    role = parser.parse_args().role
    for name in [role] if role else _IDENTITIES:
        expected, factory = _IDENTITIES[name]
        try:
            engine = factory()
            try:
                with engine.connect() as conn:
                    row = conn.execute(
                        text(
                            "SELECT session_user, current_user, current_database(), "
                            "current_setting('TimeZone')"
                        )
                    ).one()
            finally:
                engine.dispose()
        except ValidationError:
            print(f"ERRO | {name} | configuração ausente ou inválida")
            return 1
        except SQLAlchemyError as error:
            print(f"ERRO | {name} | conexão ou consulta ({type(error).__name__})")
            return 1
        if tuple(row) != (expected, expected, "finpilot", "UTC"):
            print(f"ERRO | {name} | identidade, banco ou fuso inesperado")
            return 1
        print(f"OK | {expected} | finpilot | UTC")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
