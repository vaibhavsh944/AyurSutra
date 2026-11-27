import pytest
from backend.app.main import app
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_root_health() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "ayursutra-backend"
        assert "+05:30" in data["timestamp"]
        assert "request_id" in data
        assert "X-Request-ID" in response.headers


@pytest.mark.asyncio
async def test_api_v1_health() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "ayursutra-backend"
        assert "request_id" in data
        assert "X-Request-ID" in response.headers


@pytest.mark.asyncio
async def test_custom_request_id_preserved() -> None:
    custom_id = "test-request-id-12345"
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health", headers={"X-Request-ID": custom_id})
        assert response.status_code == 200
        data = response.json()
        assert data["request_id"] == custom_id
        assert response.headers.get("X-Request-ID") == custom_id
