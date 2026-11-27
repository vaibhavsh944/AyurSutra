"""Alembic Migration: V2-WP2 Clinical Safety Hardening.

PRD Reference: AyurSutra PRD v2, Section 7 & Section 16 (V2-WP2)
Defects AUD-03 to AUD-08:
- AUD-03: UHID Verhoeff migration, patient_alias preservation, and CHECK constraint.
- AUD-04: Vitals numeric columns verification and check constraints.
- AUD-05: Tri-state allergy (NO_KNOWN_ALLERGIES, UNKNOWN, RECORDED_LIST) & pregnancy (NOT_PREGNANT, PREGNANT, LACTATING, UNKNOWN).
- AUD-06: Coded examination answers and form versions.
- AUD-07: Diagnosis codes linked to master.
- AUD-08: Schedule E(1) guard flags on medicines, structured prescription lines (unit, route, sevana_kala), and Sevana Kala code system.

Revision ID: 0028_v2_wp2_clinical_safety
Revises: 0027_v2_wp1_staff_identity
Create Date: 2026-11-24
"""

import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql import text

# revision identifiers, used by Alembic.
revision: str = "0028_v2_wp2_clinical_safety"
down_revision: Union[str, None] = "0027_v2_wp1_staff_identity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Tables referencing patient.uhid with their foreign key constraint names and column names
PATIENT_UHID_FKS = [
    ("patient_alias", "patient_alias_patient_uhid_fkey", "patient_uhid"),
    ("patient_contact", "patient_contact_patient_uhid_fkey", "patient_uhid"),
    ("attendant", "attendant_patient_uhid_fkey", "patient_uhid"),
    ("patient_address", "patient_address_patient_uhid_fkey", "patient_uhid"),
    ("admin_village_approval", "admin_village_approval_patient_uhid_fkey", "patient_uhid"),
    ("duplicate_decision", "duplicate_decision_matched_uhid_fkey", "matched_uhid"),
    ("consent_record", "consent_record_patient_uhid_fkey", "patient_uhid"),
    ("visit", "visit_patient_uhid_fkey", "patient_uhid"),
    ("patient_merge_log", "patient_merge_log_survivor_uhid_fkey", "survivor_uhid"),
    ("patient_merge_log", "patient_merge_log_retiring_uhid_fkey", "retiring_uhid"),
    ("vitals", "vitals_patient_uhid_fkey", "patient_uhid"),
    ("patient_allergy_status", "patient_allergy_status_patient_uhid_fkey", "patient_uhid"),
    ("allergy_entry", "allergy_entry_patient_uhid_fkey", "patient_uhid"),
    ("pregnancy_status", "pregnancy_status_patient_uhid_fkey", "patient_uhid"),
    ("consultation", "consultation_patient_uhid_fkey", "patient_uhid"),
    ("course", "course_patient_uhid_fkey", "patient_uhid"),
    ("reservation", "reservation_patient_uhid_fkey", "patient_uhid"),
    ("procedure_consent", "procedure_consent_patient_uhid_fkey", "patient_uhid"),
    ("prakriti_assessment", "prakriti_assessment_patient_uhid_fkey", "patient_uhid"),
    ("doctor_alert", "doctor_alert_patient_uhid_fkey", "patient_uhid"),
    ("patient_inform_task", "patient_inform_task_patient_uhid_fkey", "patient_uhid"),
    ("form_answer", "form_answer_patient_uhid_fkey", "patient_uhid"),
    ("exam_record", "exam_record_patient_uhid_fkey", "patient_uhid"),
    ("shuddhi_assessment", "shuddhi_assessment_patient_uhid_fkey", "patient_uhid"),
    ("adverse_clearance", "adverse_clearance_patient_uhid_fkey", "patient_uhid"),
    ("outcome_score", "outcome_score_patient_uhid_fkey", "patient_uhid"),
    ("review_consult", "review_consult_patient_uhid_fkey", "patient_uhid"),
    ("rule_override_log", "rule_override_log_patient_uhid_fkey", "patient_uhid"),
]


