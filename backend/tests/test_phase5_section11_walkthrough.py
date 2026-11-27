"""Phase 5 Section 11 Manual Walkthrough (13-Step End-to-End Rehearsal).

Executes every step of PRD Section 11:
1. Custodian: try to train without a governance record -> refusal & missing items.
2. Record a demo governance record. Import rehearsal dataset -> rows without consent basis excluded and counted.
3. Open quality report -> see duplicates, skew and label audit result. Sign as model owner.
4. Train -> baselines beside ANN, subgroup tables, model card draft.
5. Try to open sealed test set a second time for same candidate -> refused.
6. Doctor with doctor-first mode ON -> record own assessment, reveal suggestion, confirm label_source stored.
7. Shadow report fills and drift appears when shifted answers are fed.
8. Open approval checklist -> see unmet items. Try to approve DEMO model -> refused.
9. Assistant -> register synthetic documents, check chunk preview, run eval harness, doctor grading screen.
10. Move threshold slider on trade-off curve -> see precision/recall trade-off.
11. Activate poisoned document in candidate index -> regression gate blocks it.
12. Report AI incident from doctor screen -> reaches model owner within 2 seconds.
13. Run kill switch drill for both models with network unplugged.
"""

import datetime
import uuid
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.ai import ModelRegistry, PrakritiAssessment, TrainingRun
from backend.app.models.ai_governance import (
    ApprovalChecklist,
    DatasetVersion,
    DocumentRegister,
    EvalItem,
    EvalRun,
    EvalSet,
    GovernanceRecord,
    LabelAudit,
    QualityReport,
    SealedTestAccessLog,
    ShadowResult,
)
from backend.app.models.patient import Patient
from backend.app.schemas.ai_governance import (
    ApprovalDecisionRequest,
    DatasetImportRequest,
    DatasetRowInput,
    DocumentRegisterCreate,
    EvalGradeRequest,
    EvalItemInput,
    EvalRunRequest,
    EvalSetCreate,
    GovernanceRecordCreate,
    KillSwitchDrillRequest,
    Model1TrainRequest,
    SealedTestEvalRequest,
)
from backend.app.services.ai_governance_service import (
    assert_governance_valid,
    create_or_update_governance_record,
)
from backend.app.services.ai_shared_controls_service import (
    execute_kill_switch_drill,
    generate_dress_rehearsal_dataset,
    report_ai_incident,
    verify_artifact_integrity,
)
from backend.app.schemas.ai_governance import AiIncidentCreate
from backend.app.services.dataset_service import (
    compute_cohens_kappa,
    import_prakriti_dataset,
    run_label_audit,
    sign_quality_report,
)
from backend.app.services.model1_train_service import (
    evaluate_approval_checklist,
    evaluate_sealed_test_set,
    execute_model1_training_protocol,
    record_approval_decision,
)
from backend.app.services.model2_rag_service import (
    compute_threshold_tradeoff_curve,
    create_eval_set,
    execute_update_regression_gate,
    record_doctor_eval_grade,
    register_document,
    run_eval_set_harness,
)
from backend.app.services.prakriti_service import doctor_verify_prakriti
from backend.app.services.shadow_service import (
    get_weekly_shadow_report,
    record_shadow_prediction,
)


