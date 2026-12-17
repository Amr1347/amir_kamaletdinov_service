import hashlib
import secrets

from fastapi import Cookie, Header, HTTPException

SALT = "oksp2026"
SESSIONS: dict[str, dict] = {}


def hash_password(password: str) -> str:
    return hashlib.sha256((SALT + password).encode()).hexdigest()


def create_session(user: dict) -> str:
    token = secrets.token_hex(16)
    SESSIONS[token] = {"id": user["id"], "username": user["username"], "is_staff": user["is_staff"]}
    return token


def current_user(authorization: str | None = Header(default=None), session: str | None = Cookie(default=None)):
    token = session
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:]
    user = SESSIONS.get(token) if token else None
    if not user:
        raise HTTPException(status_code=401, detail="unauthorized")
    return user
