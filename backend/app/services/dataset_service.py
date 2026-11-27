"""Milestone 5A: Dataset Import, Quality Reporting, and Label Audit Service.

Implements PRD Phase 5 Sections 5.1, 5.2 & 5.3:
- Immutable dataset import with cryptographic hash and consent basis enforcement
- Complete data quality inspection (missing answers, straight-lining, duplicates, subgroups)
- Blind double-annotation agreement and Cohen's kappa calculation
"""

from __future__ import annotations

import collections
import datetime
import hashlib
import json
import uuid
from typing import Any

from backend.app.models.ai_governance import (
    DatasetRowProvenance,
    DatasetVersion,
    LabelAudit,
    QualityReport,
)
from backend.app.schemas.ai_governance import DatasetImportRequest
from backend.app.services.ai_governance_service import assert_governance_valid
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session


def import_prakriti_dataset(
    db: Session,
    request: DatasetImportRequest,
    user_id: str,
    device_id: str,
) -> tuple[DatasetVersion, QualityReport]:
    """Import an immutable dataset version with provenance and consent filtering (PRD Section 5.1)."""
    # 1. Enforce Governance Gate
    assert_governance_valid(db, "dataset:import")

    # 2. Filter rows by consent basis
    valid_rows = []
    excluded_no_consent = 0
    consent_counts: dict[str, int] = collections.defaultdict(int)

    for r in request.rows:
        if not r.consent_basis or r.consent_basis == "NO_CONSENT":
            excluded_no_consent += 1
            consent_counts["NO_CONSENT"] += 1
            continue

        consent_counts[r.consent_basis] += 1
        valid_rows.append(r)

    if not valid_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Dataset import rejected: All {len(request.rows)} rows lacked valid consent basis.",
        )

    # 3. Compute immutable SHA256 content hash
    canonical_payload = [
        {
            "research_id": r.research_id,
            "patient_pseudo_id": r.patient_pseudo_id,
            "answers": {k: v for k, v in sorted(r.answers.items())},
            "actual_dosha": r.actual_dosha,
            "consent_basis": r.consent_basis,
            "label_source": r.label_source,
        }
        for r in valid_rows
    ]
    raw_bytes = json.dumps(canonical_payload, sort_keys=True).encode("utf-8")
    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()

    # Check if duplicate hash exists
    existing = db.scalars(select(DatasetVersion).where(DatasetVersion.sha256_hash == sha256_hash)).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Dataset with identical cryptographic hash already exists (version {existing.version_number}).",
        )

    # 4. Create DatasetVersion
    manifest = {
        "imported_at": datetime.datetime.utcnow().isoformat(),
        "imported_by": user_id,
        "total_submitted": len(request.rows),
        "valid_rows_count": len(valid_rows),
        "excluded_no_consent_count": excluded_no_consent,
        "consent_distribution": dict(consent_counts),
        "is_demo": request.is_demo,
    }

    dataset_ver = DatasetVersion(
        name=request.name,
        version_number=request.version_number,
        sha256_hash=sha256_hash,
        row_count=len(valid_rows),
        consent_breakdown=dict(consent_counts),
        excluded_no_consent_count=excluded_no_consent,
        manifest=manifest,
        is_immutable=True,
        is_demo=request.is_demo,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(dataset_ver)
    db.flush()

    # 5. Insert Provenance Records
    for r in valid_rows:
        prov = DatasetRowProvenance(
            dataset_version_id=dataset_ver.id,
            research_id=r.research_id,
            patient_pseudo_id=r.patient_pseudo_id,
            source=r.source,
            collection_period=r.collection_period,
            verifier_role=r.verifier_role,
            consent_basis=r.consent_basis,
            is_valid=True,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(prov)

    # 6. Generate Data Quality Report (PRD Section 5.3)
    total_answers = len(valid_rows) * 15
    missing_answers_count = 0
    records_with_high_missing = 0
    straight_line_count = 0
    feature_tuples: list[tuple[str, ...]] = []
    label_dist: dict[str, int] = collections.defaultdict(int)
    subgroups: dict[str, dict[str, int]] = {
        "language": collections.defaultdict(int),
        "age_band": collections.defaultdict(int),
        "gender": collections.defaultdict(int),
        "who_answered": collections.defaultdict(int),
        "acute_illness": collections.defaultdict(int),
        "label_source": collections.defaultdict(int),
    }

    for r in valid_rows:
        ans = r.answers or {}
        # Count answered questions out of 15
        answered_keys = [f"q{i:03d}" for i in range(1, 16) if ans.get(f"q{i:03d}")]
        missing_here = 15 - len(answered_keys)
        missing_answers_count += missing_here
        if missing_here >= 4:
            records_with_high_missing += 1

        # Check straight-lining
        vals = [ans.get(f"q{i:03d}") for i in range(1, 16) if ans.get(f"q{i:03d}")]
        if len(vals) >= 10 and len(set(vals)) == 1:
            straight_line_count += 1

        # Check exact duplicate feature vectors
        sorted_vals = tuple(ans.get(f"q{i:03d}", "") for i in range(1, 16))
        feature_tuples.append(sorted_vals)

        # Label counts
        label_dist[r.actual_dosha] += 1

        # Subgroups
        subgroups["language"][r.language] += 1
        age = r.age or 40
        band = "<30" if age < 30 else ("30-50" if age <= 50 else ">50")
        subgroups["age_band"][band] += 1
        subgroups["gender"][r.gender or "UNKNOWN"] += 1
        subgroups["who_answered"][r.who_answered] += 1
        subgroups["acute_illness"]["YES" if r.acute_illness else "NO"] += 1
        subgroups["label_source"][r.label_source] += 1

    duplicate_count = len(feature_tuples) - len(set(feature_tuples))
    missing_rate = round(missing_answers_count / max(total_answers, 1), 4)

    quality_rep = QualityReport(
        dataset_version_id=dataset_ver.id,
        missing_answer_rate=missing_rate,
        records_with_high_missing=records_with_high_missing,
        straight_line_count=straight_line_count,
        duplicate_count=max(duplicate_count, 0),
        label_distribution=dict(label_dist),
        subgroup_distribution={k: dict(v) for k, v in subgroups.items()},
        questionnaire_versions=["v1.0"],
        signed_by_owner=False,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(quality_rep)
    db.commit()
    db.refresh(dataset_ver)
    db.refresh(quality_rep)

    return dataset_ver, quality_rep


def compute_cohens_kappa(ground_truth: list[str], auditor_labels: list[str]) -> tuple[float, float]:
    """Compute observed agreement percentage and Cohen's kappa coefficient.

    kappa = (P_o - P_e) / (1 - P_e)
    """
    n = len(ground_truth)
    if n == 0 or len(auditor_labels) != n:
        return 0.0, 0.0

    classes = sorted(list(set(ground_truth) | set(auditor_labels)))
    agree_count = sum(1 for gt, al in zip(ground_truth, auditor_labels, strict=True) if gt == al)
    p_o = agree_count / n

    gt_counts = collections.Counter(ground_truth)
    al_counts = collections.Counter(auditor_labels)

    p_e = sum((gt_counts[c] / n) * (al_counts[c] / n) for c in classes)

    if math_is_close(p_e, 1.0):
        kappa = 1.0
    else:
        kappa = (p_o - p_e) / (1.0 - p_e)

    return round(p_o * 100.0, 2), round(kappa, 4)


def math_is_close(a: float, b: float, tol: float = 1e-9) -> bool:
    return abs(a - b) < tol


def run_label_audit(
    db: Session,
    dataset_version_id: uuid.UUID,
    auditor_doctor_id: str,
    blind_labels: dict[str, str],
    ground_truth_map: dict[str, str],
    user_id: str,
    device_id: str,
) -> LabelAudit:
    """Execute blind second-annotation check and store Cohen's kappa report (PRD Section 5.3)."""
    assert_governance_valid(db, "dataset:label_audit")

    sample_keys = [k for k in blind_labels if k in ground_truth_map]
    if len(sample_keys) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Label audit sample size too small ({len(sample_keys)}). Minimum required is 10 records.",
        )

    gt_list = [ground_truth_map[k] for k in sample_keys]
    al_list = [blind_labels[k] for k in sample_keys]

    agree_pct, kappa = compute_cohens_kappa(gt_list, al_list)
    is_verified = kappa >= 0.60  # Minimum clinical substantial agreement floor

    audit = LabelAudit(
        dataset_version_id=dataset_version_id,
        sample_size=len(sample_keys),
        agreement_percent=agree_pct,
        cohens_kappa=kappa,
        auditor_doctor_id=auditor_doctor_id,
        audit_details={
            "sample_size": len(sample_keys),
            "agreement_percent": agree_pct,
            "cohens_kappa": kappa,
            "auditor_doctor_id": auditor_doctor_id,
            "is_verified": is_verified,
            "threshold_required": 0.60,
        },
        is_verified=is_verified,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(audit)
    db.commit()
    db.refresh(audit)
    return audit


def sign_quality_report(
    db: Session,
    report_id: uuid.UUID,
    user_id: str,
) -> QualityReport:
    """Sign off on data quality report by named model owner (PRD Section 5.3)."""
    rep = db.get(QualityReport, report_id)
    if not rep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quality report not found.")

    rep.signed_by_owner = True
    rep.signed_at = datetime.datetime.now(datetime.timezone.utc)
    rep.signed_by_user_id = user_id
    rep.updated_by = user_id
    db.commit()
    db.refresh(rep)
    return rep