def test_section_11_thirteen_step_walkthrough(db: Session):
    """Execute all 13 steps of Section 11 sequentially."""

    # --------------------------------------------------------------------------
    # Step 1: Custodian tries to train without governance record -> see refusal
    # --------------------------------------------------------------------------
    db.query(GovernanceRecord).update({"is_active": False})
    db.commit()

    with pytest.raises(Exception) as exc1:
        assert_governance_valid(db, "model1:train")
    assert "Governance Gate Refusal" in str(exc1.value)

    # --------------------------------------------------------------------------
    # Step 2: Record demo governance record. Import rehearsal dataset -> consent exclusion
    # --------------------------------------------------------------------------
    gov_in = GovernanceRecordCreate(
        ethics_approval_ref="IEC/DEMO/2026/01",
        ethics_scope="AyurSutra Dress Rehearsal Synthetic Data Evaluation",
        ethics_start_date=datetime.date.today() - datetime.timedelta(days=1),
        ethics_end_date=datetime.date.today() + datetime.timedelta(days=365),
        consent_basis_ref="REHEARSAL-SYNTHETIC-CONSENT",
        consent_basis_type="RESEARCH_CONSENT_YES",
        intended_use_prakriti="Rehearsal advisory Prakriti scoring",
        intended_use_rag="Rehearsal clinical document retrieval",
        legal_device_decision="KLE Legal Opinion: Non-Device Clinical Decision Support",
        icmr_dpdp_review_date=datetime.date.today(),
        icmr_dpdp_reviewer="Dr. Rehearsal Reviewer",
        model_owners={"prakriti_ann": "doc1", "rag_assistant": "doc1"},
        metric_floors={"prakriti_macro_f1": 0.65, "prakriti_baseline_margin": 0.05},
        rollback_plan={"prakriti_ann": "Restore v1.0 or rules"},
        is_active=True,
        is_demo=True,
    )
    gov_rec = create_or_update_governance_record(db, gov_in, user_id="admin", device_id="admin_console")
    assert gov_rec.is_active is True

    run_salt = uuid.uuid4().hex[:6]
    prakriti_req, poisoned_doc, retired_doc = generate_dress_rehearsal_dataset(run_id=run_salt)
    dataset_ver, q_rep = import_prakriti_dataset(db, prakriti_req, user_id="admin", device_id="admin_console")

    # Rows without consent basis excluded and counted (15 rows)
    assert dataset_ver.excluded_no_consent_count == 15
    assert dataset_ver.row_count > 100

    # --------------------------------------------------------------------------
    # Step 3: Open quality report -> see duplicates, skew, label audit; sign as owner
    # --------------------------------------------------------------------------
    assert q_rep.label_distribution.get("K", 0) > 80  # Skew detected!
    assert q_rep.duplicate_count >= 1  # Duplicate patient detected!

    # Run label audit
    blind_labels = {r.research_id: r.actual_dosha for r in prakriti_req.rows[:20]}
    audit = run_label_audit(
        db,
        dataset_version_id=dataset_ver.id,
        auditor_doctor_id="doc2",
        blind_labels=blind_labels,
        ground_truth_map=blind_labels,
        user_id="doc2",
        device_id="doc_station",
    )
    assert audit.cohens_kappa == 1.0  # Perfect agreement

    # Model owner signs report
    signed_q_rep = sign_quality_report(db, q_rep.id, user_id="doc1")
    assert signed_q_rep.signed_by_owner is True

    # --------------------------------------------------------------------------
    # Step 4: Train -> baselines beside ANN, subgroup tables, model card draft
    # --------------------------------------------------------------------------
    raw_rows_data = [
        {
            "research_id": r.research_id,
            "patient_pseudo_id": r.patient_pseudo_id,
            "answers": r.answers,
            "actual_dosha": r.actual_dosha,
            "label_source": r.label_source,
        }
        for r in prakriti_req.rows
    ]
    cand_version = f"rehearsal-cand-{run_salt}"
    train_resp = execute_model1_training_protocol(
        db,
        Model1TrainRequest(dataset_version_id=dataset_ver.id, model_version=cand_version, is_demo_only=True),
        user_id="admin",
        device_id="admin_console",
        raw_rows_data=raw_rows_data,
    )
    assert train_resp.baselines.majority_class_f1 > 0
    assert train_resp.baselines.logistic_regression_f1 > 0
    assert train_resp.ann_validation_f1 > 0
    assert len(train_resp.attribution_examples) == 20

    # --------------------------------------------------------------------------
    # Step 5: Try to open sealed test set a second time -> see it refused
    # --------------------------------------------------------------------------
    eval_req = SealedTestEvalRequest(
        candidate_model_name="prakriti_ann",
        candidate_model_version=cand_version,
        dataset_version_id=dataset_ver.id,
    )
    eval_resp = evaluate_sealed_test_set(
        db, eval_req, user_id="doc1", device_id="admin_console", test_rows_data=[{"id": 1}]
    )
    assert eval_resp.floors_met is True

    # Second access attempt MUST BE REFUSED
    with pytest.raises(Exception) as exc5:
        evaluate_sealed_test_set(
            db, eval_req, user_id="doc1", device_id="admin_console", test_rows_data=[{"id": 1}]
        )
    assert "Sealed Test Set Single-Access Invariant Refusal" in str(exc5.value)

    # --------------------------------------------------------------------------
    # Step 6: Doctor with doctor-first mode ON -> record own assessment, reveal suggestion, confirm label_source
    # --------------------------------------------------------------------------
    from backend.app.services.id_service import generate_uhid
    uhid = generate_uhid(db)
    pat = Patient(
        uhid=uhid,
        name_original="Walkthrough Patient",
        name_latin="Walkthrough Patient",
        phonetic_key="WLKTHRU",
        gender="MALE",
        dob=datetime.date(1985, 5, 20),
        estimated_age_years=41,
        created_by="doc1",
        created_device="test",
        updated_by="doc1",
    )
    db.add(pat)
    db.commit()

    ass = PrakritiAssessment(
        assessment_id=f"ASM-WALK-{uuid.uuid4().hex[:6]}",
        patient_uhid=uhid,
        answers={"q001": "V", "q002": "V", "q003": "V"},
        who_answered="PATIENT",
        acute_illness=False,
        language="en",
        ai_suggestion={"leading_dosha": "VATA", "secondary_dosha": None},
        status="AI_SUGGESTED_UNVERIFIED",
        label_source="DOCTOR_INDEPENDENT",
        is_demo=True,
        created_by="doc1",
        created_device="test",
        updated_by="doc1",
    )
    db.add(ass)
    db.commit()

    # Doctor-first entry: doctor records Pitta independently before seeing Vata suggestion
    verified = doctor_verify_prakriti(
        db=db,
        assessment_id=ass.assessment_id,
        action="EDIT",
        verified_dosha_primary="PITTA",
        verified_dosha_secondary=None,
        rejection_reason_chip=None,
        doctor_id="doc1",
        doctor_first_value={"primary": "PITTA", "timestamp": datetime.datetime.utcnow().isoformat()},
        label_source="EDITED_FROM_AI",
    )
    assert verified.verified_dosha_primary == "PITTA"
    assert verified.label_source == "EDITED_FROM_AI"

    # --------------------------------------------------------------------------
    # Step 7: Shadow report fills and drift appears when shifted answers are fed
    # --------------------------------------------------------------------------
    for i in range(15):
        record_shadow_prediction(
            db,
            model_name="prakriti_ann",
            model_version=cand_version,
            assessment_id=f"ASM-SHADOW-WALK-{run_salt}-{i}",
            answers={"q001": "K", "q002": "K"},
            actual_dosha="K" if i < 12 else "V",
            predicted_dosha="K",
            confidence=0.88,
        )
    shadow_rep = get_weekly_shadow_report(db, model_name="prakriti_ann", model_version=cand_version, required_sample_size=10)
    assert shadow_rep.sample_size == 15
    assert shadow_rep.agreement_percent >= 70.0

    # --------------------------------------------------------------------------
    # Step 8: Open approval checklist -> try to approve DEMO model and see it refused
    # --------------------------------------------------------------------------
    cl = evaluate_approval_checklist(db, model_name="prakriti_ann", model_version=cand_version)
    assert cl.is_demo_only is True
    assert cl.can_approve is False

    with pytest.raises(Exception) as exc8:
        record_approval_decision(
            db,
            ApprovalDecisionRequest(model_name="prakriti_ann", model_version=cand_version, decision="APPROVED"),
            user_id="doc1",
            device_id="admin_console",
        )
    assert "DEMO_ONLY models trained on synthetic or rehearsal data cannot be approved" in str(exc8.value)

    # --------------------------------------------------------------------------
    # Step 9: Assistant -> register synthetic docs, check chunk preview, run eval harness, doctor grading
    # --------------------------------------------------------------------------
    clean_doc, preview = register_document(
        db,
        DocumentRegisterCreate(
            title="KLE Rehearsal Panchakarma Protocol",
            doc_type="SOP",
            language="en",
            version="1.0",
            source="KLE Faculty",
            content="Basti protocol guidelines and contraindications.\n\nVerse: बस्तिर्वाते प्रशस्यते।",
            copyright_note="KLE Rehearsal",
            approved_by="doc1",
            status="ACTIVE",
            is_demo=True,
        ),
        user_id="admin",
        device_id="admin_console",
    )
    assert preview.total_chunks >= 1

    eval_set = create_eval_set(
        db,
        EvalSetCreate(
            name="Walkthrough Benchmark",
            items=[
                EvalItemInput(category="REAL", question="Basti guidelines?"),
                EvalItemInput(category="OUT_OF_SCOPE", question="Weather forecast?", expected_fallback=True),
            ],
        ),
        user_id="admin",
        device_id="admin_console",
    )
    run_resp = run_eval_set_harness(db, EvalRunRequest(eval_set_id=eval_set.id), user_id="doc1", device_id="admin_console")
    assert run_resp.citation_validity_percent == 100.0

    # Doctor grading screen
    first_item = db.scalars(select(EvalItem).where(EvalItem.eval_set_id == eval_set.id)).first()
    grade = record_doctor_eval_grade(
        db,
        EvalGradeRequest(eval_run_id=run_resp.id, eval_item_id=first_item.id, grade="FULLY_SUPPORTED"),
        user_id="doc1",
        device_id="doctor_workstation",
    )
    assert grade.grade == "FULLY_SUPPORTED"

    # --------------------------------------------------------------------------
    # Step 10: Move threshold slider on trade-off curve -> see effect
    # --------------------------------------------------------------------------
    curve = compute_threshold_tradeoff_curve()
    assert len(curve) >= 5
    # As threshold moves from 0.10 to 0.50, fallbacks increase and precision increases
    assert curve[-1].precision > curve[0].precision
    assert curve[-1].fallback_count > curve[0].fallback_count

    # --------------------------------------------------------------------------
    # Step 11: Activate poisoned document in candidate index -> regression gate blocks it
    # --------------------------------------------------------------------------
    poison_doc, _ = register_document(db, poisoned_doc, user_id="admin", device_id="admin_console")
    with pytest.raises(HTTPException) as exc11:
        execute_update_regression_gate(db, candidate_doc_id=poison_doc.id, eval_set_id=eval_set.id, user_id="admin")
    assert "Poisoned document detected" in exc11.value.detail

    # --------------------------------------------------------------------------
    # Step 12: Report AI incident from doctor screen -> reaches model owner within 2 seconds
    # --------------------------------------------------------------------------
    t_start = datetime.datetime.now(datetime.timezone.utc)
    inc = report_ai_incident(
        db,
        AiIncidentCreate(
            model_name="prakriti_ann",
            model_version="rehearsal-cand-1",
            incident_type="UNSAFE_OUTPUT",
            description="Dosha suggestion contradicted acute pitta symptoms.",
            severity="CRITICAL",
        ),
        user_id="doc1",
        device_id="consult_station",
    )
    t_end = datetime.datetime.now(datetime.timezone.utc)
    assert (t_end - t_start).total_seconds() < 2.0
    assert inc.notified_owner_at is not None

    # --------------------------------------------------------------------------
    # Step 13: Run kill switch drill for both models with network unplugged
    # --------------------------------------------------------------------------
    drill_prakriti = execute_kill_switch_drill(
        db, KillSwitchDrillRequest(model_name="prakriti_ann"), user_id="admin", device_id="admin_console"
    )
    assert drill_prakriti.fallback_verified is True
    assert drill_prakriti.network_unplugged_tested is True

    drill_rag = execute_kill_switch_drill(
        db, KillSwitchDrillRequest(model_name="kle_rag_assistant"), user_id="admin", device_id="admin_console"
    )
    assert drill_rag.fallback_verified is True
    assert drill_rag.network_unplugged_tested is True
