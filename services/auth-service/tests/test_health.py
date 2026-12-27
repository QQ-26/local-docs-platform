# Kiểm thử hai địa chỉ hỏi thăm sức khỏe. Lệnh assert nghĩa là khẳng định, điều phía sau sai thì bài
# kiểm thử bị đánh hỏng.

# Chương trình đang chạy thì /health/live phải trả 200.
def test_live(client):
    r = client.get("/health/live")
    assert r.status_code == 200
    assert r.json()["status"] == "alive"


# Cơ sở dữ liệu đang chạy thì /health/ready phải trả 200.
def test_ready_when_db_up(client):
    r = client.get("/health/ready")
    assert r.status_code == 200
    assert r.json()["dependencies"]["database"]["status"] == "up"
