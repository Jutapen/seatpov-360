"""Uji keamanan dan alur API. Jalankan:  python -m pytest -v
Hasilnya bisa dipakai sebagai bukti pengujian di laporan."""
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from backend.main import KEY_HITS, MEDIA, RATE, SECRET, app

client = TestClient(app)
pytestmark = pytest.mark.skipif(
    not (MEDIA / "master.m3u8").exists(), reason="Jalankan media/make_hls.sh dulu"
)


@pytest.fixture(autouse=True)
def reset_counters():
    RATE.clear()
    KEY_HITS.clear()


def new_token(seat="A9"):
    r = client.post("/api/session", json={"seat": seat})
    assert r.status_code == 200
    return r.json()["token"]


def test_layout_seat_count():
    rows = client.get("/api/seats").json()["rows"]
    seats = [s for r in rows for s in r["seats"]]
    assert len(seats) == 138
    assert sum(s["sold"] for s in seats) == 5


def test_unknown_seat_404():
    assert client.post("/api/session", json={"seat": "Z99"}).status_code == 404


def test_sold_seat_409():
    assert client.post("/api/session", json={"seat": "B9"}).status_code == 409


def test_master_playlist_has_three_qualities():
    t = new_token()
    r = client.get(f"/hls/{t}/master.m3u8")
    assert r.status_code == 200
    for q in ("240p", "480p", "720p"):
        assert f"{q}/index.m3u8" in r.text


def test_variant_playlist_points_to_key():
    t = new_token()
    r = client.get(f"/hls/{t}/480p/index.m3u8")
    assert r.status_code == 200 and 'METHOD=AES-128' in r.text and '../key' in r.text


@pytest.mark.parametrize("path", ["master.m3u8", "480p/index.m3u8", "480p/seg_000.ts", "key"])
def test_no_token_forbidden(path):
    assert client.get(f"/hls/bukan-token/{path}").status_code == 403


def test_tampered_token_forbidden():
    t = new_token()
    bad = t[:-3] + ("AAA" if not t.endswith("AAA") else "BBB")
    assert client.get(f"/hls/{bad}/master.m3u8").status_code == 403


def test_expired_token_forbidden():
    now = int(time.time())
    t = jwt.encode({"sub": "X", "seat": "A9", "iat": now - 100, "exp": now - 10}, SECRET, algorithm="HS256")
    assert client.get(f"/hls/{t}/master.m3u8").status_code == 403


def test_token_signed_with_wrong_secret_forbidden():
    now = int(time.time())
    t = jwt.encode({"sub": "X", "seat": "A9", "exp": now + 600}, "kunci-palsu", algorithm="HS256")
    assert client.get(f"/hls/{t}/key").status_code == 403


def test_key_with_valid_token_is_16_bytes():
    t = new_token()
    r = client.get(f"/hls/{t}/key")
    assert r.status_code == 200 and len(r.content) == 16


def test_key_rate_limit():
    t = new_token()
    codes = [client.get(f"/hls/{t}/key").status_code for _ in range(205)]
    assert codes[0] == 200 and codes[-1] == 429


def test_key_file_not_downloadable_as_static_file():
    t = new_token()
    assert client.get(f"/hls/{t}/enc.key").status_code == 404


@pytest.mark.parametrize("evil", ["../../backend/main.py", "..%2F..%2Fbackend%2Fmain.py", "%2e%2e/%2e%2e/backend/main.py"])
def test_path_traversal_blocked(evil):
    t = new_token()
    r = client.get(f"/hls/{t}/{evil}")
    assert r.status_code in (403, 404) and "SECRET" not in r.text


def test_session_rate_limit():
    codes = [client.post("/api/session", json={"seat": "A9"}).status_code for _ in range(31)]
    assert codes[:30] == [200] * 30 and codes[30] == 429
