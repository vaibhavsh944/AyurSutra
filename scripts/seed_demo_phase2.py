"""Seed Phase 2 Demo Data CLI Script.

PRD Section 3 (WP2.1):
Creates five demo logins, 2 counters, 3 therapy rooms, 4 therapists,
demo Procedure Master, demo fitness checklists, demo vital limits,
demo diagnosis list, and demo formulary with allergen tags.
"""

import pathlib
import sys

# Ensure repository root is on sys.path
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from backend.app.db.session import SyncSessionLocal
from backend.app.services.demo_service import get_app_mode, seed_phase2_demo_data


def main() -> None:
    print("[*] Seeding Phase 2 DEMO data into AyurSutra...")
    with SyncSessionLocal() as session:
        stats = seed_phase2_demo_data(session, user_id="cli_seed")
        mode = get_app_mode(session)
        print(f"[+] Seeding completed successfully. Current app_mode = {mode}")
        for k, v in stats.items():
            print(f"    - {k}: {v} created")


if __name__ == "__main__":
    main()
