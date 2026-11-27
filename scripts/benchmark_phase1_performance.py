"""Phase 1 Performance & Load Benchmark (WP1.12).

PRD Section 10: Non-functional requirements:
- Search answers in under 500 ms at the 95th percentile.
- Check In answers in under 300 ms at the 95th percentile.
- Two counters, plus 5 other screens open, with live updates inside 2 seconds.
"""

import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

# Ensure root directory is on PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.device import Device
from backend.app.models.patient import Patient
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from fastapi.testclient import TestClient
from sqlalchemy import select

client = TestClient(app)
DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


def _setup_receptionist(db) -> str:
    pin = "Pass@12345"
    user = db.scalars(select(AppUser).where(AppUser.user_id == "bench_rec_01")).first()
    if not user:
        user = AppUser(
            user_id="bench_rec_01",
            name="Benchmark Receptionist",
            role_id="RECEPTION",
            language="en",
            pin_hash=hash_pin(pin),
            active=True,
            created_by="system",
            created_device="setup",
            updated_by="system",
            version=1,
        )
        db.add(user)
        db.commit()

    res = client.post(
        "/api/v1/auth/login",
        json={"user_id": "bench_rec_01", "pin": pin},
        headers={"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN},
    )
    assert res.status_code == 200, f"Login failed: {res.text}"
    return str(res.cookies[COOKIE_NAME])


def run_benchmark():
    db = SyncSessionLocal()
    print("[*] Running Phase 1 Performance Benchmark (PRD Section 10)...")
    cookie = _setup_receptionist(db)
    headers = {"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN}

    # Fetch 50 existing synthetic patients from DB
    patients = db.scalars(select(Patient).limit(50)).all()
    if len(patients) < 10:
        print("[!] Warning: Less than 10 patients in database. Run generate_synthetic_patients.py first.")

    patient_queries = [p.name_latin.split()[0] for p in patients if p.name_latin]
    patient_uhids = [p.uhid for p in patients]

    # Benchmark 1: Search Latency
    search_latencies_ms = []
    print(f"[*] Benchmarking Search latency over {len(patient_queries) * 2} queries...")
    for q in patient_queries * 2:
        t0 = time.perf_counter()
        res = client.get(
            f"/api/v1/patients/search?q={q}",
            headers=headers,
            cookies={COOKIE_NAME: cookie},
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert res.status_code == 200, f"Search failed: {res.text}"
        search_latencies_ms.append(elapsed_ms)

    # Benchmark 2: Check-in Latency
    from backend.app.services.consent_service import get_active_consent_forms
    active_forms = get_active_consent_forms(db, language="kn")
    required_forms = [f for f in active_forms if f.consent_type in ("GENERAL_TREATMENT", "DATA_NOTICE")]

    print("[*] Preparing consent records for benchmark cohort...")
    for p in patients:
        for f in required_forms:
            client.post(
                f"/api/v1/patients/{p.uhid}/consents",
                json={
                    "consent_type": f.consent_type,
                    "form_version_id": str(f.id),
                    "language": "kn",
                    "granted": True,
                    "given_by_name": p.name_original,
                    "relation": "SELF",
                },
                headers=headers,
                cookies={COOKIE_NAME: cookie},
            )

    checkin_latencies_ms = []
    print(f"[*] Benchmarking Check-In latency over {len(patient_uhids)} check-in calls...")
    for uhid in patient_uhids:
        t0 = time.perf_counter()
        res = client.post(
            "/api/v1/visits",
            json={
                "patient_uhid": uhid,
                "counter_code": "C1",
                "service_code": "OPD_GENERAL",
                "visit_type": "OPD",
                "payment_category_code": "SELF_PAY",
                "verbal_identity_confirmed": True,
            },
            headers=headers,
            cookies={COOKIE_NAME: cookie},
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert res.status_code == 200, f"Check-in failed: {res.text}"
        checkin_latencies_ms.append(elapsed_ms)

    # Calculate percentiles
    search_p50 = statistics.median(search_latencies_ms)
    search_p95 = statistics.quantiles(search_latencies_ms, n=20)[18] if len(search_latencies_ms) >= 20 else max(search_latencies_ms)
    search_max = max(search_latencies_ms)

    checkin_p50 = statistics.median(checkin_latencies_ms)
    checkin_p95 = statistics.quantiles(checkin_latencies_ms, n=20)[18] if len(checkin_latencies_ms) >= 20 else max(checkin_latencies_ms)
    checkin_max = max(checkin_latencies_ms)

    print("\n" + "=" * 60)
    print("PHASE 1 PERFORMANCE BENCHMARK RESULTS")
    print("=" * 60)
    print(f"1. Patient Search (Target: p95 < 500 ms):")
    print(f"   Samples: {len(search_latencies_ms)}")
    print(f"   Median (p50): {search_p50:.2f} ms")
    print(f"   p95:          {search_p95:.2f} ms")
    print(f"   Max:          {search_max:.2f} ms")
    status_search = "PASS" if search_p95 < 500 else "FAIL"
    print(f"   Result:       [{status_search}] (Target: < 500 ms)")

    print(f"\n2. Visit Check-In (Target: p95 < 300 ms):")
    print(f"   Samples: {len(checkin_latencies_ms)}")
    print(f"   Median (p50): {checkin_p50:.2f} ms")
    print(f"   p95:          {checkin_p95:.2f} ms")
    print(f"   Max:          {checkin_max:.2f} ms")
    status_checkin = "PASS" if checkin_p95 < 300 else "FAIL"
    print(f"   Result:       [{status_checkin}] (Target: < 300 ms)")
    print("=" * 60 + "\n")

    db.close()
    if status_search != "PASS" or status_checkin != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    run_benchmark()
