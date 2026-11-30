"""Uji pemesanan kursi, siklus status, kedaluwarsa hold, dan uji balapan (double-booking)."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend import booking, config, db, seed
from backend.main import app


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    """Setiap uji memakai berkas SQLite baru agar bersih dan terisolasi."""
    db_file = tmp_path / "test_seatpov.db"
    monkeypatch.setattr(config, "SQLITE_PATH", db_file)
    monkeypatch.setattr(config, "DEMO_SOLD", False)
    db.init()
    seed.ensure(force=True)
    return db_file


@pytest.fixture()
def client(isolated_db):
    return TestClient(app)


def _first_future_showtime(client: TestClient) -> int:
    r = client.get("/api/movies")
    assert r.status_code == 200
    data = r.json()
    for m in data["movies"]:
        for st in m["showtimes"]:
            if not st["is_past"]:
                return st["id"]
    next_date = data["dates"][1]["date"]
    r2 = client.get(f"/api/movies?date={next_date}")
    return r2.json()["movies"][0]["showtimes"][0]["id"]


def test_health_and_security_headers(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]


def test_movies_and_showtime_seats(client):
    r = client.get("/api/movies")
    assert r.status_code == 200
    movies = r.json()["movies"]
    assert len(movies) >= 2
    assert any(m["id"] == "bbb" for m in movies)

    st_id = _first_future_showtime(client)
    s = client.get(f"/api/showtimes/{st_id}/seats")
    assert s.status_code == 200
    body = s.json()
    assert body["counts"]["total"] == 138
    assert body["counts"]["blocked"] == 5
    assert body["counts"]["available"] == 133


def test_full_booking_flow_hold_confirm_pay_ticket(client):
    st_id = _first_future_showtime(client)

    # 1. Hold 2 kursi
    h = client.post(f"/api/showtimes/{st_id}/hold", json={"seats": ["e10", "E11"]})
    assert h.status_code == 200, h.text
    hold_data = h.json()
    assert hold_data["seats"] == ["E10", "E11"]
    assert hold_data["total"] == hold_data["price"] * 2
    hold_id = hold_data["hold_id"]
    token = hold_data["hold_token"]

    # Kursi sekarang berstatus held di denah
    smap = client.get(f"/api/showtimes/{st_id}/seats").json()
    e_row = next(r for r in smap["rows"] if r["row"] == "E")
    st_e10 = next(x["status"] for x in e_row["seats"] if x["id"] == "E10")
    assert st_e10 == "held"

    # 2. Konfirmasi data pemesan
    c = client.post("/api/bookings", json={
        "hold_id": hold_id,
        "hold_token": token,
        "customer_name": "Budi Santoso",
        "customer_email": "budi@example.com",
    })
    assert c.status_code == 200, c.text
    bdata = c.json()
    assert bdata["status"] == "pending"
    code = bdata["code"]
    assert code.startswith("SP") and len(code) == 10

    # 3. Bayar simulasi (idempoten bila dipanggil dua kali)
    p = client.post(f"/api/bookings/{code}/pay", json={"hold_token": token, "pay_method": "QRIS (Simulasi)"})
    assert p.status_code == 200
    assert p.json()["status"] == "paid"
    p2 = client.post(f"/api/bookings/{code}/pay", json={"hold_token": token})
    assert p2.status_code == 200 and p2.json()["status"] == "paid"

    # 4. Ambil tiket publik (email disamarkan)
    t = client.get(f"/api/bookings/{code}")
    assert t.status_code == 200
    tdata = t.json()
    assert tdata["status"] == "paid"
    assert tdata["seats"] == ["E10", "E11"]
    assert tdata["customer_email"] == "b***@example.com"


def test_double_booking_sequential_rejected(client):
    st_id = _first_future_showtime(client)
    r1 = client.post(f"/api/showtimes/{st_id}/hold", json={"seats": ["F8", "F9"]})
    assert r1.status_code == 200

    # Orang kedua mencoba menahan F9 + F10 -> seluruh transaksi ditolak (F10 tetap bebas)
    r2 = client.post(f"/api/showtimes/{st_id}/hold", json={"seats": ["F9", "F10"]})
    assert r2.status_code == 409
    assert "F9" in r2.json()["seats"]

    # F10 masih harus bisa dipesan sendiri
    r3 = client.post(f"/api/showtimes/{st_id}/hold", json={"seats": ["F10"]})
    assert r3.status_code == 200


def test_concurrent_double_booking_race(isolated_db):
    """10 pemesan memperebutkan kursi G10 pada jam tayang yang sama secara bersamaan (multi-thread).
    Tepat 1 yang boleh menang; 9 lainnya wajib gagal dengan BookingError 409."""
    c0 = db.connect()
    st = c0.one("SELECT id FROM showtimes WHERE starts_at > ? ORDER BY starts_at LIMIT 1", (db.now(),))
    c0.close()
    st_id = st["id"]

    def worker(_i: int):
        conn = db.connect()
        try:
            booking.hold(conn, st_id, ["G10"])
            return 200
        except booking.BookingError as e:
            return e.status
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(worker, range(10)))

    assert results.count(200) == 1
    assert results.count(409) == 9


def test_hold_expiration_releases_seat(client, monkeypatch):
    st_id = _first_future_showtime(client)
    t0 = db.now()
    monkeypatch.setattr(db, "now", lambda: t0)

    r1 = client.post(f"/api/showtimes/{st_id}/hold", json={"seats": ["D7"]})
    assert r1.status_code == 200
    hold_id = r1.json()["hold_id"]
    token = r1.json()["hold_token"]

    # Majukan waktu melewati HOLD_TTL (300 dtk)
    monkeypatch.setattr(db, "now", lambda: t0 + config.HOLD_TTL + 5)

    # Pemesan lama yang mencoba konfirmasi mendapat 410 Gone
    c = client.post("/api/bookings", json={
        "hold_id": hold_id,
        "hold_token": token,
        "customer_name": "Telat",
        "customer_email": "telat@example.com",
    })
    assert c.status_code == 410

    # Pemesan baru sekarang bisa menahan kursi D7
    r2 = client.post(f"/api/showtimes/{st_id}/hold", json={"seats": ["D7"]})
    assert r2.status_code == 200


def test_release_hold_and_wrong_token_rejected(client):
    st_id = _first_future_showtime(client)
    r = client.post(f"/api/showtimes/{st_id}/hold", json={"seats": ["H5"]})
    hold_id = r.json()["hold_id"]
    token = r.json()["hold_token"]

    # Token salah ditolak 403
    bad = client.delete(f"/api/holds/{hold_id}?token=token-palsu")
    assert bad.status_code == 403

    # Token benar berhasil melepas kursi
    ok = client.delete(f"/api/holds/{hold_id}", headers={"X-Hold-Token": token})
    assert ok.status_code == 200

    # Kursi H5 bisa ditahan lagi
    r2 = client.post(f"/api/showtimes/{st_id}/hold", json={"seats": ["H5"]})
    assert r2.status_code == 200