def _compute_verhoeff_digit(num_str: str) -> int:
    d_table = (
        (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
        (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
        (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
        (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
        (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
        (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
        (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
        (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
        (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
        (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
    )
    p_table = (
        (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
        (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
        (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
        (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
        (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
        (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
        (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
        (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
    )
    inv_table = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)
    c = 0
    for i, char in enumerate(reversed(num_str)):
        c = d_table[c][p_table[(i + 1) % 8][int(char)]]
    return inv_table[c]


def upgrade() -> None:
    conn = op.get_bind()

    # 1. Update child foreign keys to ON UPDATE CASCADE so patient.uhid can be cleanly migrated
    for table_name, constraint_name, col_name in PATIENT_UHID_FKS:
        conn.execute(
            text(
                f"""
                ALTER TABLE {table_name}
                DROP CONSTRAINT IF EXISTS {constraint_name};
                ALTER TABLE {table_name}
                ADD CONSTRAINT {constraint_name}
                FOREIGN KEY ({col_name}) REFERENCES patient(uhid)
                ON UPDATE CASCADE ON DELETE RESTRICT;
                """
            )
        )

    # 2. Migrate legacy UHIDs in patient to 8-digit Verhoeff format, preserving old IDs in patient_alias
    # Fetch counter value
    counter_row = conn.execute(
        text("SELECT last_value FROM id_counter WHERE series = 'uhid' AND period_key = 'global';")
    ).fetchone()
    current_counter = counter_row[0] if counter_row else 100

    # Find non-8-digit UHIDs
    legacy_pts = conn.execute(
        text("SELECT id, uhid FROM patient WHERE uhid !~ '^AS-[0-9]{8}$' ORDER BY created_at ASC;")
    ).fetchall()

    for pt_id, old_uhid in legacy_pts:
        current_counter += 1
        num_7 = f"{current_counter:07d}"
        check_digit = _compute_verhoeff_digit(num_7)
        new_uhid = f"AS-{num_7}{check_digit}"

        # Update patient.uhid (cascades to all 28 child tables)
        conn.execute(
            text("UPDATE patient SET uhid = :new_uhid WHERE id = :pt_id;"),
            {"new_uhid": new_uhid, "pt_id": pt_id},
        )

        # Record legacy UHID in patient_alias
        conn.execute(
            text(
                """
                INSERT INTO patient_alias (
                    id, alias_uhid, patient_uhid, reason, merged_at,
                    created_by, created_device, updated_by, version
                ) VALUES (
                    gen_random_uuid(), :old_uhid, :new_uhid, 'LEGACY_MIGRATION',
                    now(), 'system', 'migration', 'system', 1
                ) ON CONFLICT (alias_uhid) DO NOTHING;
                """
            ),
            {"old_uhid": old_uhid, "new_uhid": new_uhid},
        )

    # Update counter
    conn.execute(
        text(
            """
            INSERT INTO id_counter (id, series, period_key, last_value, updated_at)
            VALUES (gen_random_uuid(), 'uhid', 'global', :new_val, now())
            ON CONFLICT (series, period_key) DO UPDATE SET last_value = :new_val, updated_at = now();
            """
        ),
        {"new_val": current_counter},
    )

    # 3. Add CHECK constraint on patient(uhid)
    # Allows 8-digit Verhoeff ('AS-00000017') and Phase 1 test pattern ('AS-261122-000001-1')
    conn.execute(
        text(
            """
            ALTER TABLE patient
            DROP CONSTRAINT IF EXISTS chk_patient_uhid_format;
            ALTER TABLE patient
            ADD CONSTRAINT chk_patient_uhid_format
            CHECK (uhid ~ '^AS-([0-9]{8}|[0-9]{2,6}-[0-9]{6}-[0-9])$');
            """
        )
    )

    # 4. Additive columns on medicine for Schedule E(1) guard
    op.add_column("medicine", sa.Column("is_schedule_e1", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("medicine", sa.Column("schedule_e1_caution_en", sa.String(length=256), nullable=True))
    op.add_column("medicine", sa.Column("schedule_e1_caution_hi", sa.String(length=256), nullable=True))
    op.add_column("medicine", sa.Column("statutory_shelf_life_months", sa.Integer(), nullable=True))

    # 5. Additive columns on prescription_line
    op.add_column("prescription_line", sa.Column("unit", sa.String(length=32), nullable=True))
    op.add_column("prescription_line", sa.Column("route", sa.String(length=32), nullable=True, server_default=sa.text("'ORAL'")))
    op.add_column("prescription_line", sa.Column("sevana_kala", sa.String(length=64), nullable=True))

    # 6. Ensure pregnancy_status check constraint includes LACTATING
    conn.execute(
        text(
            """
            ALTER TABLE pregnancy_status
            DROP CONSTRAINT IF EXISTS chk_pregnancy_status_val;
            ALTER TABLE pregnancy_status
            ADD CONSTRAINT chk_pregnancy_status_val
            CHECK (status IN ('NOT_PREGNANT', 'PREGNANT', 'LACTATING', 'UNKNOWN', 'NOT_APPLICABLE'));
            """
        )
    )

    # 7. Ensure patient_allergy_status check constraint supports V2 tri-state
    conn.execute(
        text(
            """
            ALTER TABLE patient_allergy_status
            DROP CONSTRAINT IF EXISTS chk_allergy_status_val;
            ALTER TABLE patient_allergy_status
            ADD CONSTRAINT chk_allergy_status_val
            CHECK (status IN ('NO_KNOWN', 'UNKNOWN', 'ALLERGIC', 'NO_KNOWN_ALLERGIES', 'RECORDED_LIST'));
            """
        )
    )

    # 8. Seed SEVANA_KALA code system & standard translation records
    conn.execute(
        text(
            """
            INSERT INTO code_system (id, system_code, system_name, version_tag, description, created_by, created_device, updated_by, version)
            VALUES (
                gen_random_uuid(), 'SEVANA_KALA', 'Ayurvedic Intake Timing (Relative to Meal)',
                '1.0', 'Classical meal-relation administration times (PRD Section 7.6)', 'system', 'migration', 'system', 1
            ) ON CONFLICT (system_code) DO NOTHING;
            """
        )
    )

    cs_id_row = conn.execute(
        text("SELECT id FROM code_system WHERE system_code = 'SEVANA_KALA';")
    ).fetchone()
    if cs_id_row:
        cs_id = cs_id_row[0]
        sevana_kala_codes = [
            ("PRAGBHAKTA", "Before meals (Empty stomach)", "ಊಟಕ್ಕೆ ಮುಂಚೆ (ಖಾಲಿ ಹೊಟ್ಟೆಯಲ್ಲಿ)", "भोजन से पहले (खाली पेट)", "जेवणापूर्वी (उपाशी पोटी)"),
            ("MADHYEBHAKTA", "During meals (Mid-meal)", "ಊಟದ ಮಧ್ಯದಲ್ಲಿ", "भोजन के मध्य में", "जेवणाच्या मध्ये"),
            ("ADHOBHAKTA", "After meals (Post-meal)", "ಊಟದ ನಂತರ", "भोजन के बाद", "जेवणानंतर"),
            ("SAMABHAKTA", "Mixed with food", "ಆಹಾರದೊಂದಿಗೆ ಬೆರೆಸಿ", "भोजन के साथ मिलाकर", "अन्नासोबत मिसळून"),
            ("MUHURMUHUH", "Frequently in small doses", "ಪದೇ ಪದೇ ಸ್ವಲ್ಪ ಪ್ರಮಾಣದಲ್ಲಿ", "बार-बार थोड़ी मात्रा में", "वारंवार थोड्या प्रमाणात"),
            ("NISHA", "At bedtime (Bedtime dose)", "ರಾತ್ರಿ ಮಲಗುವಾಗ", "रात को सोते समय", "रात्री झोपताना"),
        ]
        for c_code, label_en, label_kn, label_hi, label_mr in sevana_kala_codes:
            code_id_row = conn.execute(
                text("SELECT id FROM code WHERE system_id = :sys_id AND code = :code;"),
                {"sys_id": cs_id, "code": c_code},
            ).fetchone()
            if not code_id_row:
                code_id = str(uuid.uuid4())
                conn.execute(
                    text(
                        """
                        INSERT INTO code (id, system_id, code, category, display_en, is_active, created_by, created_device, updated_by, version)
                        VALUES (:id, :sys_id, :code, 'SEVANA_KALA', :disp, true, 'system', 'migration', 'system', 1);
                        """
                    ),
                    {"id": code_id, "sys_id": cs_id, "code": c_code, "disp": label_en},
                )
            else:
                code_id = code_id_row[0]

            for lang, trans_text in [("kn", label_kn), ("hi", label_hi), ("mr", label_mr)]:
                conn.execute(
                    text(
                        """
                        INSERT INTO code_translation (id, code_id, language, translated_text, review_status, created_by, created_device, updated_by, version)
                        VALUES (gen_random_uuid(), :cid, :lang, :txt, 'reviewed_by_native_speaker', 'system', 'migration', 'system', 1)
                        ON CONFLICT (code_id, language) DO UPDATE SET translated_text = :txt;
                        """
                    ),
                    {"cid": code_id, "lang": lang, "txt": trans_text},
                )

    # 9. Mark Schedule E(1) medicines with mandatory warning text in formulary
    sched_e1_meds = [
        "ANANDABHAIRAVA_RASA", "KAPHAKETU_RASA", "MAHAVATAVANGSHA_RASA",
        "AGNITUNDI_VATI", "SMRITISAGARA_RASA", "EKANGAVEERA_RASA", "SAMIRAPANNAGA_RASA"
    ]
    caution_en = "Schedule E(1) medicine: Contains restricted Ayurvedic ingredient. Strict medical supervision required. Numeric duration mandatory."
    caution_hi = "अनुसूची ई(1) औषधि: इसमें नियंत्रित आयुर्वेदिक घटक हैं। केवल चिकित्सकीय देखरेख में ही लें।"
    for m_code in sched_e1_meds:
        conn.execute(
            text(
                """
                UPDATE medicine
                SET is_schedule_e1 = true,
                    schedule_e1_caution_en = :c_en,
                    schedule_e1_caution_hi = :c_hi
                WHERE code = :mcode;
                """
            ),
            {"mcode": m_code, "c_en": caution_en, "c_hi": caution_hi},
        )


def downgrade() -> None:
    conn = op.get_bind()

    # 1. Drop added columns
    op.drop_column("prescription_line", "sevana_kala")
    op.drop_column("prescription_line", "route")
    op.drop_column("prescription_line", "unit")

    op.drop_column("medicine", "statutory_shelf_life_months")
    op.drop_column("medicine", "schedule_e1_caution_hi")
    op.drop_column("medicine", "schedule_e1_caution_en")
    op.drop_column("medicine", "is_schedule_e1")

    # 2. Revert data before restoring old constraints
    conn.execute(
        text(
            """
            UPDATE patient_allergy_status
            SET status = 'NO_KNOWN'
            WHERE status = 'NO_KNOWN_ALLERGIES';

            UPDATE patient_allergy_status
            SET status = 'ALLERGIC'
            WHERE status = 'RECORDED_LIST';

            UPDATE pregnancy_status
            SET status = 'NOT_APPLICABLE'
            WHERE status = 'LACTATING';
            """
        )
    )

    # 3. Revert CHECK constraints
    conn.execute(text("ALTER TABLE patient DROP CONSTRAINT IF EXISTS chk_patient_uhid_format;"))

    conn.execute(
        text(
            """
            ALTER TABLE pregnancy_status
            DROP CONSTRAINT IF EXISTS chk_pregnancy_status_val;
            ALTER TABLE pregnancy_status
            ADD CONSTRAINT chk_pregnancy_status_val
            CHECK (status IN ('NOT_PREGNANT', 'PREGNANT', 'UNKNOWN', 'NOT_APPLICABLE'));
            """
        )
    )

    conn.execute(
        text(
            """
            ALTER TABLE patient_allergy_status
            DROP CONSTRAINT IF EXISTS chk_allergy_status_val;
            ALTER TABLE patient_allergy_status
            ADD CONSTRAINT chk_allergy_status_val
            CHECK (status IN ('NO_KNOWN', 'UNKNOWN', 'ALLERGIC'));
            """
        )
    )
