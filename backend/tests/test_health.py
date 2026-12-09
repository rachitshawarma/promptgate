from fastapi.testclient import TestClient

from app.main import app


def test_health_shape() -> None:
    with TestClient(app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert set(body) >= {"ner", "gemini", "ollama", "demo_mode"}
    assert isinstance(body["ner"]["loaded"], bool)
    assert isinstance(body["ollama"]["reachable"], bool)


def test_cors_allows_frontend() -> None:
    with TestClient(app) as client:
        resp = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
