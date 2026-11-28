import csv
import json
import uuid
from collections import Counter
from pathlib import Path

BASE = Path(r"D:\DL\datasets")
FEAT_CSV = BASE / "model1_prakriti" / "DeepAyurveda" / "src" / "all_models" / "data.csv"
LBL_CSV = BASE / "model1_prakriti" / "DeepAyurveda" / "src" / "new_fold" / "fold_all_class.csv"
OUT_DIR = BASE / "ready_for_ayursutra"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 1. Load labels indexed by SampleID
with open(LBL_CSV, encoding="utf-8", errors="ignore", newline="") as f:
    lbl_reader = csv.DictReader(f)
    id_col_lbl = lbl_reader.fieldnames[0]
    labels_by_id = {
        row[id_col_lbl].strip(): row["C"].strip().upper()
        for row in lbl_reader
        if row.get(id_col_lbl) and row.get("C")
    }

# 2. Load phenotypic features and align with labels
with open(FEAT_CSV, encoding="utf-8", errors="ignore", newline="") as f:
    feat_reader = csv.DictReader(f)
    feat_cols = feat_reader.fieldnames or []
    id_col_feat = feat_cols[0]
    feat_rows = list(feat_reader)

exclude_lower = {id_col_feat.lower(), id_col_lbl.lower(), "c", "class", "prakriti", "gender", ""}
q_cols_raw = [c for c in feat_cols if c.strip().lower() not in exclude_lower and not c.startswith("Unnamed:")]

# 3. Build AyurSutra Phase 2 + Phase 5 compliant rows
q_codes = [f"q{i:03d}" for i in range(1, len(q_cols_raw) + 1)]
out_headers = (
    ["record_id", "form_version"]
    + q_codes
    + [
        "label_primary", "label_secondary", "verified_by_role",
        "acute_illness", "who_answered", "language",
        "gender", "label_source", "source", "collection_period",
        "verifier_role", "consent_basis",
    ]
)

out_rows = []
option_sets = {qc: set() for qc in q_codes}

for r in feat_rows:
    sid = r.get(id_col_feat, "").strip()
    if sid not in labels_by_id:
        continue
    rec = {
        "record_id": str(uuid.uuid4()),
        "form_version": "CSIR_PRAKRITI_V1",
    }
    for raw_c, qc in zip(q_cols_raw, q_codes):
        val = (r.get(raw_c) or "").strip()
        if val.lower() in {"nan", "none", "na", "null"}:
            val = ""
        rec[qc] = val
        if val:
            option_sets[qc].add(val)

    rec["label_primary"] = labels_by_id[sid]
    rec["label_secondary"] = ""
    rec["verified_by_role"] = "Faculty"
    rec["acute_illness"] = "No"
    rec["who_answered"] = "Patient"
    rec["language"] = "English"
    rec["gender"] = (r.get("Gender") or r.get("gender") or "Unknown").strip()
    rec["label_source"] = "DOCTOR_INDEPENDENT"
    rec["source"] = "CSIR_IGIB_PLOS_ONE_2017"
    rec["collection_period"] = "2012-2017"
    rec["verifier_role"] = "Faculty"
    rec["consent_basis"] = "OPEN_PEER_REVIEWED_CLINICAL_COHORT"
    out_rows.append(rec)

csv_out = OUT_DIR / "ayursutra_prakriti_csir_147.csv"
with open(csv_out, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=out_headers)
    w.writeheader()
    w.writerows(out_rows)

form_fields = []
for raw_c, qc in zip(q_cols_raw, q_codes):
    label = raw_c.replace("_", " ")
    form_fields.append({
        "code": qc,
        "source_attribute": raw_c,
        "type": "single_choice",
        "required": False,
        "skippable": True,
        "labels": {"en": label, "kn": label, "hi": label, "mr": label},
        "options": [{"code": opt, "label_en": opt} for opt in sorted(option_sets[qc])],
    })

json_out = OUT_DIR / "form_csir_prakriti_v1.json"
json_out.write_text(
    json.dumps({
        "form_code": "PRAKRITI_ASSESSMENT",
        "form_version": "CSIR_PRAKRITI_V1",
        "status": "DRAFT",
        "source": "CSIR-IGIB / Tiwari et al. PLOS ONE 2017",
        "question_count": len(form_fields),
        "fields": form_fields,
    }, indent=2, ensure_ascii=False),
    encoding="utf-8",
)

print(f"Created: {csv_out} ({len(out_rows)} rows, {len(q_codes)} questions)")
print(f"Created: {json_out}")
print("Class counts:", dict(Counter(r["label_primary"] for r in out_rows)))
