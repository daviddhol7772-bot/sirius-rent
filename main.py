from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from datetime import datetime
from typing import List, Optional
import sqlite3
from fastapi.responses import HTMLResponse

app = FastAPI(title="Сириус.Аренда API")

# --- Модели данных ---
class RoomCreate(BaseModel):
    name: str
    capacity: int
    equipment: Optional[str] = None

class RoomResponse(BaseModel):
    id: int
    name: str
    capacity: int
    equipment: Optional[str] = None

class BookingCreate(BaseModel):
    room_id: int
    user_name: str
    start_time: datetime
    end_time: datetime

class BookingResponse(BaseModel):
    id: int
    room_id: int
    user_name: str
    start_time: datetime
    end_time: datetime
    status: str

# --- База данных ---
def init_db():
    conn = sqlite3.connect("sirius.db")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS rooms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        capacity INTEGER NOT NULL,
        equipment TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        room_id INTEGER NOT NULL,
        user_name TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        status TEXT DEFAULT 'active'
    )''')
    conn.commit()
    conn.close()

init_db()

def get_db():
    conn = sqlite3.connect("sirius.db")
    conn.row_factory = sqlite3.Row
    return conn

# --- Комнаты ---
@app.post("/rooms", response_model=RoomResponse)
def create_room(room: RoomCreate):
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "INSERT INTO rooms (name, capacity, equipment) VALUES (?, ?, ?)",
        (room.name, room.capacity, room.equipment)
    )
    conn.commit()
    room_id = c.lastrowid
    conn.close()
    return RoomResponse(id=room_id, name=room.name, capacity=room.capacity, equipment=room.equipment)

@app.get("/rooms", response_model=List[RoomResponse])
def get_rooms(capacity: Optional[int] = None):
    conn = get_db()
    c = conn.cursor()
    if capacity is not None:
        rows = c.execute("SELECT * FROM rooms WHERE capacity >= ?", (capacity,)).fetchall()
    else:
        rows = c.execute("SELECT * FROM rooms").fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.get("/rooms/{room_id}", response_model=RoomResponse)
def get_room(room_id: int):
    conn = get_db()
    c = conn.cursor()
    row = c.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    return dict(row)

@app.put("/rooms/{room_id}", response_model=RoomResponse)
def update_room(room_id: int, room: RoomCreate):
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "UPDATE rooms SET name = ?, capacity = ?, equipment = ? WHERE id = ?",
        (room.name, room.capacity, room.equipment, room_id)
    )
    if c.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=404, detail="Комната не найдена")
    conn.commit()
    conn.close()
    return RoomResponse(id=room_id, name=room.name, capacity=room.capacity, equipment=room.equipment)

@app.delete("/rooms/{room_id}")
def delete_room(room_id: int):
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
    if c.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=404, detail="Комната не найдена")
    conn.commit()
    conn.close()
    return {"message": "Комната удалена"}

# --- Бронирования ---
@app.post("/bookings", response_model=BookingResponse)
def create_booking(booking: BookingCreate):
    conn = get_db()
    c = conn.cursor()

    # Проверка, существует ли комната
    room = c.execute("SELECT * FROM rooms WHERE id = ?", (booking.room_id,)).fetchone()
    if not room:
        conn.close()
        raise HTTPException(status_code=404, detail="Комната не найдена")

    # Проверка, не забронирована ли комната этим пользователем на сегодня
    existing_user_booking = c.execute(
        """SELECT * FROM bookings 
           WHERE room_id = ? 
           AND user_name = ? 
           AND date(start_time) = date(?) 
           AND status = 'active'""",
        (booking.room_id, booking.user_name, booking.start_time)
    ).fetchone()

    if existing_user_booking:
        conn.close()
        raise HTTPException(status_code=409, detail="Вы уже забронировали эту комнату на сегодня")

    # Проверка пересечения времени
    overlapping = c.execute(
        "SELECT * FROM bookings WHERE room_id = ? AND status = 'active' AND start_time < ? AND end_time > ?",
        (booking.room_id, booking.end_time.isoformat(), booking.start_time.isoformat())
    ).fetchone()

    if overlapping:
        conn.close()
        raise HTTPException(status_code=409, detail="Время уже занято")

    # Создание бронирования
    c.execute(
        "INSERT INTO bookings (room_id, user_name, start_time, end_time, status) VALUES (?, ?, ?, ?, 'active')",
        (booking.room_id, booking.user_name, booking.start_time.isoformat(), booking.end_time.isoformat())
    )
    conn.commit()
    booking_id = c.lastrowid
    conn.close()

    return BookingResponse(
        id=booking_id,
        room_id=booking.room_id,
        user_name=booking.user_name,
        start_time=booking.start_time,
        end_time=booking.end_time,
        status="active"
    )

@app.delete("/bookings/{booking_id}")
def cancel_booking(booking_id: int):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
    if c.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=404, detail="Бронирование не найдено")
    conn.commit()
    conn.close()
    return {"message": "Бронирование отменено"}

@app.get("/rooms/{room_id}/bookings")
def get_room_bookings(room_id: int, date: str):
    try:
        target_date = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Неверный формат даты. Используйте ГГГГ-ММ-ДД")
    start = target_date.replace(hour=0, minute=0, second=0).isoformat()
    end = target_date.replace(hour=23, minute=59, second=59).isoformat()
    conn = get_db()
    c = conn.cursor()
    rows = c.execute(
        "SELECT * FROM bookings WHERE room_id = ? AND start_time >= ? AND end_time <= ?",
        (room_id, start, end)
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]

# --- Поиск свободных комнат ---
@app.get("/rooms/available")
def get_available_rooms(start: str, end: str, capacity: Optional[int] = None):
    try:
        start_time = datetime.fromisoformat(start)
        end_time = datetime.fromisoformat(end)
    except ValueError:
        raise HTTPException(status_code=400, detail="Неверный формат даты. Используйте ГГГГ-ММ-ДДTЧЧ:ММ:СС")
    if start_time >= end_time:
        raise HTTPException(status_code=400, detail="Время начала должно быть раньше времени окончания")
    conn = get_db()
    c = conn.cursor()
    query = """
        SELECT * FROM rooms 
        WHERE id NOT IN (
            SELECT room_id FROM bookings 
            WHERE status = 'active' 
            AND start_time < ? AND end_time > ?
        )
    """
    params = [end_time.isoformat(), start_time.isoformat()]
    if capacity is not None:
        query += " AND capacity >= ?"
        params.append(capacity)
    rows = c.execute(query, params).fetchall()
    conn.close()
    return [dict(row) for row in rows]

# --- Интерфейс (главная страница) ---
@app.get("/", response_class=HTMLResponse)
def read_root():
    with open("index.html", encoding="utf-8") as f:
        return f.read()