import csv
import json
import os
import zipfile
from collections import Counter
from pathlib import Path

BASE = Path(r"D:\DL\datasets")
DOWNLOADS = Path.home() / "Downloads"

REQUIRED_P2_COLS = [
    "record_id", "form_version", "label_primary", "label_secondary",
    "verified_by_role", "acute_illness", "who_answered", "language",
]
REQUIRED_P5_COLS = [
    "label_source", "source", "collection_period", "verifier_role", "consent_basis",
]
FORBIDDEN_PII_COLS = {"uhid", "name", "patient_name", "phone", "mobile", "address", "dob", "aadhaar"}

def show(status: str, item: str, detail: str = ""):
    print(f"  [{status}] {item:<44} {detail}")

def is_valid_pdf(path: Path):
    if not path.is_file():
        return False, "missing"
    size_mb = path.stat().st_size / (1024 * 1024)
    with open(path, "rb") as f:
        hdr = f.read(4)
    if hdr != b"%PDF":
        return False, f"NOT a PDF (header={hdr!r}, {path.stat().st_size} bytes — likely HTML error page)"
    if path.stat().st_size < 20_000:
        return False, f"too small ({path.stat().st_size} bytes)"
    return True, f"valid %PDF ({size_mb:.2f} MB)"

print("=" * 82)
print(f"AYURSUTRA DATASET VERIFIER  |  Checking: {BASE}")
print("=" * 82)

if not BASE.exists():
    print(f"[FAIL] Folder {BASE} does not exist.")
    raise SystemExit(1)

# ------------------------------------------------------------------
# 1. MODEL 1 — RAW SOURCES
# ------------------------------------------------------------------
print("\n1. MODEL 1 (PRAKRITI ANN) — RAW DATA")

feat_csv = BASE / "model1_prakriti" / "DeepAyurveda" / "src" / "all_models" / "data.csv"
lbl_csv = BASE / "model1_prakriti" / "DeepAyurveda" / "src" / "new_fold" / "fold_all_class.csv"

if feat_csv.is_file():
    with open(feat_csv, encoding="utf-8", errors="ignore", newline="") as f:
        rows = list(csv.DictReader(f))
        cols = f.seek(0) or next(csv.reader(f))
    show("PASS", "CSIR features (data.csv)", f"{len(rows)} patients, {len(cols)} columns")
else:
    show("MISS", "CSIR features (data.csv)", f"expected at {feat_csv}")

if lbl_csv.is_file():
    with open(lbl_csv, encoding="utf-8", errors="ignore", newline="") as f:
        rows = list(csv.DictReader(f))
    dist = Counter(r.get("C", "").strip() for r in rows)
    show("PASS", "CSIR labels (fold_all_class.csv)", f"{len(rows)} labels -> {dict(dist)}")
else:
    show("MISS", "CSIR labels (fold_all_class.csv)", f"expected at {lbl_csv}")

# Optional NIMHANS BPI ZIP check (both datasets folder and Chrome Downloads)
bpi_zip_local = BASE / "model1_prakriti" / "bpi_package.zip"
bpi_zip_dl = DOWNLOADS / "bpi_package.zip"
bpi_raw = BASE / "model1_prakriti" / "bpi_raw"

if bpi_raw.is_dir() and any(bpi_raw.rglob("*")):
    files = [p for p in bpi_raw.rglob("*") if p.is_file()]
    show("PASS", "Optional NIMHANS BPI (extracted)", f"{len(files)} files in bpi_raw/")
elif bpi_zip_local.is_file() and zipfile.is_zipfile(bpi_zip_local):
    show("WARN", "Optional NIMHANS BPI (zip found)", "Valid ZIP in model1_prakriti/ — needs unzipping")
elif bpi_zip_dl.is_file() and zipfile.is_zipfile(bpi_zip_dl):
    show("WARN", "Optional NIMHANS BPI (in Downloads)", f"Move {bpi_zip_dl} -> {bpi_zip_local} and unzip")
else:
    show("OPT ", "Optional NIMHANS BPI (1,857 rows)", "Not downloaded (optional if using CSIR 147 rows)")

# ------------------------------------------------------------------
# 2. MODEL 1 — CONVERTED AYURSUTRA TRAINING FILES
# ------------------------------------------------------------------
print("\n2. MODEL 1 — READY-TO-TRAIN AYURSUTRA SCHEMA (ready_for_ayursutra/)")

ready_csv = BASE / "ready_for_ayursutra" / "ayursutra_prakriti_csir_147.csv"
ready_json = BASE / "ready_for_ayursutra" / "form_csir_prakriti_v1.json"

q_cols_csv = []
form_ver_csv = None

