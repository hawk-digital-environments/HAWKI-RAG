"""Apply Alembic and grant the restricted runtime login in the local database."""

import argparse
import json
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
import psycopg
from psycopg import sql
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url, URL
from sqlalchemy.exc import SQLAlchemyError

from hawki_backend.historical_archive import EMPTY_DATABASE, INSTALLATION_MARKER
from hawki_backend.persistence.schema import SCHEMA_NAME
from hawki_backend.readiness import (
    check_database,
    required_tables,
    verify_historical_isolation,
)

ROLE = "hawki_backend_app"


def main(fresh_only: bool) -> None:
    env = os.environ
    if (
        env.get("RAWKI_LOCAL_DATABASE_BOOTSTRAP") != "true"
        or env.get("DB_HOST") != "postgres"
    ):
        raise ValueError("Explicit local database bootstrap is required")
    runtime = make_url(env["RAG_BACKEND_DB_DSN"])
    if (
        runtime.drivername != "postgresql+psycopg"
        or runtime.host != "postgres"
        or runtime.port not in (None, 5432)
        or runtime.query
        or runtime.username != ROLE
        or runtime.database != env["POSTGRES_DB"]
        or not runtime.password
    ):
        raise ValueError("Runtime DSN is not the expected local target")

    if fresh_only:
        try:
            check_database(env)
        except (SQLAlchemyError, ValueError):
            shared = INSTALLATION_MARKER.parent
            if not shared.is_mount() or any(shared.iterdir()):
                raise SystemExit(
                    "The database failed readiness and shared storage is not empty. "
                    "Restore the database and credentials that belong to this storage."
                ) from None
        else:
            print('{"runtime_role_check": "PASS"}')
            return

    admin = URL.create(
        "postgresql+psycopg",
        username=env["POSTGRES_USER"],
        password=env["POSTGRES_PASSWORD"],
        host="postgres",
        database=runtime.database,
    )
    engine = create_engine(admin)
    schema, role = sql.Identifier(SCHEMA_NAME), sql.Identifier(ROLE)
    try:
        with engine.begin() as connection:
            with connection.connection.driver_connection.cursor() as cursor:
                cursor.execute(
                    "SELECT rolsuper FROM pg_roles WHERE rolname=current_user"
                )
                if not cursor.fetchone()[0]:
                    raise ValueError(
                        "Local bootstrap requires the local database administrator"
                    )
                if fresh_only:
                    cursor.execute(EMPTY_DATABASE)
                    if not cursor.fetchone()[0]:
                        raise SystemExit(
                            "Existing local database failed readiness. Restore its runtime "
                            "credentials or run the explicit local database bootstrap in the runtime guide."
                        )
                cursor.execute(
                    """
                    SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole
                        OR rolreplication OR rolbypassrls)
                        AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member=pg_roles.oid)
                    FROM pg_roles WHERE rolname=%s
                    """,
                    (ROLE,),
                )
                existing = cursor.fetchone()
                if existing is None:
                    cursor.execute(
                        sql.SQL("CREATE ROLE {} LOGIN NOINHERIT PASSWORD {}").format(
                            role, sql.Literal(runtime.password)
                        )
                    )
                elif not existing[0]:
                    raise ValueError("Existing runtime role has unexpected privileges")
                else:
                    with psycopg.connect(
                        **runtime.translate_connect_args(
                            username="user", database="dbname"
                        ),
                        connect_timeout=3,
                    ):
                        pass  # Confirm the existing password before applying any grants.

                verify_historical_isolation(connection, ROLE)
                config = Config(
                    str(
                        Path(__file__).resolve().parents[2]
                        / "python_backend"
                        / "alembic.ini"
                    )
                )
                config.attributes["connection"] = connection
                command.upgrade(config, "head")

                cursor.execute(
                    sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        sql.Identifier(runtime.database), role
                    )
                )
                cursor.execute(
                    sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(schema, role)
                )
                cursor.execute(
                    sql.SQL("GRANT SELECT ON {}.alembic_version TO {}").format(
                        schema, role
                    )
                )
                for table, privileges in required_tables(env).items():
                    cursor.execute(
                        sql.SQL("GRANT {} ON TABLE {}.{} TO {}").format(
                            sql.SQL(",").join(map(sql.SQL, sorted(privileges))),
                            schema,
                            sql.Identifier(table.name),
                            role,
                        )
                    )
                cursor.execute(
                    sql.SQL(
                        "GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA {} TO {}"
                    ).format(schema, role)
                )
                cursor.execute("SELECT version_num FROM hawki_backend.alembic_version")
                revision = cursor.fetchone()[0]
    finally:
        engine.dispose()
    check_database(env)
    print(json.dumps({"revision_after": revision, "runtime_role_check": "PASS"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh-only", action="store_true")
    try:
        main(parser.parse_args().fresh_only)
    except Exception as error:
        print(
            json.dumps(
                {"local_database_bootstrap": "FAIL", "error_type": type(error).__name__}
            )
        )
        raise SystemExit(1) from None
