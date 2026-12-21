"""Apply migrations and seed a dedicated analytics database as its owner."""

import os
from pathlib import Path

import psycopg
from psycopg import sql

from app.semantic_layer.catalog import CATALOG
from datasets.seed import COLUMNS, DATASET_VERSION, generate

ROOT = Path(__file__).resolve().parents[3]
READER = "qp_reader"
STATE = "qp_state"


def provision_role(connection: psycopg.Connection, role: str, password: str) -> None:
    existing = connection.execute(
        """SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
                  OR EXISTS (SELECT 1 FROM pg_auth_members WHERE member = r.oid)
           FROM pg_roles AS r WHERE rolname = %s""", (role,),
    ).fetchone()
    if existing is None:
        connection.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(role)))
    elif existing[0]:
        raise ValueError(f"{role} must be a dedicated role without elevated privileges or memberships.")
    connection.execute(
        sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}")
        .format(sql.Identifier(role), sql.Literal(password))
    )


def bootstrap(admin_url: str, reader_password: str, state_password: str) -> dict[str, int]:
    with psycopg.connect(admin_url, connect_timeout=8) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(76134016)")
        connection.execute("CREATE SCHEMA IF NOT EXISTS qp_admin")
        connection.execute("CREATE TABLE IF NOT EXISTS qp_admin.migrations (name text PRIMARY KEY)")
        connection.execute("CREATE TABLE IF NOT EXISTS qp_admin.datasets (name text PRIMARY KEY)")
        for migration in sorted((ROOT / "datasets" / "migrations").glob("*.sql")):
            if not connection.execute(
                "SELECT 1 FROM qp_admin.migrations WHERE name = %s", (migration.name,)
            ).fetchone():
                connection.execute(migration.read_text(encoding="utf-8"), prepare=False)
                connection.execute("INSERT INTO qp_admin.migrations VALUES (%s)", (migration.name,))

        provision_role(connection, READER, reader_password)
        provision_role(connection, STATE, state_password)
        database = connection.info.dbname
        connection.execute(
            sql.SQL("REVOKE CONNECT, TEMPORARY, CREATE ON DATABASE {} FROM PUBLIC")
            .format(sql.Identifier(database))
        )
        connection.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO qp_reader, qp_state").format(sql.Identifier(database))
        )
        connection.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        connection.execute("REVOKE ALL ON SCHEMA analytics FROM qp_state")
        connection.execute("GRANT USAGE ON SCHEMA analytics TO qp_reader")
        connection.execute("REVOKE ALL ON ALL TABLES IN SCHEMA analytics FROM PUBLIC, qp_reader")
        for name, table in CATALOG.tables.items():
            connection.execute(
                sql.SQL("GRANT SELECT ({}) ON {} TO qp_reader").format(
                    sql.SQL(", ").join(map(sql.Identifier, table.columns)),
                    sql.Identifier(CATALOG.schema_name, name),
                )
            )
        connection.execute("ALTER ROLE qp_reader SET default_transaction_read_only = on")
        connection.execute("ALTER ROLE qp_reader SET statement_timeout = '5s'")
        connection.execute("ALTER ROLE qp_reader SET idle_in_transaction_session_timeout = '8s'")
        connection.execute("ALTER ROLE qp_reader SET search_path TO pg_catalog, analytics, pg_temp")
        connection.execute("CREATE SCHEMA IF NOT EXISTS qp_state")
        connection.execute("REVOKE ALL ON SCHEMA qp_state FROM PUBLIC, qp_reader")
        connection.execute("GRANT USAGE, CREATE ON SCHEMA qp_state TO qp_state")
        connection.execute("ALTER ROLE qp_state SET search_path TO qp_state, pg_catalog")
        connection.execute("ALTER ROLE qp_state SET statement_timeout = '10s'")

        counts: dict[str, int] = {}
        if not connection.execute(
            "SELECT 1 FROM qp_admin.datasets WHERE name = %s", (DATASET_VERSION,)
        ).fetchone():
            tables = generate()
            for name, rows in tables.items():
                statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
                    sql.Identifier(CATALOG.schema_name, name),
                    sql.SQL(", ").join(sql.Identifier(column) for column in COLUMNS[name].split()),
                )
                with connection.cursor().copy(statement) as cursor:
                    for row in rows:
                        cursor.write_row(row)
                counts[name] = len(rows)
            connection.execute("INSERT INTO qp_admin.datasets VALUES (%s)", (DATASET_VERSION,))
            connection.execute("ANALYZE")
        return counts


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    names = ("QP_ADMIN_URL", "QP_READER_PASSWORD", "QP_STATE_PASSWORD")
    values = tuple(os.getenv(name, "") for name in names)
    if not all(values):
        raise SystemExit("Set QP_ADMIN_URL, QP_READER_PASSWORD and QP_STATE_PASSWORD for the dedicated database.")
    counts = bootstrap(*values)
    if counts:
        print(f"Seeded {DATASET_VERSION}: {counts}")
    else:
        print(f"{DATASET_VERSION} is already installed.")


if __name__ == "__main__":
    main()
