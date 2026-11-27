"""Servicio `migrate` de Docker: roles de minimo privilegio + migraciones Alembic.

Orden (todo idempotente):
1. `db_roles.sql` como superusuario: crea `acuarius_migrator` y `acuarius_app` y
   fija sus contrasenas de desarrollo (el SQL no define ninguna).
2. `alembic upgrade head` con MIGRATION_DATABASE_URL (rol migrador).
3. `db_roles.sql` otra vez: una tabla nueva falla cerrada hasta reaplicarlo.
Las semillas (catalogos de estado) viajan dentro de las migraciones Alembic; los
ajustes de politicas los inserta la API al arrancar (`sync_on_startup`, solo INSERT
de claves nuevas), por eso un segundo `up` no duplica nada.
"""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import asyncpg

ROLES_SQL = Path(os.environ.get("DB_ROLES_SQL", "/deploy/db_roles.sql"))
ROLE_PASSWORD_VARS = {
    "acuarius_migrator": "ACUARIUS_MIGRATOR_PASSWORD",
    "acuarius_app": "ACUARIUS_APP_PASSWORD",
}


async def apply_roles() -> None:
    connection = await asyncpg.connect(
        host=os.environ.get("POSTGRES_HOST", "db"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        database=os.environ["POSTGRES_DB"],
    )
    try:
        await connection.execute(ROLES_SQL.read_text(encoding="utf-8"))
        for role_name, password_var in ROLE_PASSWORD_VARS.items():
            statement = await connection.fetchval(
                "SELECT format('ALTER ROLE %I PASSWORD %L', $1::text, $2::text)",
                role_name,
                os.environ[password_var],
            )
            await connection.execute(statement)
    finally:
        await connection.close()


def main() -> None:
    asyncio.run(apply_roles())
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    asyncio.run(apply_roles())
    print("migrate: roles y migraciones al dia", file=sys.stderr)


main()
