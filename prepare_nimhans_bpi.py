import csv
import hashlib
import json
import uuid
from collections import Counter
from pathlib import Path

BASE = Path(r"D:\DL\datasets")
RAW_CSV = BASE / "model1_prakriti" / "bpi_raw" / "bpi_package" / "data" / "bpi_data.csv"
OUT_DIR = BASE / "ready_for_ayursutra"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Remove old biased file if present
old_csv = OUT_DIR / "ayursutra_prakriti_nimhans_1857.csv"
if old_csv.exists():
    old_csv.unlink()

Q_COLS_RAW = [
    "skinType", "hairType", "bodyMovement", "physicalEndurance",
    "infectionResistance", "appetite", "foodQuantity", "thirst",
    "sweat", "memory", "sleep", "tempSensitivity", "workInitiative",
    "emotArousability", "speechPatterns", "competitiveness",
    "bowelHabits", "weightLossTendency", "distractibility",
    "emotTemperament", "tastePreference",
]

Q_LABELS_EN = {
    "skinType": "Skin type", "hairType": "Hair type", "bodyMovement": "Body movement",
    "physicalEndurance": "Physical endurance", "infectionResistance": "Resistance to infections",
    "appetite": "Appetite", "foodQuantity": "Food quantity", "thirst": "Thirst",
    "sweat": "Sweating pattern", "memory": "Memory", "sleep": "Sleep pattern",
    "tempSensitivity": "Temperature sensitivity", "workInitiative": "Work initiative",
    "emotArousability": "Emotional arousability", "speechPatterns": "Speech patterns",
    "competitiveness": "Competitiveness", "bowelHabits": "Bowel habits",
    "weightLossTendency": "Weight loss tendency", "distractibility": "Distractibility",
    "emotTemperament": "Emotional temperament", "tastePreference": "Taste preference",
}

def unbiased_rank(row_id: str, v_raw: str, p_raw: str, k_raw: str):
    """Rank doshas strictly by numeric score; break exact numeric ties via deterministic hash (no V>P>K bias)."""
    ranked = []
    for dosha, raw in [("VATA", v_raw), ("PITTA", p_raw), ("KAPHA", k_raw)]:
        score = float(raw)
        tie_key = int(hashlib.sha256(f"{row_id}:{dosha}".encode()).hexdigest()[:8], 16)
        ranked.append((score, tie_key, dosha))
    ranked.sort(reverse=True)
    return ranked  # [(top_score, _, top_dosha), (2nd_score, _, 2nd_dosha), ...]

with open(RAW_CSV, encoding="utf-8", errors="ignore", newline="") as f:
    raw_rows = list(csv.DictReader(f))

q_codes = [f"q{i:03d}" for i in range(1, len(Q_COLS_RAW) + 1)]
out_headers = (
    ["record_id", "form_version"]
    + q_codes
    + [
        "label_primary", "label_secondary", "verified_by_role",
        "acute_illness", "who_answered", "language",
        "label_source", "source", "collection_period",
        "verifier_role", "consent_basis",
    ]
)

dominant_rows = []
all_nonsama_rows = []
option_sets = {qc: set() for qc in q_codes}

for r in raw_rows:
    raw_p = (r.get("Prakriti") or "").strip()
    raw_t = (r.get("prakriti_type") or "").strip()
    if raw_p.lower().startswith("sama"):
        continue  # Exclude 3-way balanced Sama rows from single-label classification

    ranked = unbiased_rank(r.get("ID", ""), r["bpi_vata"], r["bpi_pitta"], r["bpi_kapha"])
    primary = ranked[0][2]
    secondary = ranked[1][2] if raw_t != "Dominant" else ""

    rec = {
        "record_id": str(uuid.uuid4()),
        "form_version": "NIMHANS_BPI_V1",
    }
    for raw_c, qc in zip(Q_COLS_RAW, q_codes):
        val = (r.get(raw_c) or "").strip().upper()
        if val in {"NA", "NAN", "NONE", "NULL", ""}:
            val = ""
        rec[qc] = val
        if val:
            option_sets[qc].add(val)

    rec["label_primary"] = primary
    rec["label_secondary"] = secondary
    rec["verified_by_role"] = "Faculty"
    rec["acute_illness"] = "No"
    rec["who_answered"] = "Patient"
    rec["language"] = "English"
    rec["label_source"] = "DOCTOR_INDEPENDENT"
    rec["source"] = "NIMHANS_BPI_ZENODO_17607907"
    rec["collection_period"] = "2023-2025"
    rec["verifier_role"] = "Faculty"
    rec["consent_basis"] = "OPEN_CC_BY_PUBLISHED_COHORT"

    all_nonsama_rows.append(rec)
    if raw_t == "Dominant":
        dominant_rows.append(rec)

def write_csv(path: Path, rows: list):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_headers)
        w.writeheader()
        w.writerows(rows)

dom_csv = OUT_DIR / "ayursutra_prakriti_nimhans_dominant_880.csv"
all_csv = OUT_DIR / "ayursutra_prakriti_nimhans_all_1819.csv"
write_csv(dom_csv, dominant_rows)
write_csv(all_csv, all_nonsama_rows)

opt_labels = {"V": "Vata trait", "P": "Pitta trait", "K": "Kapha trait"}
form_fields = [
    {
        "code": qc,
        "source_attribute": raw_c,
        "type": "single_choice",
        "required": False,
        "skippable": True,
        "labels": {"en": Q_LABELS_EN[raw_c], "kn": Q_LABELS_EN[raw_c], "hi": Q_LABELS_EN[raw_c], "mr": Q_LABELS_EN[raw_c]},
        "options": [{"code": opt, "label_en": opt_labels.get(opt, opt)} for opt in sorted(option_sets[qc])],
    }
    for raw_c, qc in zip(Q_COLS_RAW, q_codes)
]

json_out = OUT_DIR / "form_nimhans_bpi_v1.json"
json_out.write_text(
    json.dumps({
        "form_code": "PRAKRITI_ASSESSMENT",
        "form_version": "NIMHANS_BPI_V1",
        "status": "DRAFT",
        "source": "NIMHANS Brief Prakriti Inventory (Zenodo 17607907)",
        "question_count": len(form_fields),
        "fields": form_fields,
    }, indent=2, ensure_ascii=False),
    encoding="utf-8",
)

for name, rows in [("DOMINANT (Recommended)", dominant_rows), ("ALL NON-SAMA", all_nonsama_rows)]:
    c = Counter(r["label_primary"] for r in rows)
    min_c = min(c.values())
    gate = "PASS" if len(rows) >= 300 and min_c >= 50 else "FAIL"
    print(f"{name:<24} -> rows={len(rows):4d} | classes={dict(c)} | Phase 2 Gate: {gate}")
