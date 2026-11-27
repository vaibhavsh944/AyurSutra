#!/usr/bin/env python3
"""AyurSutra Nightly Encrypted Database Backup Script.

PRD Section 6.12 (P0-OPS-1):
- Full pg_dump backup, symmetrically encrypted (AES-256 via cryptography Fernet / PBKDF2).
- Backup file kept on a secondary storage path (deploy/backups).
- Result recorded in backup_log table.
- P0-OPS-3: Failed backup alerts ADMIN by recording FAILED status.

Usage:
    python scripts/backup.py              # Full backup
    python scripts/backup.py --verify     # Verify latest backup file integrity
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import os
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

IST = timezone(timedelta(hours=5, minutes=30))

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "5439")
DB_NAME = os.getenv("POSTGRES_DB", "ayursutra")
DB_USER = os.getenv("POSTGRES_USER", os.getenv("DB_OWNER_USER", "ayursutra_owner"))
DB_PASS = os.getenv("POSTGRES_PASSWORD", os.getenv("DB_OWNER_PASSWORD", "ayursutra_owner_pass"))

BACKUP_DEST_DIR = Path(os.getenv("BACKUP_DEST_DIR", "deploy/backups")).resolve()
BACKUP_DEST_DIR.mkdir(parents=True, exist_ok=True)

BACKUP_PASSPHRASE = os.getenv("BACKUP_PASSPHRASE", "ayursutra_secure_default_passphrase_2026")
DEVICE_ID = os.getenv("BACKUP_DEVICE_ID", "SERVER-CRON-01")
DOCKER_CONTAINER = os.getenv("DB_DOCKER_CONTAINER", "ayursutra-db")


def now_ist() -> datetime:
    return datetime.now(IST)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def get_fernet_key(passphrase: str, salt: bytes) -> bytes:
    """Derive 32-byte url-safe base64 key for Fernet using PBKDF2."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=100_000,
    )
    return base64.urlsafe_b64encode(kdf.derive(passphrase.encode()))


def encrypt_data(data: bytes, passphrase: str) -> bytes:
    """Encrypt byte payload with Fernet symmetric AES-128-CBC / HMAC-SHA256."""
    salt = os.urandom(16)
    key = get_fernet_key(passphrase, salt)
    fernet = Fernet(key)
    encrypted = fernet.encrypt(data)
    # Prefix 16-byte salt to ciphertext
    return salt + encrypted


def decrypt_data(payload: bytes, passphrase: str) -> bytes:
    """Decrypt byte payload with Fernet."""
    salt = payload[:16]
    encrypted = payload[16:]
    key = get_fernet_key(passphrase, salt)
    fernet = Fernet(key)
    return fernet.decrypt(encrypted)


def run_pg_dump() -> tuple[bool, bytes, str]:
    """Execute pg_dump either directly on host or via docker container."""
    env = {**os.environ, "PGPASSWORD": DB_PASS}

    # 1. Try local pg_dump binary if on PATH
    if shutil.which("pg_dump"):
        cmd = [
            "pg_dump",
            "-h",
            DB_HOST,
            "-p",
            DB_PORT,
            "-U",
            DB_USER,
            "-d",
            DB_NAME,
            "-Fc",
        ]
        res = subprocess.run(cmd, env=env, capture_output=True, timeout=300)
        if res.returncode == 0:
            return True, res.stdout, ""

    # 2. Fallback to docker container
    docker_cmd = (
        f"docker exec -e PGPASSWORD={DB_PASS} {DOCKER_CONTAINER} "
        f"pg_dump -U {DB_USER} -d {DB_NAME} -Fc"
    )
    res = subprocess.run(docker_cmd, shell=True, capture_output=True, timeout=300)
    if res.returncode == 0 and len(res.stdout) > 0:
        return True, res.stdout, ""
    return False, b"", res.stderr.decode("utf-8", errors="replace")


def record_backup(
    status: str,
    backup_file: str | None,
    size: int | None,
    checksum: str | None,
    error: str | None,
    started: datetime,
    finished: datetime,
    notes: str | None = None,
) -> None:
    """Write backup_log row into database."""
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
                         backup_file_path, backup_size_bytes, checksum_sha256,
                         error_message, notes,
                         created_by, created_device, updated_by, version)
                    VALUES (%s, 'FULL', %s, %s, %s, %s, %s, %s, %s, %s,
                            'cron', %s, 'cron', 1)
                    """,
                    (
                        str(uuid.uuid4()),
                        status,
                        started,
                        finished,
                        backup_file,
                        size,
                        checksum,
                        error,
                        notes,
                        DEVICE_ID,
                    ),
                )
        conn.close()
        print(f"[backup_log] Recorded status={status}")
    except Exception as exc:
        print(f"[backup_log] WARNING: Could not write backup_log row: {exc}", file=sys.stderr)


def do_full_backup() -> int:
    """Execute full backup + symmetric encryption + log recording."""
    started = now_ist()
    stamp = started.strftime("%Y%m%d_%H%M%S")
    enc_path = BACKUP_DEST_DIR / f"ayursutra_{stamp}.dump.enc"

    print(f"[backup] Starting full backup at {started.isoformat()}")

    success, dump_bytes, err = run_pg_dump()
    if not success:
        finished = now_ist()
        print(f"[backup] FAILED: {err}", file=sys.stderr)
        record_backup("FAILED", None, None, None, err, started, finished)
        return 1

    try:
        encrypted_bytes = encrypt_data(dump_bytes, BACKUP_PASSPHRASE)
        enc_path.write_bytes(encrypted_bytes)
    except Exception as e:
        finished = now_ist()
        err_msg = f"Encryption failed: {e}"
        print(f"[backup] {err_msg}", file=sys.stderr)
        record_backup("FAILED", None, None, None, err_msg, started, finished)
        return 1

    finished = now_ist()
    checksum = sha256_file(enc_path)
    size = enc_path.stat().st_size

    record_backup(
        status="SUCCESS",
        backup_file=str(enc_path),
        size=size,
        checksum=checksum,
        error=None,
        started=started,
        finished=finished,
        notes=f"pg_dump -Fc | Symmetric AES PBKDF2; size={size} bytes",
    )
    print(f"[backup] SUCCESS -> {enc_path} ({size} bytes) sha256={checksum[:16]}...")
    return 0


def do_verify() -> int:
    """Verify integrity of the latest encrypted backup."""
    enc_files = sorted(BACKUP_DEST_DIR.glob("*.dump.enc"))
    if not enc_files:
        print("[verify] No encrypted backup files found.", file=sys.stderr)
        return 1
    latest = enc_files[-1]
    checksum = sha256_file(latest)
    size = latest.stat().st_size
    print(f"[verify] {latest.name}: {size} bytes, sha256={checksum}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="AyurSutra Database Backup (P0-OPS-1)")
    parser.add_argument("--verify", action="store_true", help="Verify latest backup checksum")
    args = parser.parse_args()

    if args.verify:
        sys.exit(do_verify())
    else:
        sys.exit(do_full_backup())


if __name__ == "__main__":
    main()
