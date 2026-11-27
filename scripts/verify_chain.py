#!/usr/bin/env python3
"""AyurSutra Event Log Hash Chain Verification CLI.

PRD Section 6.4 (P0-LOG-5):
A verify command re-walks the chain and reports the first break.
"""

import argparse
import sys
from pathlib import Path

# Ensure DL root is in sys.path
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from backend.app.db.session import SyncSessionLocal  # noqa: E402
from backend.app.services.audit import verify_event_chain  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify AyurSutra event_log cryptographic hash chain integrity."
    )
    parser.add_argument(
        "--start",
        type=int,
        default=1,
        help="Starting sequence number (default: 1)",
    )
    parser.add_argument(
        "--end",
        type=int,
        default=None,
        help="Ending sequence number (default: latest)",
    )

    args = parser.parse_args()

    print("Verifying AyurSutra audit log hash chain...")
    session = SyncSessionLocal()
    try:
        result = verify_event_chain(
            session=session,
            start_sequence_num=args.start,
            end_sequence_num=args.end,
        )

        if result.is_valid:
            print(f"[SUCCESS] {result.message}")
            print(f"Total events verified: {result.total_events_checked}")
            if result.last_hash:
                print(f"Latest anchor hash:    {result.last_hash}")
            sys.exit(0)
        else:
            print(f"[TAMPER DETECTED] {result.message}")
            print(f"Error Type:            {result.error_type}")
            print(f"Failed Sequence Num:   {result.failed_sequence_num}")
            print(f"Failed Event ID:       {result.failed_event_id}")
            print(f"Expected Hash:         {result.expected_hash}")
            print(f"Actual Hash:           {result.actual_hash}")
            sys.exit(1)
    finally:
        session.close()


if __name__ == "__main__":
    main()
