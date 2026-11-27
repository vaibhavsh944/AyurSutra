"""Rule Library, Import with Test Cases, Test Bench, and Contraindication Overrides (WP4.12, WP4.13).

PRD Phase 4 Section 9 & Section 13:
- All clinical content is a versioned, approved file (RuleSet & RuleVersion).
- A rule version must be imported with at least three test cases (inputs and expected PASS/WARN/STOP).
- A rule version without 3 passing test cases cannot be approved (Fail closed).
- Test bench lets doctors test sample inputs without touching any patient record.
- Compare versions provides side-by-side diff.
- Retiring a version affects only new decisions; stored decisions retain original version.
- Contraindications: ABSOLUTE requires a second approver on override; RELATIVE requires single approver.
- Monthly override review report shows how often rules fired and were overridden.
"""

from __future__ import annotations

import datetime
import json
import re
import uuid
from typing import Any

from backend.app.models.clinical_depth import (
    RuleOverrideLog,
    RuleTestCase,
    RuleTestRun,
)
from backend.app.models.rules_forms import RuleSet, RuleVersion
from backend.app.models.user import AppUser
from backend.app.schemas.clinical_depth import (
    RuleImportRequest,
    RuleTestBenchResponse,
    RuleTestCaseItem,
)
from backend.app.services.sync_service import sync_log_event
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def evaluate_rule_condition(
    logic: dict[str, Any],
    input_data: dict[str, Any],
) -> tuple[str, str | None, dict[str, Any]]:
    """Evaluate a single rule logic against an input dictionary. Returns (outcome, fired_condition, details)."""
    cond = logic.get("condition")
    action = logic.get("action", "STOP")

    if not cond:
        return "PASS", None, {"note": "No condition specified."}

    # Support simple comparison expressions like "bp_systolic >= 160", "spo2 < 94"
    match = re.match(r"^\s*([a-zA-Z0-9_]+)\s*(>=|<=|>|<|==|!=)\s*([0-9.]+)\s*$", str(cond))
    if match:
        field, op, threshold_str = match.groups()
        threshold = float(threshold_str)
        val = input_data.get(field)
        if val is not None:
            try:
                num_val = float(val)
                fired = False
                if op == ">=" and num_val >= threshold:
                    fired = True
                elif op == "<=" and num_val <= threshold:
                    fired = True
                elif op == ">" and num_val > threshold:
                    fired = True
                elif op == "<" and num_val < threshold:
                    fired = True
                elif op == "==" and num_val == threshold:
                    fired = True
                elif op == "!=" and num_val != threshold:
                    fired = True

                if fired:
                    return action, str(cond), {"input_value": num_val, "threshold": threshold, "field": field}
            except (ValueError, TypeError):
                pass

    return "PASS", None, {"evaluated_condition": cond}


