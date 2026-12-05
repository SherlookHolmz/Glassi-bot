import httpx
import pytest

from app.api.health import create_health_app


@pytest.mark.asyncio
async def test_health_endpoints(database):
    app = create_health_app(database)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        live = await client.get("/health/live")
        ready = await client.get("/health/ready")
    assert live.status_code == 200
    assert live.json() == {"status": "ok"}
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] == "ok"


@pytest.mark.asyncio
async def test_readiness_returns_503_when_database_fails(database, monkeypatch):
    async def fail_ping():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(database, "ping", fail_ping)
    app = create_health_app(database)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        ready = await client.get("/health/ready")
    assert ready.status_code == 503
    assert ready.json()["status"] == "not_ready"
