"""Konfigurasi terpusat. Semua nilai bisa diubah lewat variabel lingkungan (lihat .env.example)."""
import os
import secrets
from datetime import timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
MEDIA = BASE / "media" / "out"            # hasil make_hls.sh: media/out/<hls_id>/...
FRONTEND = BASE / "frontend"
POSTERS = FRONTEND / "assets" / "posters"
INGEST = BASE / "media" / "ingest"        # metadata.json hasil ingest.py

# Kunci tanda tangan JWT. WAJIB diisi di produksi; bila kosong dibuat acak (token lama tidak berlaku
# setelah restart, dan tidak bisa dibagi antar beberapa proses server).
SECRET = os.environ.get("SEATPOV_SECRET") or secrets.token_hex(32)
SECRET_IS_EPHEMERAL = not os.environ.get("SEATPOV_SECRET")

# Database: kosong = SQLite lokal; isi postgresql://... untuk database terkelola (data tetap ada saat redeploy).
DATABASE_URL = os.environ.get("DATABASE_URL", "")
SQLITE_PATH = Path(os.environ.get("SEATPOV_DB", BASE / "data" / "seatpov.db"))

STREAM_TTL = int(os.environ.get("SEATPOV_TTL", "600"))        # umur token trailer (detik)
HOLD_TTL = int(os.environ.get("SEATPOV_HOLD_TTL", "300"))     # lama kursi ditahan sebelum bayar (detik)
PAY_TTL = int(os.environ.get("SEATPOV_PAY_TTL", "300"))       # batas waktu bayar setelah data pemesan diisi
MAX_SEATS = 6                                                 # kursi per pemesanan
DAYS_AHEAD = 7                                                # jadwal yang dibuka
DEMO_SOLD = os.environ.get("SEATPOV_DEMO_SOLD", "1") == "1"   # isi kursi "terjual" acak agar denah realistis

WIB = timezone(timedelta(hours=7), "WIB")                     # Surabaya; Indonesia tidak memakai DST


def stream_key(hls_id: str) -> bytes | None:
    """Kunci AES-128 sebuah film. Produksi: dari secret SEATPOV_KEY_<ID> (hex 32 karakter).
    Lokal: berkas media/out/<id>/enc.key buatan make_hls.sh. Kunci TIDAK pernah ada di repo."""
    env = os.environ.get(f"SEATPOV_KEY_{hls_id.upper()}")
    if env:
        try:
            key = bytes.fromhex(env.strip())
        except ValueError:
            return None
        return key if len(key) == 16 else None
    f = MEDIA / hls_id / "enc.key"
    return f.read_bytes() if f.is_file() else None
