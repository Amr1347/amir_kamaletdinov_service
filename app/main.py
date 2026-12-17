from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import rules
from app.auth import create_session, current_user, hash_password
from app import notify
from app.config import SUMMARY_MODE
from app.db import get_conn
from app.summary import summary_loop, summary_sql

app = FastAPI(title="Сервис заявок (amir_kamaletdinov)")
STATIC = Path(__file__).parent / "static"


class LoginIn(BaseModel):
    username: str
    password: str


class TicketIn(BaseModel):
    title: str
    body: str
    category_id: int


class CommentIn(BaseModel):
    body: str


class StatusIn(BaseModel):
    status: str


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.post("/api/login")
def login(data: LoginIn, response: Response):
    with get_conn() as conn:
        user = conn.execute("SELECT * FROM users WHERE username=%s", (data.username,)).fetchone()
    if not user or user["password_hash"] != hash_password(data.password):
        raise HTTPException(401, "bad credentials")
    token = create_session(user)
    response.set_cookie("session", token, httponly=True)
    return {"token": token, "username": user["username"], "is_staff": user["is_staff"]}


@app.get("/api/categories")
def categories(user=Depends(current_user)):
    with get_conn() as conn:
        return conn.execute("SELECT id, name, norm_minutes FROM categories ORDER BY id").fetchall()


@app.get("/api/tickets")
def list_tickets(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                 status: str | None = None, category_id: int | None = None, user=Depends(current_user)):
    if status is not None and status not in rules.STATUSES:
        raise HTTPException(422, "bad status")
    where, params = [], []
    if status:
        where.append("t.status=%s"); params.append(status)
    if category_id:
        where.append("t.category_id=%s"); params.append(category_id)
    cond = ("WHERE " + " AND ".join(where)) if where else ""
    with get_conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS c FROM tickets t {cond}", params).fetchone()["c"]
        items = conn.execute(
            f"""SELECT t.id, t.title, t.status, t.created_at, t.first_response_at,
                       c.name AS category, u.username AS author
                FROM tickets t JOIN categories c ON c.id=t.category_id JOIN users u ON u.id=t.user_id
                {cond} ORDER BY t.id DESC LIMIT %s OFFSET %s""",
            params + [size, (page - 1) * size]).fetchall()
    return {"items": items, "total": total, "page": page, "size": size}


@app.get("/api/tickets/{ticket_id}")
def get_ticket(ticket_id: int, user=Depends(current_user)):
    with get_conn() as conn:
        t = conn.execute(
            """SELECT t.*, c.name AS category, c.norm_minutes, u.username AS author
               FROM tickets t JOIN categories c ON c.id=t.category_id JOIN users u ON u.id=t.user_id
               WHERE t.id=%s""", (ticket_id,)).fetchone()
        if not t:
            raise HTTPException(404, "ticket not found")
        t["comments"] = conn.execute(
            """SELECT cm.id, cm.body, cm.created_at, u.username, u.is_staff
               FROM comments cm JOIN users u ON u.id=cm.user_id
               WHERE cm.ticket_id=%s ORDER BY cm.created_at""", (ticket_id,)).fetchall()
    t["reaction_minutes"] = rules.reaction_minutes(t["created_at"], t["first_response_at"])
    t["norm_violated"] = rules.is_norm_violated(t["created_at"], t["first_response_at"], t["norm_minutes"], datetime.now())
    return t


@app.post("/api/tickets", status_code=201)
def create_ticket(data: TicketIn, user=Depends(current_user)):
    with get_conn() as conn:
        if not conn.execute("SELECT 1 FROM categories WHERE id=%s", (data.category_id,)).fetchone():
            raise HTTPException(404, "category not found")
        row = conn.execute(
            """INSERT INTO tickets (title, body, category_id, user_id, created_at)
               VALUES (%s,%s,%s,%s,%s) RETURNING *""",
            (data.title, data.body, data.category_id, user["id"], datetime.now())).fetchone()
    notify.on_ticket_created(row["id"])  # после фиксации транзакции
    return row


@app.post("/api/tickets/{ticket_id}/comments", status_code=201)
def add_comment(ticket_id: int, data: CommentIn, user=Depends(current_user)):
    now = datetime.now()
    with get_conn() as conn:
        t = conn.execute("SELECT * FROM tickets WHERE id=%s", (ticket_id,)).fetchone()
        if not t:
            raise HTTPException(404, "ticket not found")
        c = conn.execute(
            "INSERT INTO comments (ticket_id, user_id, body, created_at) VALUES (%s,%s,%s,%s) RETURNING *",
            (ticket_id, user["id"], data.body, now)).fetchone()
        if user["is_staff"] and t["first_response_at"] is None:
            conn.execute("UPDATE tickets SET first_response_at=%s WHERE id=%s", (now, ticket_id))
    return c


@app.patch("/api/tickets/{ticket_id}/status")
def change_status(ticket_id: int, data: StatusIn, user=Depends(current_user)):
    if data.status not in rules.STATUSES:
        raise HTTPException(422, "bad status")
    with get_conn() as conn:
        t = conn.execute("SELECT * FROM tickets WHERE id=%s", (ticket_id,)).fetchone()
        if not t:
            raise HTTPException(404, "ticket not found")
        if not rules.can_transition(t["status"], data.status):
            raise HTTPException(422, "transition not allowed")
        return conn.execute("UPDATE tickets SET status=%s WHERE id=%s RETURNING *", (data.status, ticket_id)).fetchone()


@app.get("/api/summary")
def summary(user=Depends(current_user)):
    now = datetime.now()
    with get_conn() as conn:
        return summary_loop(conn, now) if SUMMARY_MODE == "loop" else summary_sql(conn, now)
