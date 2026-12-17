import base64
import hashlib
import hmac
import json
import os

from fastapi import Cookie, Header, HTTPException

from app import config  # noqa: F401  (загружает .env)

SALT = "oksp2026"
SECRET = os.getenv("SECRET_KEY", "changeme").encode()


def hash_password(password: str) -> str:
    return hashlib.sha256((SALT + password).encode()).hexdigest()


def _sign(payload: str) -> str:
    return hmac.new(SECRET, payload.encode(), hashlib.sha256).hexdigest()


def create_session(user: dict) -> str:
    """Токен без состояния на сервере: работает при любом числе рабочих процессов."""
    data = {"id": user["id"], "username": user["username"], "is_staff": user["is_staff"]}
    payload = base64.urlsafe_b64encode(json.dumps(data).encode()).decode()
    return payload + "." + _sign(payload)


def current_user(authorization: str | None = Header(default=None), session: str | None = Cookie(default=None)):
    token = session
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:]
    if not token or "." not in token:
        raise HTTPException(status_code=401, detail="unauthorized")
    payload, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(sig, _sign(payload)):
        raise HTTPException(status_code=401, detail="unauthorized")
    try:
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        raise HTTPException(status_code=401, detail="unauthorized")
