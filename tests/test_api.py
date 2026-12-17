"""Требуют запущенной БД с малым наполнением (python -m scripts.seed small)."""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.fixture(scope="module")
def auth():
    r = client.post("/api/login", json={"username": "demo", "password": "demo"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_list_requires_authorization():
    assert client.get("/api/tickets").status_code == 401


def test_login_with_wrong_password_returns_401():
    assert client.post("/api/login", json={"username": "demo", "password": "x"}).status_code == 401


def test_list_returns_requested_page(auth):
    r = client.get("/api/tickets?page=1&size=20", headers=auth)
    assert r.status_code == 200
    assert len(r.json()["items"]) == 20 and "total" in r.json()


def test_list_rejects_bad_status(auth):
    assert client.get("/api/tickets?status=bogus", headers=auth).status_code == 422


def test_card_not_found(auth):
    assert client.get("/api/tickets/99999999", headers=auth).status_code == 404


def test_card_has_comments_and_reaction_fields(auth):
    r = client.get("/api/tickets/1", headers=auth)
    assert r.status_code == 200
    assert {"comments", "reaction_minutes", "norm_violated"} <= set(r.json())


def test_create_ticket_unknown_category_returns_404(auth):
    r = client.post("/api/tickets", json={"title": "t", "body": "b", "category_id": 9999}, headers=auth)
    assert r.status_code == 404


def test_summary_fields(auth):
    r = client.get("/api/summary", headers=auth)
    assert r.status_code == 200
    assert {"by_category", "open_total", "violated_share"} <= set(r.json())
