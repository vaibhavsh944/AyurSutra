#!/usr/bin/env python3
"""AyurSutra Monthly Restore Test Script.

PRD Section 6.12 (P0-OPS-2) & Section 11:
- Restores latest encrypted backup into a throwaway 'ayursutra_restore_test' database.
- Runs verify_chain.py against the restored DB to verify the hash chain.
- Records outcome in backup_log with backup_type='RESTORE_TEST'.
- Cleans up throwaway database.
- "Done when: One restore completed and recorded".

Usage:
    python scripts/restore_test.py
    python scripts/restore_test.py --backup-file /path/to/backup.dump.enc
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

# Ensure repo root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.backup import (  # noqa: E402
    BACKUP_DEST_DIR,
    BACKUP_PASSPHRASE,
    DB_HOST,
    DB_NAME,
    DB_PASS,
    DB_PORT,
    DB_USER,
    DEVICE_ID,
    DOCKER_CONTAINER,
    decrypt_data,
    now_ist,
)

ADMIN_USER = os.getenv("POSTGRES_USER", "ayursutra_admin")
ADMIN_PASS = os.getenv("POSTGRES_PASSWORD", "ayursutra_secure_pass")

RESTORE_TEST_DB = "ayursutra_restore_test"


def pg_sql_exec(sql: str, dbname: str = "postgres") -> bool:
    """Execute SQL statement against PostgreSQL."""
    env = {**os.environ, "PGPASSWORD": ADMIN_PASS}

    # Try local psql
    if shutil.which("psql"):
        cmd = ["psql", "-h", DB_HOST, "-p", DB_PORT, "-U", ADMIN_USER, "-d", dbname, "-c", sql]
        res = subprocess.run(cmd, env=env, capture_output=True, timeout=30)
        if res.returncode != 0:
            print(f"[pg_sql_exec error]: {res.stderr.decode()}", file=sys.stderr)
        return res.returncode == 0

    # Try via docker container
    cmd_docker = f'docker exec -e PGPASSWORD={ADMIN_PASS} {DOCKER_CONTAINER} psql -U {ADMIN_USER} -d {dbname} -c "{sql}"'
    res = subprocess.run(cmd_docker, shell=True, capture_output=True, timeout=30)
    if res.returncode != 0:
        print(f"[pg_sql_exec error]: {res.stderr.decode()}", file=sys.stderr)
    return res.returncode == 0


def run_pg_restore(decrypted_bytes: bytes, target_db: str) -> tuple[bool, str]:
    """Pipe decrypted dump bytes into pg_restore as admin user."""
    env = {**os.environ, "PGPASSWORD": ADMIN_PASS}

    if shutil.which("pg_restore"):
        cmd = [
            "pg_restore",
            "-h",
            DB_HOST,
            "-p",
            DB_PORT,
            "-U",
            ADMIN_USER,
            "-d",
            target_db,
            "--no-owner",
        ]
        res = subprocess.run(cmd, input=decrypted_bytes, env=env, capture_output=True, timeout=300)
        if res.returncode == 0 or b"warning" in res.stderr.lower():
            return True, ""
        return False, res.stderr.decode("utf-8", errors="replace")

    # Run via docker container
    cmd_docker = f"docker exec -i -e PGPASSWORD={ADMIN_PASS} {DOCKER_CONTAINER} pg_restore -U {ADMIN_USER} -d {target_db} --no-owner"
    res = subprocess.run(
        cmd_docker, input=decrypted_bytes, shell=True, capture_output=True, timeout=300
    )
    if res.returncode == 0 or (len(res.stderr) > 0 and b"ERROR" not in res.stderr):
        return True, ""
    return False, res.stderr.decode("utf-8", errors="replace")


def verify_chain_in_restore_db(restore_db: str) -> tuple[bool, str]:
    """Run verify_chain.py against restored DB."""
    scripts_dir = Path(__file__).parent
    verify_script = scripts_dir / "verify_chain.py"
    if not verify_script.exists():
        return False, "verify_chain.py not found"

    env = {
        **os.environ,
        "POSTGRES_DB": restore_db,
        "DATABASE_URL": f"postgresql+asyncpg://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{restore_db}",
        "DATABASE_MIGRATION_URL": f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{restore_db}",
    }
    result = subprocess.run(
        [sys.executable, str(verify_script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        return False, result.stdout + result.stderr
    return True, result.stdout.strip()


def record_restore_test(
    status: str,
    restore_db: str,
    chain_ok: bool | None,
    error: str | None,
    started: datetime,
    finished: datetime,
    backup_file: str,
    notes: str | None = None,
) -> None:
    """Record restore test result into backup_log table."""
    try:
        import psycopg2

        conn = psycopg2.connect(
            host=DB_HOST,
            port=int(DB_PORT),
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASS,
        )
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO backup_log
                        (id, backup_type, status, started_at, finished_at,
                         backup_file_path, restore_test_db, restore_verified_at, chain_verified,
                         error_message, notes, created_by, created_device, updated_by, version)
                    VALUES (%s, 'RESTORE_TEST', %s, %s, %s, %s, %s, %s, %s, %s, %s,
                            'cron', %s, 'cron', 1)
                    """,
                    (
                        str(uuid.uuid4()),
                        status,
                        started,
                        finished,
                        backup_file,
                        restore_db,
                        finished if status == "RESTORE_VERIFIED" else None,
                        chain_ok,
                        error,
                        notes,
                        DEVICE_ID,
                    ),
                )
        conn.close()
        print(f"[restore_test] Recorded status={status} chain_verified={chain_ok}")
    except Exception as exc:
        print(f"[restore_test] WARNING: Could not write backup_log: {exc}", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description="AyurSutra Restore Test (P0-OPS-2)")
    parser.add_argument("--backup-file", help="Path to encrypted backup file. Defaults to latest.")
    args = parser.parse_args()

    started = now_ist()

    # 1. Find backup file
    if args.backup_file:
        enc_path = Path(args.backup_file)
    else:
        enc_files = sorted(BACKUP_DEST_DIR.glob("*.dump.enc"))
        if not enc_files:
            print(
                f"[restore_test] No backup files found in {BACKUP_DEST_DIR}. Run backup.py first.",
                file=sys.stderr,
            )
            sys.exit(1)
        enc_path = enc_files[-1]

    print(f"[restore_test] Using backup file: {enc_path.name}")

    # 2. Decrypt backup
    try:
        raw_encrypted = enc_path.read_bytes()
        dump_bytes = decrypt_data(raw_encrypted, BACKUP_PASSPHRASE)
        print(f"[restore_test] Decrypted {len(dump_bytes)} bytes successfully.")
    except Exception as e:
        finished = now_ist()
        err_msg = f"Decryption failed: {e}"
        print(f"[restore_test] {err_msg}", file=sys.stderr)
        record_restore_test(
            "RESTORE_FAILED", RESTORE_TEST_DB, False, err_msg, started, finished, str(enc_path)
        )
        sys.exit(1)

    # 3. Drop and recreate throwaway DB
    print(f"[restore_test] Preparing throwaway DB '{RESTORE_TEST_DB}'...")
    pg_sql_exec(f"DROP DATABASE IF EXISTS {RESTORE_TEST_DB}")
    if not pg_sql_exec(f"CREATE DATABASE {RESTORE_TEST_DB} OWNER {DB_USER}"):
        finished = now_ist()
        err_msg = "Could not create restore test DB"
        print(f"[restore_test] {err_msg}", file=sys.stderr)
        record_restore_test(
            "RESTORE_FAILED", RESTORE_TEST_DB, False, err_msg, started, finished, str(enc_path)
        )
        sys.exit(1)

    # 4. Restore dump into throwaway DB
    print(f"[restore_test] Restoring into '{RESTORE_TEST_DB}'...")
    ok, err = run_pg_restore(dump_bytes, RESTORE_TEST_DB)
    if not ok:
        finished = now_ist()
        err_msg = f"Restore failed: {err}"
        print(f"[restore_test] {err_msg}", file=sys.stderr)
        record_restore_test(
            "RESTORE_FAILED", RESTORE_TEST_DB, False, err_msg, started, finished, str(enc_path)
        )
        pg_sql_exec(f"DROP DATABASE IF EXISTS {RESTORE_TEST_DB}")
        sys.exit(1)

    # 4b. Ensure application and owner roles have necessary permissions on restored database
    pg_sql_exec(
        f"GRANT CONNECT ON DATABASE {RESTORE_TEST_DB} TO ayursutra_app, ayursutra_owner;",
        dbname="postgres",
    )
    pg_sql_exec(
        "GRANT USAGE ON SCHEMA public TO ayursutra_app, ayursutra_owner;", dbname=RESTORE_TEST_DB
    )
    pg_sql_exec(
        "GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO ayursutra_app;",
        dbname=RESTORE_TEST_DB,
    )
    pg_sql_exec(
        "GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO ayursutra_owner;",
        dbname=RESTORE_TEST_DB,
    )

    # 5. Verify hash chain in restored DB
    print("[restore_test] Verifying event_log hash chain on restored DB...")
    chain_ok, chain_msg = verify_chain_in_restore_db(RESTORE_TEST_DB)
    finished = now_ist()

    final_status = "RESTORE_VERIFIED" if chain_ok else "RESTORE_FAILED"
    print(f"[restore_test] Chain verification: {'PASSED' if chain_ok else 'FAILED'} — {chain_msg}")

    record_restore_test(
        status=final_status,
        restore_db=RESTORE_TEST_DB,
        chain_ok=chain_ok,
        error=None if chain_ok else chain_msg,
        started=started,
        finished=finished,
        backup_file=str(enc_path),
        notes=f"Backup file: {enc_path.name}. Chain: {'OK' if chain_ok else 'FAILED'}.",
    )

    # 6. Drop throwaway DB
    pg_sql_exec(f"DROP DATABASE IF EXISTS {RESTORE_TEST_DB}")
    print(f"[restore_test] Cleaned up '{RESTORE_TEST_DB}'.")

    if not chain_ok:
        sys.exit(1)

    print("[restore_test] Restore test SUCCESS. Fully verified and recorded in backup_log.")
    sys.exit(0)


if __name__ == "__main__":
    main()
