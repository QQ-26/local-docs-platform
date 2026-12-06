def test_live(client):
    r = client.get("/health/live")
    assert r.status_code == 200
    assert r.json()["status"] == "alive"


def test_ready_when_db_up(client):
    r = client.get("/health/ready")
    assert r.status_code == 200
    assert r.json()["dependencies"]["database"]["status"] == "up"
