def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["app"] == "明安实验室安全行为智能监测系统"
    assert body["health"] == "/api/v1/health"


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["environment"] == "test"
    assert "server_time" in body
