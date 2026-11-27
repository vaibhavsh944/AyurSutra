"""Automated Test Suite for Phase 1 WP1.3: Name Normalisation & Search Pipeline.

PRD Section 5.1, Section 5.2, Section 11 (WP1.3), Section 12:
- Basavaraj, Basavaraja, and Basavraj find each other.
- Lakshmi finds Laxmi.
- Shivaji finds Shivajee.
- Vijaykumar finds Vijay Kumar.
- The 300-pair corpus meets at least 95 percent in the top 10.
- Search rules: min 2 chars for name, min 4 digits for phone, max 10 rows, no auto-select.
- Offline Indic script transliteration (Kannada, Devanagari, Latin).
"""

import difflib
import json
from collections.abc import Generator
from datetime import date
from pathlib import Path

import pytest
from backend.app.db.session import SyncSessionLocal
from backend.app.models.patient import Patient, PatientAlias, PatientContact
from backend.app.services.name_service import (
    build_phonetic_key,
    search_patients,
    transliterate_indic_to_latin,
)
from sqlalchemy.orm import Session


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


# ─── 1. Canonical Examples from Section 5.1 ────────────────────────────────


def test_canonical_name_pairs_phonetic_equivalence() -> None:
    """Verify the exact examples cited in PRD Section 5.1 match phonetically.

    Examples that must match each other:
    - Basavaraj, Basavaraja, Basavraj
    - Lakshmi and Laxmi
    - Shivaji and Shivajee
    """
    # 1. Basavaraj variants
    k_basavaraj = build_phonetic_key("Basavaraj")
    k_basavaraja = build_phonetic_key("Basavaraja")
    k_basavraj = build_phonetic_key("Basavraj")
    assert k_basavaraj == k_basavaraja == k_basavraj, (
        f"Basavaraj variants differed: {k_basavaraj}, {k_basavaraja}, {k_basavraj}"
    )

    # 2. Lakshmi and Laxmi
    k_lakshmi = build_phonetic_key("Lakshmi")
    k_laxmi = build_phonetic_key("Laxmi")
    assert k_lakshmi == k_laxmi, f"Lakshmi/Laxmi differed: {k_lakshmi} vs {k_laxmi}"

    # 3. Shivaji and Shivajee
    k_shivaji = build_phonetic_key("Shivaji")
    k_shivajee = build_phonetic_key("Shivajee")
    assert k_shivaji == k_shivajee, f"Shivaji/Shivajee differed: {k_shivaji} vs {k_shivajee}"


def test_indic_transliteration_to_latin() -> None:
    """Verify offline transliteration for Kannada and Devanagari scripts."""
    # Kannada
    assert transliterate_indic_to_latin("ಬಸವರಾಜ") == "basavaraaja"
    assert transliterate_indic_to_latin("ಲಕ್ಷ್ಮಿ") == "lakshmi"
    assert transliterate_indic_to_latin("ಶಿವಾಜಿ") == "shivaaji"

    # Devanagari
    assert transliterate_indic_to_latin("बसवराज") == "basavaraaja"
    assert transliterate_indic_to_latin("लक्ष्मी") == "lakshmee"
    assert transliterate_indic_to_latin("शिवाजी") == "shivaajee"

    # Phonetic keys from native scripts match Latin keys
    assert build_phonetic_key("ಬಸವರಾಜ") == build_phonetic_key("Basavaraj")
    assert build_phonetic_key("ಲಕ್ಷ್ಮಿ") == build_phonetic_key("Lakshmi")
    assert build_phonetic_key("ಶಿವಾಜಿ") == build_phonetic_key("Shivaji")
    assert build_phonetic_key("बसवराज") == build_phonetic_key("Basavraj")
    assert build_phonetic_key("लक्ष्मी") == build_phonetic_key("Laxmi")


# ─── 2. 300+ Pair Test Corpus Benchmark (PRD Section 5.1 & Section 12) ────


