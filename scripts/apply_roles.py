"""Helper script to apply or verify roles on the PostgreSQL database."""

import os

import psycopg2


def main() -> None:
    db_host = os.getenv("DB_HOST", "127.0.0.1")
    db_port = int(os.getenv("DB_PORT", "5439"))
    db_name = os.getenv("POSTGRES_DB", "ayursutra")
    admin_user = os.getenv("POSTGRES_USER", "ayursutra_admin")
    admin_pass = os.getenv("POSTGRES_PASSWORD", "ayursutra_secure_pass")

    sql_file = os.path.join(os.path.dirname(__file__), "..", "db", "init", "02-init-roles.sql")
    with open(sql_file, encoding="utf-8") as f:
        sql = f.read()

    conn = psycopg2.connect(
        host=db_host,
        port=db_port,
        dbname=db_name,
        user=admin_user,
        password=admin_pass,
    )
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(sql)
        print("02-init-roles.sql executed successfully.")

        cur.execute(
            "SELECT rolname FROM pg_roles WHERE rolname IN ('ayursutra_owner', 'ayursutra_app');"
        )
        roles = [r[0] for r in cur.fetchall()]
        print(f"Verified roles in database: {roles}")
    conn.close()


if __name__ == "__main__":
    main()
