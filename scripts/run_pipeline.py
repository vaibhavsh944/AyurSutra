#!/usr/bin/env python3
"""AyurSutra Automated Quality & Verification Pipeline.

Continuous checks covering: lint, format, type-check, tests, and hash-chain verification across all services.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

# Detect python executable in venv if available
VENV_PYTHON = (
    ROOT_DIR
    / ".venv"
    / ("Scripts" if os.name == "nt" else "bin")
    / ("python.exe" if os.name == "nt" else "python")
)
PYTHON_EXEC = str(VENV_PYTHON) if VENV_PYTHON.exists() else sys.executable

CYAN = "\033[96m"
GREEN = "\033[92m"
RED = "\033[91m"
BOLD = "\033[1m"
RESET = "\033[0m"


def print_step(name: str) -> None:
    print(f"\n{BOLD}{CYAN}=== [STEP] {name} ==={RESET}")


def run_command(cmd: list[str], cwd: Path) -> None:
    display_cmd = " ".join(cmd)
    print(f"Running: {display_cmd} (in {cwd.name}/)")
    start_time = time.time()
    res = subprocess.run(cmd, cwd=cwd)
    duration = time.time() - start_time
    if res.returncode != 0:
        print(f"{BOLD}{RED}FAILED (exit {res.returncode}) in {duration:.2f}s: {display_cmd}{RESET}")
        sys.exit(res.returncode)
    print(f"{GREEN}PASSED in {duration:.2f}s{RESET}")


def main() -> None:
    print(f"{BOLD}Starting AyurSutra Verification Pipeline...{RESET}")
    start_all = time.time()

    # 1. Python Linting & Formatting (Backend, AI Service, Scripts)
    print_step("Python Linting (Ruff)")
    run_command(
        [PYTHON_EXEC, "-m", "ruff", "check", "backend", "ai_service", "scripts"], cwd=ROOT_DIR
    )

    print_step("Python Formatting Check (Ruff)")
    run_command(
        [PYTHON_EXEC, "-m", "ruff", "format", "--check", "backend", "ai_service", "scripts"],
        cwd=ROOT_DIR,
    )

    # 2. Python Type Checking (Backend, AI Service, Scripts)
    print_step("Python Static Type Check (MyPy)")
    run_command(
        [PYTHON_EXEC, "-m", "mypy", "--explicit-package-bases", "backend", "ai_service", "scripts"],
        cwd=ROOT_DIR,
    )

    # 3. Python Automated Unit & Database Tests (Pytest)
    print_step("Python Automated Tests (Pytest)")
    run_command([PYTHON_EXEC, "-m", "pytest"], cwd=ROOT_DIR)

    # 4. Audit Log Hash Chain Verification (P0-LOG-5)
    print_step("Audit Log Hash Chain Verification")
    run_command([PYTHON_EXEC, "scripts/verify_chain.py"], cwd=ROOT_DIR)

    # 5. Frontend Linting (ESLint)
    frontend_dir = ROOT_DIR / "frontend"
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"

    print_step("Frontend Linting (ESLint)")
    run_command([npm_cmd, "run", "lint"], cwd=frontend_dir)

    # 6. Frontend Type Checking (TypeScript)
    print_step("Frontend Type Checking (tsc)")
    run_command([npm_cmd, "run", "type-check"], cwd=frontend_dir)

    # 7. Frontend Unit Tests (Vitest)
    print_step("Frontend Unit Tests (Vitest)")
    run_command([npm_cmd, "run", "test"], cwd=frontend_dir)

    total_time = time.time() - start_all
    print(f"\n{BOLD}{GREEN}ALL PIPELINE CHECKS PASSED in {total_time:.2f}s! [Green Gate]{RESET}\n")


if __name__ == "__main__":
    main()