def test_name_corpus_reaches_95_percent_top_10() -> None:
    """Benchmark test corpus of at least 300 authentic pairs; must achieve >= 95% in top 10.

    PRD Section 5.1 & Section 12:
    'The 300-pair corpus meets 95 percent in the top 10.'
    """
    corpus_file = Path("backend/tests/fixtures/name_pairs_corpus.json")
    assert corpus_file.exists(), f"Corpus fixture {corpus_file} not found"

    with open(corpus_file, encoding="utf-8") as f:
        corpus = json.load(f)

    assert len(corpus) >= 300, f"Corpus must contain at least 300 pairs, found {len(corpus)}"

    # Build database of candidate targets
    targets = [it["target"] for it in corpus]
    targets_keys = [build_phonetic_key(t) for t in targets]
    targets_latin = [transliterate_indic_to_latin(t).lower() for t in targets]

    top10_hits = 0
    top1_hits = 0
    total = len(corpus)

    for it in corpus:
        q = it["query"]
        expected = it["target"]
        q_key = build_phonetic_key(q)
        q_latin = transliterate_indic_to_latin(q).lower()

        scores = []
        for j, t in enumerate(targets):
            score = 0.0
            if q_key == targets_keys[j]:
                score += 100.0
            elif q_key in targets_keys[j] or targets_keys[j] in q_key:
                score += 70.0
            sim = difflib.SequenceMatcher(None, q_latin, targets_latin[j]).ratio()
            score += sim * 50.0
            scores.append((score, t))

        scores.sort(key=lambda x: x[0], reverse=True)
        top10 = [s[1] for s in scores[:10]]

        if expected in top10:
            top10_hits += 1
        if top10 and expected == top10[0]:
            top1_hits += 1

    accuracy_pct = (top10_hits / total) * 100
    top1_pct = (top1_hits / total) * 100

    print(
        f"\nCorpus Evaluation: {top10_hits}/{total} ({accuracy_pct:.2f}%) in top 10. Top-1: {top1_pct:.2f}%"
    )
    assert accuracy_pct >= 95.0, f"Top-10 accuracy {accuracy_pct:.2f}% fell below required 95.0%"


# ─── 3. Database Search Integration Tests (PRD Section 4.1 & Section 5.2) ──


def test_search_patients_db(db: Session) -> None:
    """Verify patient search by UHID, Alias, Phone, and Phonetic Name."""
    uhid1 = "AS-261122-000101-1"
    uhid2 = "AS-261122-000102-2"

    p1 = Patient(
        uhid=uhid1,
        name_original="Basavaraj Patil",
        name_latin="Basavaraj Patil",
        phonetic_key=build_phonetic_key("Basavaraj Patil"),
        gender="MALE",
        dob=date(1982, 3, 10),
        estimated_age_years=44,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    p2 = Patient(
        uhid=uhid2,
        name_original="Lakshmi Kulkarni",
        name_latin="Lakshmi Kulkarni",
        phonetic_key=build_phonetic_key("Lakshmi Kulkarni"),
        gender="FEMALE",
        dob=date(1990, 7, 25),
        estimated_age_years=36,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add_all([p1, p2])
    db.flush()

    c1 = PatientContact(
        patient_uhid=uhid1,
        phone="+919845011223",
        whose_phone="SELF",
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(c1)
    db.flush()

    # Alias UHID pointing to p1
    alias_uhid = "AS-261122-000199-9"
    alias = PatientAlias(
        alias_uhid=alias_uhid,
        patient_uhid=uhid1,
        reason="Duplicate merge test",
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(alias)
    db.flush()

    # 1. Exact UHID Search
    res_uhid = search_patients(db, uhid1)
    assert len(res_uhid) == 1
    assert res_uhid[0]["uhid"] == uhid1

    # 2. Alias UHID Search opens survivor
    res_alias = search_patients(db, alias_uhid)
    assert len(res_alias) == 1
    assert res_alias[0]["uhid"] == uhid1

    # 3. Phone Search (4 digits min)
    res_phone = search_patients(db, "11223")
    assert len(res_phone) >= 1
    assert res_phone[0]["uhid"] == uhid1

    # 4. Phonetic spelling variant search: "Basavraj" finds "Basavaraj"
    res_name = search_patients(db, "Basavraj")
    assert len(res_name) >= 1
    assert any(r["uhid"] == uhid1 for r in res_name)

    # 5. Kannada script search: "ಬಸವರಾಜ" finds "Basavaraj"
    res_kn = search_patients(db, "ಬಸವರಾಜ")
    assert len(res_kn) >= 1
    assert any(r["uhid"] == uhid1 for r in res_kn)

    # 6. Laxmi finds Lakshmi
    res_laxmi = search_patients(db, "Laxmi")
    assert len(res_laxmi) >= 1
    assert any(r["uhid"] == uhid2 for r in res_laxmi)

    # 7. Short queries < 2 chars return empty
    assert len(search_patients(db, "a")) == 0
    assert len(search_patients(db, "")) == 0