if ready_csv.is_file():
    with open(ready_csv, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        rows = list(reader)

    q_cols_csv = [h for h in headers if h.startswith("q") and h[1:].isdigit()]
    missing_p2 = [c for c in REQUIRED_P2_COLS if c not in headers]
    missing_p5 = [c for c in REQUIRED_P5_COLS if c not in headers]
    pii_found = [h for h in headers if h.lower() in FORBIDDEN_PII_COLS]
    class_dist = Counter(r.get("label_primary", "").strip() for r in rows)
    form_ver_csv = rows[0].get("form_version") if rows else None

    show("PASS", "Training CSV exists", f"{len(rows)} rows, {len(q_cols_csv)} questions (q001..{q_cols_csv[-1] if q_cols_csv else '?'})")
    show("PASS" if not missing_p2 else "FAIL", "Phase 2 required columns", "all present" if not missing_p2 else f"missing: {missing_p2}")
    show("PASS" if not missing_p5 else "FAIL", "Phase 5 provenance columns", "all present" if not missing_p5 else f"missing: {missing_p5}")
    show("PASS" if not pii_found else "FAIL", "Zero-PII allow-list check", "no PII columns" if not pii_found else f"REMOVE PII: {pii_found}")
    show("INFO", "Class distribution", str(dict(class_dist)))

    min_class = min(class_dist.values()) if class_dist else 0
    if len(rows) < 300 or min_class < 50:
        show("WARN", "Phase 2 min-row gate (300 total / 50 class)",
             f"has {len(rows)} rows (min class {min_class}) — lower setting floor or add NIMHANS BPI")
    else:
        show("PASS", "Phase 2 min-row gate (300 total / 50 class)", "passes default threshold")
else:
    show("MISS", "Training CSV (ayursutra_prakriti_csir_147.csv)", "Not generated yet — run prepare_csir_dataset.py")

if ready_json.is_file():
    try:
        data = json.loads(ready_json.read_text(encoding="utf-8"))
        fields = data.get("fields", [])
        ver_match = (form_ver_csv is None) or (data.get("form_version") == form_ver_csv)
        cnt_match = (not q_cols_csv) or (len(fields) == len(q_cols_csv))
        show("PASS", "Form definition JSON exists", f"version={data.get('form_version')}, fields={len(fields)}")
        show("PASS" if (ver_match and cnt_match) else "FAIL", "CSV <-> Form JSON alignment",
             "1-to-1 match" if (ver_match and cnt_match) else f"MISMATCH (CSV={len(q_cols_csv)} vs JSON={len(fields)})")
    except Exception as e:
        show("FAIL", "Form definition JSON valid", str(e))
else:
    show("MISS", "Form JSON (form_csir_prakriti_v1.json)", "Not generated yet — run prepare_csir_dataset.py")

# ------------------------------------------------------------------
# 3. MODEL 2 — RAG + LLM OFFICIAL PDFs
# ------------------------------------------------------------------
print("\n3. MODEL 2 (RAG + LLM ASSISTANT) — OFFICIAL PDFs (model2_rag_docs/)")

rag_dir = BASE / "model2_rag_docs"
expected_pdfs = [
    ("CCRAS_Panchakarma_Reference.pdf", True),
    ("CCRAS_Prakriti_SOP_Manual.pdf", True),
    ("CCRAS_STG_Dermatological_2026.pdf", True),
    ("CCRAS_STG_Metabolic_Disorders.pdf", True),
    ("WHO_Benchmarks_Ayurveda_2022.pdf", False),
]

valid_pdf_count = 0
for fname, required in expected_pdfs:
    p = rag_dir / fname
    ok, msg = is_valid_pdf(p)
    if ok:
        valid_pdf_count += 1
        show("PASS", fname, msg)
    elif not required:
        # Check if user downloaded WHO PDF into Downloads under its default WHO filename
        who_dl = [x for x in DOWNLOADS.glob("*9789240042674*.pdf")]
        if who_dl:
            show("WARN", fname, f"Found in Downloads: {who_dl[0].name} — move to model2_rag_docs/")
        else:
            show("OPT ", fname, "optional (not present)")
    else:
        show("MISS", fname, msg)

# Any extra PDFs/DOCX/TXT/MD the user added manually
known_names = {n for n, _ in expected_pdfs}
if rag_dir.is_dir():
    extras = [p for p in rag_dir.iterdir() if p.is_file() and p.name not in known_names and p.suffix.lower() in {".pdf", ".docx", ".txt", ".md"}]
    for ex in extras:
        if ex.suffix.lower() == ".pdf":
            ok, msg = is_valid_pdf(ex)
            show("PASS" if ok else "FAIL", f"Extra doc: {ex.name}", msg)
            if ok:
                valid_pdf_count += 1
        else:
            show("PASS", f"Extra doc: {ex.name}", f"{ex.stat().st_size / 1024:.1f} KB")

print("\n" + "=" * 82)
print(f"SUMMARY: Model 1 Ready CSV={'YES' if ready_csv.is_file() else 'NO (run prepare_csir_dataset.py)'} | Model 2 Valid PDFs={valid_pdf_count}")
print("=" * 82)
