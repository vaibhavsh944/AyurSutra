#!/usr/bin/env python3
"""Live Endpoints Smoke Verification Script for AyurSutra.

Tests live HTTP endpoints for Backend, AI Service, and Frontend.
"""

import json
import urllib.error
import urllib.request
from typing import Any

BACKEND_URL = "http://127.0.0.1:4100"
AI_SERVICE_URL = "http://127.0.0.1:8100"
FRONTEND_URL = "http://127.0.0.1:5179"


def test_endpoint(
    name: str,
    url: str,
    expected_status: int = 200,
    method: str = "GET",
    data: dict[str, Any] | None = None,
) -> bool:
    try:
        req = urllib.request.Request(url, method=method)
        req.add_header("User-Agent", "AyurSutra-SmokeTest/1.0")
        body: bytes | None = None
        if data is not None:
            req.add_header("Content-Type", "application/json")
            body = json.dumps(data).encode("utf-8")

        with urllib.request.urlopen(req, data=body, timeout=5) as response:
            status = response.status
            print(f"[PASS] {name} ({url}) returned HTTP {status}")
            return bool(status == expected_status)
    except urllib.error.HTTPError as e:
        if e.code == expected_status:
            print(f"[PASS] {name} ({url}) returned expected HTTP {e.code}")
            return True
        print(f"[FAIL] {name} ({url}) returned HTTP {e.code}, expected {expected_status}")
        return False
    except Exception as e:
        print(f"[FAIL] {name} ({url}) error: {e}")
        return False


def main() -> None:
    print("Testing AyurSutra Live Endpoints...")
    results: list[bool] = []

    # 1. Backend root health
    results.append(test_endpoint("Backend /health", f"{BACKEND_URL}/health"))

    # 2. Backend API v1 health
    results.append(test_endpoint("Backend /api/v1/health", f"{BACKEND_URL}/api/v1/health"))

    # 3. AI Service /health
    results.append(test_endpoint("AI Service /health", f"{AI_SERVICE_URL}/health"))

    # 4. AI Service /models
    results.append(test_endpoint("AI Service /models", f"{AI_SERVICE_URL}/models"))

    # 5. AI Service predict stub (Expect 503 MODEL_NOT_LOADED)
    results.append(
        test_endpoint(
            "AI Service /predict stub",
            f"{AI_SERVICE_URL}/predict",
            503,
            method="POST",
            data={"model_name": "prakriti_ann", "inputs": {}},
        )
    )

    # 6. Frontend root
    results.append(test_endpoint("Frontend Web UI", f"{FRONTEND_URL}/"))

    if all(results):
        print("\nALL ENDPOINT CHECKS PASSED!")
    else:
        print("\nSOME CHECKS FAILED!")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
