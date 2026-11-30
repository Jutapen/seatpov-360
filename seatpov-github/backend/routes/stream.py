"""Rute modul Keamanan & Distribusi (HLS terenkripsi + token sesi JWT + audit log)."""
import json
import time
import uuid
from collections import defaultdict, deque

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import booking, config, db
from ..layout import ALL_SEATS, BLOCKED, ROWS, normalize, row_cols

router = APIRouter()

AUDIT_LOG = config.BASE / "backend" / "issued.jsonl"
SESSION_LIMIT = (30, 60)   # maks 30 sesi per 60 detik per IP
KEY_LIMIT = 200            # maks pengambilan kunci per token
ALLOWED_EXT = {".m3u8", ".ts"}
NO_CACHE = {"Cache-Control": "no-store"}
SEG_CACHE = {"Cache-Control": "private, max-age=3600"}

RATE: dict[str, deque] = defaultdict(deque)
KEY_HITS: dict[str, int] = defaultdict(int)


class SessionReq(BaseModel):
    seat: str
    showtime_id: int | None = None
    hold_token: str | None = None


def check_rate(ip: str) -> None:
    limit, window = SESSION_LIMIT
    now = time.time()
    q = RATE[ip]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Terlalu banyak permintaan, coba lagi sebentar")
    q.append(now)


def verify(token: str) -> dict:
    try:
        return jwt.decode(token, config.SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(403, "Token tidak valid atau kedaluwarsa")


def _resolve_media_dir(hls_id: str | None):
    """Mendukung struktur multi-film (media/out/<id>/) maupun satu film (media/out/)."""
    if hls_id and (config.MEDIA / hls_id / "master.m3u8").is_file():
        return config.MEDIA / hls_id
    if (config.MEDIA / "master.m3u8").is_file():
        return config.MEDIA
    for sub in sorted(config.MEDIA.iterdir()) if config.MEDIA.is_dir() else []:
        if sub.is_dir() and (sub / "master.m3u8").is_file():
            return sub
    return config.MEDIA


def _resolve_key(hls_id: str | None) -> bytes | None:
    if hls_id:
        k = config.stream_key(hls_id)
        if k:
            return k
    d = _resolve_media_dir(hls_id)
    kf = d / "enc.key"
    return kf.read_bytes() if kf.is_file() else None


@router.get("/api/seats")
def seats_legacy():
    """Kompatibilitas mundur dengan prototype awal & test_security.py (138 kursi, 5 sold)."""
    return {
        "rows": [
            {"row": r, "seats": [{"id": f"{r}{c}", "col": c, "sold": f"{r}{c}" in BLOCKED} for c in row_cols(r)]}
            for r in ROWS
        ]
    }


@router.post("/api/session")
def create_session(req: SessionReq, request: Request, c: db.Conn = Depends(db.get_conn)):
    """Keamanan: sesi menonton trailer. Token JWT berumur pendek + ID penonton untuk watermark."""
    ip = request.client.host if request.client else "?"
    check_rate(ip)
    seat = normalize(req.seat)
    if seat not in ALL_SEATS:
        raise HTTPException(404, "Kursi tidak ditemukan")
    if seat in BLOCKED:
        raise HTTPException(409, "Kursi tidak tersedia")

    hls_id = "bbb"
    if req.showtime_id is not None:
        try:
            st = booking.get_showtime(c, req.showtime_id)
            hls_id = st.get("hls_id") or "bbb"
            with c.tx():
                booking.release_expired(c)
            row = c.one(
                "SELECT b.status, b.token_hash FROM booking_seats bs "
                "JOIN bookings b ON b.id = bs.booking_id WHERE bs.showtime_id = ? AND bs.seat_id = ?",
                (req.showtime_id, seat),
            )
            if row:
                if row["status"] == "paid":
                    raise HTTPException(409, "Kursi sudah terjual")
                if not req.hold_token or booking.hash_token(req.hold_token) != row["token_hash"]:
                    raise HTTPException(409, "Kursi sedang ditahan pemesan lain")
        except booking.BookingError as e:
            raise HTTPException(e.status, e.msg)

    now = int(time.time())
    viewer = uuid.uuid4().hex[:6].upper()
    token = jwt.encode(
        {"sub": viewer, "seat": seat, "hls": hls_id, "iat": now, "exp": now + config.STREAM_TTL},
        config.SECRET,
        algorithm="HS256",
    )

    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"viewer": viewer, "seat": seat, "showtime_id": req.showtime_id, "ip": ip, "ts": now}) + "\n")
    try:
        with c.tx():
            c.execute(
                "INSERT INTO stream_sessions (viewer_id, showtime_id, seat_id, ip, created_at) VALUES (?,?,?,?,?)",
                (viewer, req.showtime_id, seat, ip, now),
            )
    except Exception:
        pass

    return {
        "viewer_id": viewer,
        "seat": seat,
        "token": token,
        "expires_in": config.STREAM_TTL,
        "master_url": f"/hls/{token}/master.m3u8",
    }


@router.get("/hls/{token}/{path:path}")
def hls(token: str, path: str):
    """Distribusi: playlist dan segmen HLS. Keamanan: kunci AES hanya untuk token valid."""
    claims = verify(token)
    hls_id = claims.get("hls")
    if path == "key":
        KEY_HITS[token] += 1
        if KEY_HITS[token] > KEY_LIMIT:
            raise HTTPException(429, "Terlalu banyak permintaan kunci")
        key_bytes = _resolve_key(hls_id)
        if not key_bytes:
            raise HTTPException(404, "Kunci belum dibuat, jalankan media/make_hls.sh")
        return Response(key_bytes, media_type="application/octet-stream", headers=NO_CACHE)

    media_dir = _resolve_media_dir(hls_id).resolve()
    f = (media_dir / path).resolve()
    if media_dir not in f.parents or f.suffix not in ALLOWED_EXT or not f.is_file():
        raise HTTPException(404, "Tidak ditemukan")
    if f.suffix == ".m3u8":
        return FileResponse(f, media_type="application/vnd.apple.mpegurl", headers=NO_CACHE)
    return FileResponse(f, media_type="video/mp2t", headers=SEG_CACHE)
