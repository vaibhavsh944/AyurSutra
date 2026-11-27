"""Test Suite for Phase 2 Demo Mode, Production Guard, Seed, and Reset (WP2.1).

PRD Phase 2 Section 3 & Section 15:
- Setting app_mode is DEMO or PRODUCTION.
- Seed creates 5 demo logins, procedures, checklists, vital limits, formulary, diagnoses with is_demo=True.
- Production guard refuses PRODUCTION mode while is_demo rows exist, TEST ONLY consents exist, or fail-closed settings are unset.
- Reset wipes all demo rows cleanly.
"""

from backend.app.core.security import hash_pin
from backend.app.models.clinical import Diagnosis, Medicine
from backend.app.models.procedure import FitnessChecklistItem, Procedure
from backend.app.models.setting import Setting
from backend.app.models.user import AppUser
from backend.app.services.demo_service import (
    get_app_mode,
    reset_phase2_demo_data,
    seed_phase2_demo_data,
    set_app_mode,
    verify_production_readiness,
)
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_seed_demo_data_and_verify_is_demo_flag(db: Session) -> None:
    """PRD Section 3: Verify seed creates demo items with is_demo=True."""
    reset_phase2_demo_data(db, user_id="test_runner")
    stats = seed_phase2_demo_data(db, user_id="test_runner")
    assert stats["procedures"] >= 5
    assert stats["medicines"] >= 5
    assert stats["diagnoses"] >= 5
    assert stats["fitness_checklist_items"] >= 5

    # Verify every procedure has is_demo=True
    procs = db.scalars(select(Procedure).where(Procedure.code.in_(["VAMANA", "VIRECHANA", "BASTI"]))).all()
    assert len(procs) == 3
    for p in procs:
        assert p.is_demo is True
        assert p.room_type_needed is not None
        assert p.standard_duration_minutes is not None
        assert p.allowed_time_window_start is not None

    # Verify formulary medicines have allergen tags and is_demo=True
    maha = db.scalars(select(Medicine).where(Medicine.code == "MAHANARAYANA_TAILA")).first()
    assert maha is not None
    assert maha.is_demo is True
    assert "SESAME" in maha.allergen_codes

    # Verify 5 demo logins exist
    users = db.scalars(select(AppUser).where(AppUser.user_id.in_(["doc_faculty", "doc_pg", "sup_floor", "therapist_1", "rec_front"]))).all()
    assert len(users) == 5


def test_production_guard_refuses_when_demo_rows_active(db: Session) -> None:
    """PRD Section 3 & 15: Production guard blocks when demo rows exist or fail-closed unset."""
    seed_phase2_demo_data(db, user_id="test_runner")

    readiness = verify_production_readiness(db)
    assert readiness["is_ready"] is False
    assert len(readiness["blockers"]) >= 1
    assert any("demo data" in b.lower() for b in readiness["blockers"])

    # Attempting to set PRODUCTION mode must raise ValueError
    with pytest.raises(ValueError) as exc:
        set_app_mode(db, "PRODUCTION", user_id="admin_user")
    assert "PRODUCTION mode refused by guard" in str(exc.value)


def test_reset_demo_data_wipes_all_demo_rows(db: Session) -> None:
    """PRD Section 3: Reset command wipes demo data."""
    seed_phase2_demo_data(db, user_id="test_runner")

    deleted_count = reset_phase2_demo_data(db, user_id="test_runner")
    assert deleted_count >= 20

    # Verify no demo procedures remain
    demo_procs = db.scalars(select(Procedure).where(Procedure.is_demo.is_(True))).all()
    assert len(demo_procs) == 0

    # Verify no demo medicines remain
    demo_meds = db.scalars(select(Medicine).where(Medicine.is_demo.is_(True))).all()
    assert len(demo_meds) == 0


def test_fail_closed_missing_vital_limits_blocks_guard(db: Session) -> None:
    """PRD Section 3: If vital limits setting is missing, production guard blocks."""
    reset_phase2_demo_data(db, user_id="test_runner")

    # Delete vital_limits.vamana
    st = db.scalars(select(Setting).where(Setting.key == "vital_limits.vamana")).first()
    if st:
        db.delete(st)
        db.commit()

    readiness = verify_production_readiness(db)
    assert readiness["is_ready"] is False
    assert any("vital_limits.vamana" in b for b in readiness["blockers"])