def import_rule_version(
    session: Session,
    payload: RuleImportRequest,
    user: AppUser,
    device_id: str,
) -> RuleVersion:
    """Import a new rule set version with mandatory minimum 3 passing test cases."""
    rule_code = payload.code or payload.rule_set_code
    if not rule_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "RULE_CODE_REQUIRED", "message": "Rule code is required."},
        )

    # 1. Enforce minimum 3 test cases
    if len(payload.test_cases) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MINIMUM_THREE_TESTS_REQUIRED",
                "message": f"A rule version must be imported with at least 3 test cases. Provided: {len(payload.test_cases)}.",
            },
        )

    # 2. Find or create parent RuleSet
    rule_set = session.scalars(select(RuleSet).where(RuleSet.code == rule_code)).first()
    if not rule_set:
        rule_set = RuleSet(
            code=rule_code,
            name=payload.title or rule_code,
            description="Clinical and operational rule set",
            created_by=user.user_id,
            created_device=device_id,
            updated_by=user.user_id,
        )
        session.add(rule_set)
        session.flush()

    logic = payload.rule_logic or payload.definition or {}
    logic_str = json.dumps(logic)

    # 3. Create RuleVersion in DRAFT
    existing_ver = session.scalars(
        select(RuleVersion).where(
            RuleVersion.rule_set_id == rule_set.id,
            RuleVersion.version_number == payload.version_number,
        )
    ).first()

    if existing_ver:
        rule_ver = existing_ver
        rule_ver.definition = logic_str
        rule_ver.status = "DRAFT"
    else:
        rule_ver = RuleVersion(
            rule_set_id=rule_set.id,
            version_number=payload.version_number,
            definition=logic_str,
            status="DRAFT",
            created_by=user.user_id,
            created_device=device_id,
            updated_by=user.user_id,
        )
        session.add(rule_ver)
        session.flush()

    # 4. Save and execute test cases
    test_results = []
    failed_tests = []
    passed_count = 0
    failed_count = 0

    for tc in payload.test_cases:
        t_name = tc.test_name if isinstance(tc, RuleTestCaseItem) else tc.get("test_name", "Test")
        t_input = tc.input_data if isinstance(tc, RuleTestCaseItem) else tc.get("input_data", {})
        t_expected = tc.expected_outcome if isinstance(tc, RuleTestCaseItem) else tc.get("expected_outcome", "PASS")
        t_desc = tc.description if isinstance(tc, RuleTestCaseItem) else tc.get("description")

        test_case = RuleTestCase(
            rule_version_id=rule_ver.id,
            test_name=t_name,
            input_data=t_input,
            expected_outcome=t_expected,
            description=t_desc,
            is_demo=False,
            created_by=user.user_id,
            created_device=device_id,
            updated_by=user.user_id,
        )
        session.add(test_case)

        actual_outcome, fired, _ = evaluate_rule_condition(logic, t_input)
        has_passed = (actual_outcome == t_expected)

        if has_passed:
            passed_count += 1
        else:
            failed_count += 1
            failed_tests.append(f"{t_name} (actual '{actual_outcome}' != expected '{t_expected}')")

        test_results.append({
            "test_name": t_name,
            "expected": t_expected,
            "actual": actual_outcome,
            "passed": has_passed,
        })

    # Record test run
    test_run = RuleTestRun(
        rule_version_id=rule_ver.id,
        passed_count=passed_count,
        failed_count=failed_count,
        results=test_results,
        is_demo=False,
        created_by=user.user_id,
        created_device=device_id,
        updated_by=user.user_id,
    )
    session.add(test_run)

    if failed_tests:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "RULE_TESTS_FAILED",
                "message": f"Rule import test cases failed: {'; '.join(failed_tests)}",
                "failures": failed_tests,
            },
        )

    session.flush()

    sync_log_event(
        session=session,
        entity_type="RULE_VERSION",
        entity_id=rule_ver.id,
        action="IMPORT",
        user_id=user.user_id,
        device_id=device_id,
        new_value={"rule_code": rule_code, "version": payload.version_number, "tests_passed": passed_count},
    )
    session.commit()
    return rule_ver


def approve_rule_version(
    session: Session,
    rule_version_id: uuid.UUID,
    doctor: AppUser,
    device_id: str,
) -> RuleVersion:
    """Doctor in the approval group approves a tested rule version."""
    rv = session.get(RuleVersion, rule_version_id)
    if not rv:
        raise HTTPException(status_code=404, detail="Rule version not found.")

    # Check test run results
    latest_run = session.scalars(
        select(RuleTestRun)
        .where(RuleTestRun.rule_version_id == rule_version_id)
        .order_by(RuleTestRun.created_at.desc())
    ).first()

    if not latest_run or latest_run.failed_count > 0 or latest_run.passed_count < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "UNTESTED_RULE", "message": "Rule must have at least 3 passing test cases before approval."},
        )

    rv.status = "APPROVED"
    rv.approved_by = doctor.user_id
    rv.approved_at = datetime.datetime.now(datetime.timezone.utc)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="RULE_VERSION",
        entity_id=rv.id,
        action="APPROVE",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={"version_id": str(rv.id), "approved_by": doctor.user_id},
    )
    session.commit()
    return rv


def retire_rule_version(
    session: Session,
    rule_version_id: uuid.UUID,
    user: AppUser,
    device_id: str,
) -> RuleVersion:
    """Retire an older rule version; existing stored decisions retain original version."""
    rv = session.get(RuleVersion, rule_version_id)
    if not rv:
        raise HTTPException(status_code=404, detail="Rule version not found.")

    rv.status = "RETIRED"
    session.flush()

    sync_log_event(
        session=session,
        entity_type="RULE_VERSION",
        entity_id=rv.id,
        action="RETIRE",
        user_id=user.user_id,
        device_id=device_id,
        new_value={"version_id": str(rv.id)},
    )
    session.commit()
    return rv


def execute_rule_test_bench(
    session: Session,
    rule_code: str,
    version_number: int,
    sample_input: dict[str, Any],
) -> RuleTestBenchResponse:
    """Test bench allowing doctor to simulate inputs without touching patient records."""
    rule_set = session.scalars(select(RuleSet).where(RuleSet.code == rule_code)).first()
    if not rule_set:
        raise HTTPException(status_code=404, detail=f"Rule set '{rule_code}' not found.")

    rv = session.scalars(
        select(RuleVersion).where(
            RuleVersion.rule_set_id == rule_set.id,
            RuleVersion.version_number == version_number,
        )
    ).first()
    if not rv:
        raise HTTPException(status_code=404, detail=f"Rule version {version_number} not found.")

    try:
        logic = json.loads(rv.definition)
    except Exception:
        logic = {}

    outcome, fired_cond, details = evaluate_rule_condition(logic, sample_input)
    return RuleTestBenchResponse(outcome=outcome, fired_condition=fired_cond, details=details)


