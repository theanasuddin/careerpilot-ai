import httpx
import pytest


async def test_health_reports_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_database_health(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/db")

    assert response.status_code == 200
