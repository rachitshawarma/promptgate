from fastapi.testclient import TestClient


def test_health_shape(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert set(body) >= {"ner", "gemini", "ollama", "demo_mode", "policy", "warmup_ms"}
    assert isinstance(body["ner"]["loaded"], bool)
    assert isinstance(body["ollama"]["reachable"], bool) and isinstance(body["ollama"]["active"], bool)
    assert isinstance(body["warmup_ms"], float)


def test_cors_allows_frontend_and_lan(client: TestClient) -> None:
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173", "http://192.168.1.23:5173"):
        resp = client.get("/health", headers={"Origin": origin})
        assert resp.headers.get("access-control-allow-origin") == origin
    resp = client.get("/health", headers={"Origin": "http://evil.example:5173"})
    assert "access-control-allow-origin" not in resp.headers


def test_warm_up_returns_time_and_never_raises() -> None:
    from app.main import warm_up
    from app.policy import default_policy

    assert isinstance(warm_up(default_policy()), float)
    assert warm_up(None) is None  # type: ignore[arg-type]  # a broken policy must not stop startup


def test_unexpected_errors_return_json_500(client: TestClient, monkeypatch) -> None:
    import app.main as main

    def boom(*_a, **_k):
        raise RuntimeError("bug")

    monkeypatch.setattr(main, "run_scan", boom)
    c = TestClient(client.app, raise_server_exceptions=False)
    resp = c.post("/v1/scan", json={"text": "hi"})
    assert resp.status_code == 500 and resp.json()["detail"] == "Internal error (RuntimeError)"