def compare_rule_versions(
    session: Session,
    rule_code: str,
    version_a: int,
    version_b: int,
) -> dict[str, Any]:
    """Side-by-side comparison of two rule versions."""
    rule_set = session.scalars(select(RuleSet).where(RuleSet.code == rule_code)).first()
    if not rule_set:
        raise HTTPException(status_code=404, detail=f"Rule set '{rule_code}' not found.")

    rv_a = session.scalars(
        select(RuleVersion).where(
            RuleVersion.rule_set_id == rule_set.id,
            RuleVersion.version_number == version_a,
        )
    ).first()
    rv_b = session.scalars(
        select(RuleVersion).where(
            RuleVersion.rule_set_id == rule_set.id,
            RuleVersion.version_number == version_b,
        )
    ).first()

    if not rv_a or not rv_b:
        raise HTTPException(status_code=404, detail="One or both rule versions not found.")

    return {
        "rule_code": rule_code,
        "has_changes": (rv_a.definition != rv_b.definition or rv_a.status != rv_b.status),
        "version_a": {
            "version_number": rv_a.version_number,
            "status": rv_a.status,
            "definition": rv_a.definition,
            "approved_by": rv_a.approved_by,
        },
        "version_b": {
            "version_number": rv_b.version_number,
            "status": rv_b.status,
            "definition": rv_b.definition,
            "approved_by": rv_b.approved_by,
        },
    }


def record_rule_override(
    session: Session,
    rule_code: str,
    rule_version: int,
    patient_uhid: str | None,
    contraindication_type: str,
    justification: str,
    approver_1: AppUser,
    approver_2: AppUser | None,
    device_id: str,
    consultation_id: uuid.UUID | None = None,
    session_id: uuid.UUID | None = None,
) -> RuleOverrideLog:
    """Override a clinical contraindication. Absolute ones require a second approver."""
    if contraindication_type == "ABSOLUTE" and approver_2 is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "SECOND_APPROVER_REQUIRED",
                "message": "Absolute contraindication override requires a second faculty approver.",
            },
        )

    log = RuleOverrideLog(
        rule_code=rule_code,
        patient_uhid=patient_uhid,
        consultation_id=consultation_id,
        session_id=session_id,
        contraindication_type=contraindication_type,
        doctor_id=approver_1.user_id,
        second_approver_id=approver_2.user_id if approver_2 else None,
        override_reason=justification,
        is_demo=False,
        created_by=approver_1.user_id,
        created_device=device_id,
        updated_by=approver_1.user_id,
    )
    session.add(log)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="RULE_OVERRIDE",
        entity_id=log.id,
        action="OVERRIDE",
        user_id=approver_1.user_id,
        device_id=device_id,
        new_value={
            "rule_code": rule_code,
            "type": contraindication_type,
            "approver_1": approver_1.user_id,
            "approver_2": approver_2.user_id if approver_2 else None,
        },
    )
    session.commit()
    return log


def get_rule_override_summary_report(
    session: Session,
    rule_code: str | None = None,
    month: str | None = None,
) -> dict[str, Any]:
    """Monthly override review report per rule for clinical audit."""
    query = select(RuleOverrideLog)
    if rule_code:
        query = query.where(RuleOverrideLog.rule_code == rule_code)

    logs = session.scalars(query.order_by(RuleOverrideLog.overridden_at.desc())).all()

    counts_by_type = {
        "ABSOLUTE": sum(1 for o in logs if o.contraindication_type == "ABSOLUTE"),
        "RELATIVE": sum(1 for o in logs if o.contraindication_type == "RELATIVE"),
    }

    recent = [{
        "id": str(o.id),
        "rule_code": o.rule_code,
        "patient_uhid": o.patient_uhid,
        "contraindication_type": o.contraindication_type,
        "override_reason": o.override_reason,
        "approver_1_id": o.doctor_id,
        "approver_2_id": o.second_approver_id,
        "overridden_at": o.overridden_at.isoformat() if o.overridden_at else None,
    } for o in logs]

    return {
        "total_overrides": len(logs),
        "counts_by_type": counts_by_type,
        "recent_overrides": recent,
    }
