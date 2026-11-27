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
