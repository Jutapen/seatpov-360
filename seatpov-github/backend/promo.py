"""Aturan kode promo SeatPOV (SEATBARU, POVDANA, WEEKPOV)."""
from datetime import datetime

from . import config, db

PROMOS = [
    {
        "code": "SEATBARU",
        "featured": True,
        "tag": "SEAT PERTAMA, KESAN PERTAMA",
        "title": "Hemat Rp10.000",
        "desc": "Khusus pemesanan pertama, min. transaksi tiket Rp75.000.",
        "expires_at": "2026-12-31",
        "expires_label": "Berlaku s.d. 31 Desember 2026",
    },
    {
        "code": "POVDANA",
        "featured": False,
        "tag": "MOVIE NIGHT, BETTER TOGETHER",
        "title": "Diskon 15%",
        "desc": "Pembayaran DANA, min. transaksi tiket Rp100.000, maks. Rp20.000.",
        "expires_at": "2026-12-31",
        "expires_label": "Berlaku s.d. 31 Desember 2026",
    },
    {
        "code": "WEEKPOV",
        "featured": False,
        "tag": "WAKTUNYA WEEKDAY",
        "title": "Hemat Rp10.000",
        "desc": "Jadwal Senin–Kamis pukul 12:00–16:59 WIB di Royal Plaza Surabaya.",
        "expires_at": "2026-12-31",
        "expires_label": "Berlaku s.d. 31 Desember 2026",
    },
]
PROMO_MAP = {p["code"]: p for p in PROMOS}


def evaluate(
    c: db.Conn,
    code: str,
    subtotal: int,
    showtime: dict,
    pay_method: str | None = None,
    user_id: int | None = None,
) -> tuple[str, int]:
    """Validasi kode promo dan kembalikan (kode_normal, nominal_diskon). Lempar ValueError jika tidak memenuhi."""
    norm = (code or "").strip().upper()
    if norm not in PROMO_MAP:
        raise ValueError(f"Kode promo '{norm}' tidak ditemukan")

    today = datetime.fromtimestamp(db.now(), config.WIB).strftime("%Y-%m-%d")
    if today > PROMO_MAP[norm]["expires_at"]:
        raise ValueError(f"Kode promo {norm} sudah kedaluwarsa")

    if norm == "SEATBARU":
        if subtotal < 75000:
            raise ValueError("SEATBARU butuh minimal transaksi tiket Rp75.000 (pilih minimal 2 kursi)")
        if user_id is not None:
            used = c.one(
                "SELECT 1 AS x FROM bookings WHERE user_id = ? AND status = 'paid' AND promo_code = 'SEATBARU'",
                (user_id,),
            )
            if used:
                raise ValueError("SEATBARU hanya berlaku untuk pemesanan pertama akun ini")
        return norm, min(10000, subtotal)

    if norm == "POVDANA":
        method = (pay_method or "").upper()
        if "DANA" not in method:
            raise ValueError("POVDANA hanya berlaku untuk metode pembayaran DANA")
        if subtotal < 100000:
            raise ValueError("POVDANA butuh minimal transaksi tiket Rp100.000")
        disc = min(20000, int(round(subtotal * 0.15)))
        return norm, min(disc, subtotal)

    if norm == "WEEKPOV":
        dt = datetime.fromtimestamp(showtime["starts_at"], config.WIB)
        if dt.weekday() > 3:
            raise ValueError("WEEKPOV hanya berlaku untuk jadwal Senin–Kamis")
        if not (12 <= dt.hour < 17):
            raise ValueError("WEEKPOV hanya berlaku untuk jam tayang pukul 12:00–16:59 WIB")
        return norm, min(10000, subtotal)

    raise ValueError("Promo tidak valid")
