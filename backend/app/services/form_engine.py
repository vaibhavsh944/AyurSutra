"""Phase 4 Form Engine and Validation Service (WP4.1, WP4.2).

PRD Section 4:
- One engine serves the examination, fitness checklists, outcome scales and later forms.
- Form definitions are imported files with version, effective date, and status DRAFT, APPROVED, RETIRED.
- Field types: single_choice, multiple_choice, number, scale, boolean, text.
- Four-language translated labels: en, kn, hi, mr.
- Validation: unknown field types, missing translations, duplicate codes, broken visibility rules block import.
- Preview displays the form exactly as the doctor sees it.
- Stored answers carry the exact form version.
"""

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

from backend.app.models.clinical_depth import (
    ExamRecord,
    FormAnswer,
    FormImportLog,
    FormVersionStatus,
)
from backend.app.models.rules_forms import FormDefinition
from backend.app.models.user import AppUser
from backend.app.schemas.clinical_depth import (
    FormAnswerItem,
    FormFieldDefinition,
    FormImportRequest,
    FormImportResponse,
    FormSchemaDefinition,
)
from backend.app.services.audit import sync_log_event
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

REQUIRED_LANGUAGES = {"en", "kn", "hi", "mr"}
VALID_FIELD_TYPES = {"single_choice", "multiple_choice", "number", "scale", "boolean", "text"}


def validate_form_schema(schema_def: FormSchemaDefinition) -> list[str]:
    """Validate form schema according to PRD Section 4.1.

    Checks:
    - Unknown field types
    - Missing translations (en, kn, hi, mr) in field labels and option labels
    - Duplicate field codes
    - Broken visibility rules (referenced target must exist)
    """
    errors: list[str] = []
    seen_codes: set[str] = set()

    for idx, field in enumerate(schema_def.fields):
        # 1. Duplicate field code check
        if field.code in seen_codes:
            errors.append(f"Duplicate field code '{field.code}' at index {idx}.")
        else:
            seen_codes.add(field.code)

        # 2. Field type check
        if field.type not in VALID_FIELD_TYPES:
            errors.append(f"Unknown field type '{field.type}' for field '{field.code}'.")

        # 3. Label translations check
        missing_langs = REQUIRED_LANGUAGES - set(field.labels.keys())
        if missing_langs:
            errors.append(
                f"Field '{field.code}' is missing required translations: {sorted(missing_langs)}."
            )

        # 4. Choice options check
        if field.type in ("single_choice", "multiple_choice"):
            if not field.options:
                errors.append(f"Field '{field.code}' of type '{field.type}' must have at least one option.")
            else:
                opt_codes: set[str] = set()
                for opt in field.options:
                    opt_code = opt.get("code")
                    if not opt_code:
                        errors.append(f"Option in field '{field.code}' missing 'code'.")
                    elif opt_code in opt_codes:
                        errors.append(f"Duplicate option code '{opt_code}' in field '{field.code}'.")
                    else:
                        opt_codes.add(opt_code)

                    opt_labels = opt.get("labels", {})
                    opt_missing = REQUIRED_LANGUAGES - set(opt_labels.keys())
                    if opt_missing:
                        errors.append(
                            f"Option '{opt_code}' in field '{field.code}' missing translations: {sorted(opt_missing)}."
                        )

    # 5. Visibility rules check (referenced field must exist)
    for field in schema_def.fields:
        if field.visibility_rule:
            target_field = field.visibility_rule.get("field")
            if not target_field or target_field not in seen_codes:
                errors.append(
                    f"Field '{field.code}' has broken visibility rule referencing non-existent field '{target_field}'."
                )

    return errors


