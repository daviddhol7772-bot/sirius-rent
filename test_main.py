from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_create_room():
    response = client.post("/rooms", json={
        "name": "Тестовая комната",
        "capacity": 10,
        "equipment": "проектор"
    })
    assert response.status_code == 200
    assert response.json()["name"] == "Тестовая комната"

def test_get_rooms():
    response = client.get("/rooms")
    assert response.status_code == 200
    assert isinstance(response.json(), list)

def test_booking_conflict():
    # Создаём комнату
    room = client.post("/rooms", json={"name": "Зал", "capacity": 5}).json()
    room_id = room["id"]

    # Первое бронирование
    client.post("/bookings", json={
        "room_id": room_id,
        "user_name": "Тест",
        "start_time": "2026-07-12T10:00:00",
        "end_time": "2026-07-12T11:00:00"
    })

    # Конфликтное бронирование (пересечение)
    conflict = client.post("/bookings", json={
        "room_id": room_id,
        "user_name": "Тест2",
        "start_time": "2026-07-12T10:30:00",
        "end_time": "2026-07-12T11:30:00"
    })
    assert conflict.status_code == 409