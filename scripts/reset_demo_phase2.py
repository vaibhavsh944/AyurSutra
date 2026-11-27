"""Reset Phase 2 Demo Data CLI Script.

PRD Section 3 (WP2.1):
Wipes all demo data across the database.
"""

import pathlib
import sys

# Ensure repository root is on sys.path
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from backend.app.db.session import SyncSessionLocal
from backend.app.services.demo_service import reset_phase2_demo_data


def main() -> None:
    print("[*] Wiping all Phase 2 DEMO data from AyurSutra...")
    with SyncSessionLocal() as session:
        deleted = reset_phase2_demo_data(session, user_id="cli_reset")
        print(f"[+] Reset completed. Total demo rows deleted: {deleted}")


if __name__ == "__main__":
    main()