def import_form_definition(
    session: Session,
    req: FormImportRequest,
    user_id: str,
    device_id: str,
    file_name: str = "import.json",
) -> FormImportResponse:
    """Import a versioned form definition. Fails closed with validation error list on any violation."""
    errors = validate_form_schema(req.schema_definition)

    if errors:
        # Log failed import attempt
        import_log = FormImportLog(
            file_name=file_name,
            form_code=req.code,
            version_number=req.version_number,
            validation_errors=errors,
            status="REJECTED",
            imported_by=user_id,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        session.add(import_log)
        session.flush()

        return FormImportResponse(
            id=import_log.id,
            code=req.code,
            version_number=req.version_number,
            status="REJECTED",
            validation_errors=errors,
        )

    # Check for existing code + version
    existing = session.scalars(
        select(FormDefinition).where(
            FormDefinition.code == req.code,
            FormDefinition.version_number == req.version_number,
            FormDefinition.voided_at.is_(None),
        )
    ).first()

    schema_json = req.schema_definition.model_dump_json()

    if existing:
        existing.title = req.title
        existing.schema = schema_json
        existing.kind = req.kind
        existing.effective_date = req.effective_date
        existing.status = "DRAFT"
        form_def = existing
    else:
        form_def = FormDefinition(
            code=req.code,
            version_number=req.version_number,
            title=req.title,
            kind=req.kind,
            schema=schema_json,
            status="DRAFT",
            effective_date=req.effective_date,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        session.add(form_def)

    import_log = FormImportLog(
        file_name=file_name,
        form_code=req.code,
        version_number=req.version_number,
        validation_errors=[],
        status="SUCCESS",
        imported_by=user_id,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    session.add(import_log)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="form_definition",
        entity_id=str(form_def.id),
        action="FORM_IMPORTED",
        user_id=user_id,
        device_id=device_id,
        new_value={"code": req.code, "version_number": req.version_number, "title": req.title},
    )

    return FormImportResponse(
        id=form_def.id,
        code=req.code,
        version_number=req.version_number,
        status="SUCCESS",
        validation_errors=[],
    )


def approve_form_definition(
    session: Session,
    code: str,
    version_number: int,
    doctor: AppUser,
    device_id: str,
    reason: str | None = None,
) -> FormDefinition:
    """Approve a form definition. Only approved forms are visible to doctors in PRODUCTION."""
    form_def = session.scalars(
        select(FormDefinition).where(
            FormDefinition.code == code,
            FormDefinition.version_number == version_number,
            FormDefinition.voided_at.is_(None),
        )
    ).first()

    if not form_def:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FORM_NOT_FOUND", "message": f"Form {code} v{version_number} not found."},
        )

    old_status = form_def.status
    now = datetime.datetime.now(datetime.timezone.utc)
    form_def.status = "APPROVED"
    form_def.approved_by = doctor.user_id
    form_def.approved_at = now
    form_def.updated_by = doctor.user_id

    # Add audit status transition
    session.add(
        FormVersionStatus(
            form_code=code,
            version_number=version_number,
            from_status=old_status,
            to_status="APPROVED",
            changed_by=doctor.user_id,
            reason=reason or "Clinical approval",
            created_by=doctor.user_id,
            created_device=device_id,
            updated_by=doctor.user_id,
        )
    )

    sync_log_event(
        session=session,
        entity_type="form_definition",
        entity_id=str(form_def.id),
        action="FORM_APPROVED",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={"code": code, "version_number": version_number, "approved_by": doctor.user_id},
    )

    session.flush()
    return form_def


def get_active_form_definition(
    session: Session,
    code: str,
    allow_draft: bool = False,
) -> FormDefinition | None:
    """Get latest approved (or draft if allowed) form definition."""
    stmt = select(FormDefinition).where(
        FormDefinition.code == code,
        FormDefinition.voided_at.is_(None),
    )
    if not allow_draft:
        stmt = stmt.where(FormDefinition.status.in_(["APPROVED", "PUBLISHED"]))
    stmt = stmt.order_by(FormDefinition.version_number.desc())
    return session.scalars(stmt).first()


def save_form_answers(
    session: Session,
    patient_uhid: str,
    form_code: str,
    form_version: int,
    answers: list[FormAnswerItem],
    user_id: str,
    device_id: str,
    consultation_id: uuid.UUID | None = None,
    session_id: uuid.UUID | None = None,
) -> list[FormAnswer]:
    """Store form answers stamped with exact form version."""
    stored: list[FormAnswer] = []
    for item in answers:
        ans = FormAnswer(
            consultation_id=consultation_id,
            patient_uhid=patient_uhid,
            session_id=session_id,
            form_code=form_code,
            form_version=form_version,
            field_code=item.field_code,
            value_code=item.value_code,
            value_text=item.value_text,
            value_number=item.value_number,
            unit=item.unit,
            is_skipped=item.is_skipped,
            skip_reason=item.skip_reason,
            answered_by=user_id,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        session.add(ans)
        stored.append(ans)
    session.flush()
    return stored


def record_examination(
    session: Session,
    consultation_id: uuid.UUID,
    patient_uhid: str,
    form_code: str,
    form_version: int,
    answers: list[FormAnswerItem],
    doctor: AppUser,
    device_id: str,
    notes: str | None = None,
    sign: bool = False,
) -> ExamRecord:
    """Record structured Ayurvedic examination for a consultation (WP4.2).

    Validates:
    - If signing, required fields must be answered or skippable with reason.
    - Stored answers carry exact form version.
    """
    form_def = session.scalars(
        select(FormDefinition).where(
            FormDefinition.code == form_code,
            FormDefinition.version_number == form_version,
            FormDefinition.voided_at.is_(None),
        )
    ).first()

    if not form_def:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FORM_NOT_FOUND", "message": f"Form {form_code} v{form_version} not found."},
        )

    # Validate required fields if signing
    if sign:
        schema_dict = json.loads(form_def.schema)
        answered_map = {a.field_code: a for a in answers}
        for field in schema_dict.get("fields", []):
            f_code = field.get("code")
            is_required = field.get("required", False)
            is_skippable = field.get("skippable", False)

            if is_required:
                ans = answered_map.get(f_code)
                if not ans:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail={
                            "code": "REQUIRED_FIELD_MISSING",
                            "message": f"Required examination field '{f_code}' is missing.",
                        },
                    )
                if ans.is_skipped:
                    if not is_skippable or not ans.skip_reason or not ans.skip_reason.strip():
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail={
                                "code": "SKIP_REASON_REQUIRED",
                                "message": f"Field '{f_code}' cannot be skipped without a valid reason.",
                            },
                        )
                else:
                    has_val = (
                        ans.value_code is not None
                        or ans.value_text is not None
                        or ans.value_number is not None
                    )
                    if not has_val:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail={
                                "code": "REQUIRED_FIELD_EMPTY",
                                "message": f"Required field '{f_code}' must have an answer.",
                            },
                        )

    # Save answers
    save_form_answers(
        session=session,
        patient_uhid=patient_uhid,
        form_code=form_code,
        form_version=form_version,
        answers=answers,
        user_id=doctor.user_id,
        device_id=device_id,
        consultation_id=consultation_id,
    )

    now = datetime.datetime.now(datetime.timezone.utc)
    status_str = "SIGNED" if sign else "DRAFT"

    exam = ExamRecord(
        consultation_id=consultation_id,
        patient_uhid=patient_uhid,
        form_code=form_code,
        form_version=form_version,
        doctor_id=doctor.user_id,
        notes=notes,
        status=status_str,
        signed_at=now if sign else None,
        created_by=doctor.user_id,
        created_device=device_id,
        updated_by=doctor.user_id,
    )
    session.add(exam)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="exam_record",
        entity_id=str(exam.id),
        action="EXAM_RECORDED",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={
            "consultation_id": str(consultation_id),
            "form_code": form_code,
            "form_version": form_version,
            "status": status_str,
        },
    )

    return exam
