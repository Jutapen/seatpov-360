"""SeatPOV 360 - backend FastAPI utama.

Menggabungkan 4 modul Sistem Multimedia:
  1. Akuisisi & Pengolahan: katalog film, jadwal, denah kursi 138 kursi via API (/api/movies, /api/showtimes/{id}/seats)
  2. Kompresi: melayani multi-rendisi HLS (240p/480p/720p) dan poster WebP hasil ingest.py
  3. Distribusi: streaming adaptif HLS (/hls/{token}/...) dengan pengaturan cache segmen
  4. Keamanan: JWT berumur pendek, kunci AES-128 terproteksi token, batas laju, log audit,
     header keamanan HTTP, dan transaksi database anti double-booking.

Jalankan lokal:  uvicorn backend.main:app --reload
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from . import config, db, seed
from .layout import ALL_SEATS, BLOCKED, ROWS, row_cols
from .routes import auth, bookings, movies, stream

# Ekspor ulang simbol agar test_security.py lama tetap berjalan tanpa diubah
MEDIA = config.MEDIA
FRONTEND = config.FRONTEND
AUDIT_LOG = stream.AUDIT_LOG
SECRET = config.SECRET
TTL = config.STREAM_TTL
SESSION_LIMIT = stream.SESSION_LIMIT
KEY_LIMIT = stream.KEY_LIMIT
ALLOWED_EXT = stream.ALLOWED_EXT
NO_CACHE = stream.NO_CACHE
SOLD = set(BLOCKED)
RATE = stream.RATE
KEY_HITS = stream.KEY_HITS

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "media-src 'self' blob:; "
        "connect-src 'self'; "
        "worker-src 'self' blob:; "
        "frame-ancestors 'none'"
    ),
}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    seed.ensure(force=True)
    yield


app = FastAPI(title="SeatPOV 360 API", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=500)

# Inisialisasi langsung supaya TestClient tanpa blok 'with' juga punya tabel & jadwal awal
db.init()
seed.ensure(force=True)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
    path = request.url.path
    if path.startswith(("/vendor/", "/assets/")):
        response.headers.setdefault("Cache-Control", "public, max-age=86400")
    elif path == "/" or path.endswith((".html", ".js", ".css")):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.get("/api/health")
def health():
    has_hls = (config.MEDIA / "master.m3u8").is_file() or any(
        (p / "master.m3u8").is_file() for p in (config.MEDIA.iterdir() if config.MEDIA.is_dir() else []) if p.is_dir()
    )
    return {
        "status": "ok",
        "db": "postgres" if db.IS_PG else "sqlite",
        "hls_ready": has_hls,
        "ephemeral_secret": config.SECRET_IS_EPHEMERAL,
    }


app.include_router(auth.router)
app.include_router(movies.router)
app.include_router(bookings.router)
app.include_router(stream.router)

if FRONTEND.exists():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
