import os
import tempfile
from datetime import date, timedelta

os.environ["SHELFLIFE_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.parser import find_date, parse_receipt_text
from app.recipes import suggest
from app.shelf_life import find_canonical

RECEIPT = """FRESH MART
Date: 01/12/2026
AMUL BTR 500G   275.00
MILK 1L x2   120.00
TOMATO 1kg 40.00
BREAD EXP 05/12/2026 45.00
SUBTOTAL 480.00
TOTAL 480.00
"""


def test_find_date_formats():
    assert find_date("EXP 05/12/2026")[0] == date(2026, 12, 5)
    assert find_date("best before 5 Dec 2026")[0] == date(2026, 12, 5)
    assert find_date("EXP 12/2026")[0] == date(2026, 12, 31)
    assert find_date("EXP DEC 2026")[0] == date(2026, 12, 31)
    assert find_date("45.50") is None
    assert find_date("market 2026") is None


def test_canonical_names():
    assert find_canonical("amul butter") == "butter"
    assert find_canonical("tomatoes") == "tomato"
    assert find_canonical("fresh dahi") == "yogurt"
    assert find_canonical("detergent") is None


def test_parse_receipt():
    out = parse_receipt_text(RECEIPT, today=date(2026, 12, 1))
    names = [i["name"] for i in out["items"]]
    assert names == ["Butter", "Milk", "Tomato", "Bread"]
    by = {i["name"]: i for i in out["items"]}
    assert by["Milk"]["quantity"] == 2
    assert by["Bread"]["expiry_date"] == "2026-12-05"
    assert by["Bread"]["expiry_source"] == "printed"
    assert by["Butter"]["expiry_source"] == "estimated"
    assert by["Butter"]["purchase_date"] == "2026-12-01"


def test_expiry_on_next_line():
    out = parse_receipt_text("YOGURT 40.00\nEXP 10/12/2026", today=date(2026, 12, 1))
    assert out["items"][0]["expiry_date"] == "2026-12-10"


def test_empty_text():
    assert parse_receipt_text("", today=date(2026, 12, 1))["items"] == []


def test_recipes_need_expiring_item():
    assert suggest([], ["egg", "onion"]) == []
    res = suggest(["paneer"], ["onion", "tomato"])
    assert res[0]["name"] == "Paneer bhurji" and res[0]["missing"] == []


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def test_full_flow(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    parsed = client.post("/api/parse", json={"text": RECEIPT}).json()
    assert len(parsed["items"]) == 4

    soon = (date.today() + timedelta(days=2)).isoformat()
    payload = [
        {"name": "Milk", "quantity": 2, "expiry_date": soon},
        {"name": "Paneer", "expiry_date": soon},
        {"name": "Onion"},
        {"name": "Tomato", "expiry_date": soon},
    ]
    r = client.post("/api/items", json=payload)
    assert r.status_code == 201 and r.json()["saved"] == 4

    items = client.get("/api/items").json()
    onion = next(i for i in items if i["name"] == "Onion")
    assert onion["days_left"] == 30 and onion["urgency"] == "ok"
    paneer = next(i for i in items if i["name"] == "Paneer")
    assert paneer["urgency"] == "urgent"

    recipes = client.get("/api/recipes").json()
    assert any(rec["name"] == "Paneer bhurji" for rec in recipes)

    assert client.post(f"/api/items/{paneer['id']}/used").status_code == 200
    assert client.post(f"/api/items/{paneer['id']}/used").status_code == 404
    milk = next(i for i in items if i["name"] == "Milk")
    assert client.post(f"/api/items/{milk['id']}/wasted").status_code == 200
    stats = client.get("/api/stats").json()
    assert stats["used"] == 1 and stats["wasted"] == 2 and stats["saved_rate"] == 33
    assert client.delete(f"/api/items/{onion['id']}").status_code == 200
    assert client.delete(f"/api/items/{onion['id']}").status_code == 404


def test_validation_errors(client):
    assert client.post("/api/items", json=[]).status_code == 422
    assert client.post("/api/items", json=[{"name": "Milk", "expiry_date": "nope"}]).status_code == 422
    assert client.get("/api/items?status=bogus").status_code == 422
    assert client.get("/api/stats?month=2026-13").status_code == 422
    assert client.post("/api/scan", files={"file": ("x.jpg", b"", "image/jpeg")}).status_code == 400


def test_scan_bad_image(client):
    r = client.post("/api/scan", files={"file": ("x.jpg", b"not an image", "image/jpeg")})
    assert r.status_code in (400, 503)


def test_homepage(client):
    r = client.get("/")
    assert r.status_code == 200 and "ShelfLife" in r.text
