"""Uji autentikasi pengguna, promo booking (SEATBARU, POVDANA, WEEKPOV), dan jadwal otomatis WIB."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend import config, db, seed
from backend.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_auth_promo.db"
    monkeypatch.setattr(config, "SQLITE_PATH", db_file)
    monkeypatch.setattr(config, "DEMO_SOLD", False)
    db.init()
    seed.ensure(force=True)
    return TestClient(app)


def _future_showtime(client: TestClient):
    mv = client.get("/api/movies").json()
    for m in mv["movies"]:
        for st in m["showtimes"]:
            if not st["is_past"]:
                return st
    nxt = client.get(f"/api/movies?date={mv['dates'][1]['date']}").json()
    return nxt["movies"][0]["showtimes"][0]


def test_register_login_demo_and_ticket_history(client):
    # Register baru
    r = client.post("/api/auth/register", json={"name": "Siti Rahma", "email": "siti@example.com", "password": "secret123"})
    assert r.status_code == 200
    token = r.json()["token"]
    assert r.json()["user"]["email"] == "siti@example.com"

    # Email duplikat ditolak 409
    dup = client.post("/api/auth/register", json={"name": "Siti 2", "email": "siti@example.com", "password": "secret123"})
    assert dup.status_code == 409

    # Password salah ditolak 401
    bad = client.post("/api/auth/login", json={"email": "siti@example.com", "password": "salah"})
    assert bad.status_code == 401

    # Login benar
    ok = client.post("/api/auth/login", json={"email": "siti@example.com", "password": "secret123"})
    assert ok.status_code == 200

    # 1-klik demo login
    demo = client.post("/api/auth/demo")
    assert demo.status_code == 200 and demo.json()["user"]["email"] == "demo@seatpov.id"

    # Pesan tiket sebagai user login -> tersimpan di /api/auth/me/tickets
    st = _future_showtime(client)
    h = client.post(f"/api/showtimes/{st['id']}/hold", json={"seats": ["E8", "E9"]}).json()
    headers = {"Authorization": f"Bearer {token}"}
    c = client.post("/api/bookings", headers=headers, json={
        "hold_id": h["hold_id"], "hold_token": h["hold_token"],
        "customer_name": "Siti Rahma", "customer_email": "siti@example.com",
        "promo_code": "SEATBARU", "pay_method": "DANA", "service_fee": 4000,
    })
    assert c.status_code == 200, c.text
    bdata = c.json()
    assert bdata["promo_code"] == "SEATBARU"
    assert bdata["discount"] == 10000
    assert bdata["final_total"] == h["total"] - 10000 + 4000

    p = client.post(f"/api/bookings/{bdata['code']}/pay", headers=headers, json={
        "hold_token": h["hold_token"], "pay_method": "DANA", "service_fee": 4000,
    })
    assert p.status_code == 200 and p.json()["status"] == "paid"

    hist = client.get("/api/auth/me/tickets", headers=headers)
    assert hist.status_code == 200
    codes = [t["code"] for t in hist.json()["tickets"]]
    assert bdata["code"] in codes

    # SEATBARU hanya untuk pemesanan pertama akun ini
    h2 = client.post(f"/api/showtimes/{st['id']}/hold", json={"seats": ["E12", "E13"]}).json()
    again = client.post(f"/api/holds/{h2['hold_id']}/promo", headers=headers, json={
        "hold_token": h2["hold_token"], "promo_code": "SEATBARU", "pay_method": "DANA",
    })
    assert again.status_code == 422


def test_promo_rules_min_spend_dana_and_weekday(tmp_path, monkeypatch):
    # Atur jam ke Senin 30 Nov 2026 11:00 WIB -> jam tayang 13:00 valid untuk WEEKPOV
    mon_11 = int(datetime(2026, 11, 30, 11, 0, tzinfo=config.WIB).timestamp())
    monkeypatch.setattr(db, "now", lambda: mon_11)
    db_file = tmp_path / "promo_rules.db"
    monkeypatch.setattr(config, "SQLITE_PATH", db_file)
    monkeypatch.setattr(config, "DEMO_SOLD", False)
    db.init()
    seed.ensure(force=True)
    c = TestClient(app)

    promos = c.get("/api/promos").json()["promos"]
    assert {p["code"] for p in promos} == {"SEATBARU", "POVDANA", "WEEKPOV"}

    mv = c.get("/api/movies").json()
    assert mv["today_wib"] == "2026-11-30"
    st_13 = next(s for s in mv["movies"][0]["showtimes"] if s["time"] == "13:00")
    st_19 = next(s for s in mv["movies"][0]["showtimes"] if s["time"] == "19:00")

    # 1 kursi (50rb) gagal SEATBARU (min 75rb), tapi lulus WEEKPOV (Senin 13:00)
    h1 = c.post(f"/api/showtimes/{st_13['id']}/hold", json={"seats": ["F8"]}).json()
    r_fail = c.post(f"/api/holds/{h1['hold_id']}/promo", json={
        "hold_token": h1["hold_token"], "promo_code": "SEATBARU", "pay_method": "DANA",
    })
    assert r_fail.status_code == 422

    r_week = c.post(f"/api/holds/{h1['hold_id']}/promo", json={
        "hold_token": h1["hold_token"], "promo_code": "WEEKPOV", "pay_method": "QRIS",
    })
    assert r_week.status_code == 200 and r_week.json()["discount"] == 10000

    # 2 kursi pada 19:00 (100rb): gagal WEEKPOV (jam 19:00), gagal POVDANA dgn QRIS, lulus POVDANA dgn DANA (15% = 15rb)
    h2 = c.post(f"/api/showtimes/{st_19['id']}/hold", json={"seats": ["C3", "C4"]}).json()
    assert c.post(f"/api/holds/{h2['hold_id']}/promo", json={
        "hold_token": h2["hold_token"], "promo_code": "WEEKPOV", "pay_method": "DANA",
    }).status_code == 422

    assert c.post(f"/api/holds/{h2['hold_id']}/promo", json={
        "hold_token": h2["hold_token"], "promo_code": "POVDANA", "pay_method": "QRIS",
    }).status_code == 422

    ok_dana = c.post(f"/api/holds/{h2['hold_id']}/promo", json={
        "hold_token": h2["hold_token"], "promo_code": "POVDANA", "pay_method": "DANA",
    })
    assert ok_dana.status_code == 200 and ok_dana.json()["discount"] == 15000
