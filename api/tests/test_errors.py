import httpx

from careerpilot.core.config import Settings
from careerpilot.main import create_app


async def test_unknown_route_uses_the_error_shape(client: httpx.AsyncClient) -> None:
    response = await client.get("/nowhere")

    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "We couldn't find that."}}


async def test_unexpected_errors_keep_the_error_shape_and_cors_headers(
    settings: Settings,
) -> None:
    application = create_app(settings)

    @application.get("/boom")
    async def boom() -> None:
        raise RuntimeError("kaboom")

    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        response = await http.get("/boom", headers={"Origin": "http://localhost:3000"})

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "server_error"
    assert "kaboom" not in response.text
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


async def test_preview_origins_can_be_allowed_with_a_pattern(settings: Settings) -> None:
    preview_settings = settings.model_copy(
        update={"cors_allowed_origin_regex": r"https://careerpilot-web-[a-z0-9-]+\.vercel\.app"}
    )
    application = create_app(preview_settings)
    transport = httpx.ASGITransport(app=application)
    preview = "https://careerpilot-web-abc123.vercel.app"

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        allowed = await http.get("/health", headers={"Origin": preview})
        blocked = await http.get("/health", headers={"Origin": "https://evil.example"})

    assert allowed.headers["access-control-allow-origin"] == preview
    assert "access-control-allow-origin" not in blocked.headers
