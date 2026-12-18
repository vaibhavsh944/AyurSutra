import pytest
from ai_service.app.main import app
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_ai_health() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "ayursutra-ai-service"
        assert "+05:30" in data["timestamp"]
        assert "request_id" in data
        assert "X-Request-ID" in response.headers


@pytest.mark.asyncio
async def test_ai_models_empty_in_phase_0() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/models")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "no_models_enabled"
        assert data["message"] == "no model enabled"
        assert data["models"] == []


@pytest.mark.asyncio
async def test_ai_predict_stub() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/predict",
            json={"model_name": "prakriti_ann", "inputs": {}},
        )
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "MODEL_NOT_LOADED"


def test_from_scratch_rag_bundle_copy_guard_and_zero_hallucination() -> None:
    """Verify loaded from-scratch RAG bundle embeds 1024-d, classifies intents, and blocks scrambled/invented text."""
    from pathlib import Path
    from ai_service.app.rag_runtime import RagModelBundle, verify_copy_grounded_answer

    art_dir = Path(__file__).resolve().parents[1] / "artifacts" / "rag_from_scratch_v1"
    bundle = RagModelBundle(art_dir)
    vecs = bundle.embed_texts(["What are the OPD timings?", "Abhyanga oil therapy"])
    assert len(vecs) == 2 and len(vecs[0]) == 1024

    assert bundle.classify_intent("hi")["intent"] == "GREETING"
    assert bundle.classify_intent("How do I reset my mobile phone?")["intent"] == "OUT_OF_SCOPE"

    # Anti-gibberish + anti-hallucination Copy-Guard checks
    src_sents = [(1, "AyurSutra OPD timings are Monday through Saturday from 9:00 AM to 4:30 PM.")]
    ok_gibberish, _ = verify_copy_grounded_answer(
        "OPD timings timings Monday through through Saturday [Source 1].",
        src_sents,
        citations_count=1,
    )
    assert ok_gibberish is False

    ok_invented_time, _ = verify_copy_grounded_answer(
        "AyurSutra OPD timings are Monday through Saturday from 7:00 AM to 11:00 PM [Source 1].",
        src_sents,
        citations_count=1,
    )
    assert ok_invented_time is False

    # Valid verbatim sentence passes and cleans out bare headings from sent_pool
    out = bundle.rank_and_generate(
        query="What are the OPD timings and how does the check-in pass work?",
        candidate_docs=[
            {
                "document_title": "Patient Guide: AyurSutra Hospital OPD Timings, Registration & Digital Pass Guide",
                "section": "Hospital OPD Timings & Visiting Hours · Check-In at Reception Desk",
                "passage_text": (
                    "Hospital OPD Timings & Visiting Hours\n"
                    "AyurSutra Ayurvedic Hospital Outpatient Department (OPD) timings are Monday through Saturday from 9:00 AM to 4:30 PM.\n\n"
                    "Check-In at Reception Desk\n"
                    "Upon arriving at the hospital, present your QR Check-In Pass or 6-character booking reference at Reception Counter 1 or Counter 2."
                ),
            }
        ],
        patient_mode=True,
        use_generator=True,
    )
    assert "9:00 AM to 4:30 PM" in out["answer"]
    assert "QR Check-In Pass" in out["answer"]
    assert out["copy_verified"] is True
