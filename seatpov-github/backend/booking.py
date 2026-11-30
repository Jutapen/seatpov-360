"""Logika pemesanan (tanpa HTTP), supaya bisa diuji langsung termasuk uji balapan antar-thread.

Siklus status:  held --(isi data pemesan)--> pending --(bayar simulasi)--> paid
                held/pending --(lewat batas waktu)--> expired      held/pending --(batal)--> cancelled
Kursi milik pemesanan expired/cancelled dihapus dari booking_seats sehingga bisa dipesan lagi.
"""
import hashlib
import hmac
import secrets

from datetime import datetime

from . import config, db, promo
from .layout import ALL_SEATS, BLOCKED, ROWS, normalize, row_cols

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # tanpa I/O/0/1 supaya tidak tertukar saat dibaca


class BookingError(Exception):
    def __init__(self, status: int, msg: str, **extra):
        super().__init__(msg)
        self.status, self.msg, self.extra = status, msg, extra


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def release_expired(c: db.Conn) -> None:
    """Pembersihan malas (lazy): dijalankan di awal setiap baca/tulis kursi, tanpa perlu cron."""
    c.execute("UPDATE bookings SET status='expired' WHERE status IN ('held','pending') AND expires_at < ?",
              (db.now(),))
    c.execute("DELETE FROM booking_seats WHERE booking_id IN "
              "(SELECT id FROM bookings WHERE status IN ('expired','cancelled'))")


def get_showtime(c: db.Conn, showtime_id: int) -> dict:
    st = c.one("SELECT s.*, m.title, m.hls_id, m.poster, m.rating, m.duration_min, m.genre "
               "FROM showtimes s JOIN movies m ON m.id = s.movie_id WHERE s.id = ?", (showtime_id,))
    if not st:
        raise BookingError(404, "Jadwal tidak ditemukan")
    return st


def seat_status(c: db.Conn, showtime_id: int) -> dict[str, str]:
    """{seat_id: 'sold'|'held'} untuk kursi yang tidak tersedia; kursi lain tersedia."""
    rows = c.all("SELECT bs.seat_id, b.status FROM booking_seats bs JOIN bookings b ON b.id = bs.booking_id "
                 "WHERE bs.showtime_id = ?", (showtime_id,))
    out = {s: "blocked" for s in BLOCKED}
    for r in rows:
        out[r["seat_id"]] = "sold" if r["status"] == "paid" else "held"
    return out


def seat_map(c: db.Conn, showtime_id: int) -> dict:
    get_showtime(c, showtime_id)
    with c.tx():
        release_expired(c)
    st = seat_status(c, showtime_id)
    rows = [{"row": r, "seats": [{"id": f"{r}{n}", "col": n, "status": st.get(f"{r}{n}", "available")}
                                 for n in row_cols(r)]} for r in ROWS]
    counts = {"total": len(ALL_SEATS)}
    for r in rows:
        for s in r["seats"]:
            counts[s["status"]] = counts.get(s["status"], 0) + 1
    return {"showtime_id": showtime_id, "rows": rows, "counts": counts}


def _check_open(st: dict) -> None:
    if st["starts_at"] <= db.now():
        raise BookingError(410, "Jam tayang sudah lewat")


def hold(c: db.Conn, showtime_id: int, seats: list[str]) -> dict:
    """Tahan kursi selama HOLD_TTL. Semua kursi berhasil, atau tidak satu pun (transaksi)."""
    seats = sorted({normalize(s) for s in seats})
    if not 1 <= len(seats) <= config.MAX_SEATS:
        raise BookingError(422, f"Pilih 1 sampai {config.MAX_SEATS} kursi")
    bad = [s for s in seats if s not in ALL_SEATS]
    if bad:
        raise BookingError(404, "Kursi tidak ditemukan", seats=bad)
    blocked = [s for s in seats if s in BLOCKED]
    if blocked:
        raise BookingError(409, "Kursi tidak tersedia", seats=blocked)
    st = get_showtime(c, showtime_id)
    _check_open(st)
    token = secrets.token_urlsafe(32)
    t = db.now()
    try:
        with c.tx():
            release_expired(c)
            b = c.one("INSERT INTO bookings (showtime_id,status,token_hash,seats_count,total,created_at,expires_at) "
                      "VALUES (?, 'held', ?, ?, ?, ?, ?) RETURNING id",
                      (showtime_id, hash_token(token), len(seats), len(seats) * st["price"], t, t + config.HOLD_TTL))
            for s in seats:   # PRIMARY KEY (showtime_id, seat_id) menolak kursi yang sudah dipakai
                c.execute("INSERT INTO booking_seats (booking_id, showtime_id, seat_id) VALUES (?,?,?)",
                          (b["id"], showtime_id, s))
    except db.IntegrityError:
        taken = [s for s, v in seat_status(c, showtime_id).items() if s in seats and v != "blocked"]
        raise BookingError(409, "Kursi baru saja dipesan orang lain", seats=taken)
    return {"hold_id": b["id"], "hold_token": token, "expires_at": t + config.HOLD_TTL, "expires_in": config.HOLD_TTL,
            "seats": seats, "price": st["price"], "total": len(seats) * st["price"], "showtime_id": showtime_id}


def _owned(c: db.Conn, booking_id: int, token: str | None) -> dict:
    b = c.one("SELECT * FROM bookings WHERE id = ?", (booking_id,))
    # compare_digest: waktu perbandingan konstan, tidak membocorkan berapa karakter yang cocok
    if not b or not token or not b["token_hash"] or not hmac.compare_digest(b["token_hash"], hash_token(token)):
        raise BookingError(403, "Pemesanan tidak ditemukan atau token salah")
    return b


def _alive(b: dict) -> None:
    if b["status"] in ("expired", "cancelled") or (b["status"] in ("held", "pending") and b["expires_at"] < db.now()):
        raise BookingError(410, "Waktu penahanan kursi habis, silakan pilih ulang")


def _seats_of(c: db.Conn, booking_id: int) -> list[str]:
    return [r["seat_id"] for r in c.all("SELECT seat_id FROM booking_seats WHERE booking_id = ? ORDER BY seat_id",
                                        (booking_id,))]


def view(c: db.Conn, b: dict, private: bool = True) -> dict:
    st = get_showtime(c, b["showtime_id"])
    dt = datetime.fromtimestamp(st["starts_at"], config.WIB)
    day_label = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"][dt.weekday()]
    email = b["customer_email"]
    if email and not private:   # di halaman publik (kode tiket) email disamarkan
        user, _, dom = email.partition("@")
        email = f"{user[:1]}***@{dom}"
    discount = b.get("discount") or 0
    service_fee = b.get("service_fee") or 0
    final_total = max(0, b["total"] - discount) + service_fee
    return {
        "booking_id": b["id"], "code": b["code"], "status": b["status"], "seats": _seats_of(c, b["id"]),
        "total": b["total"], "price": st["price"], "promo_code": b.get("promo_code"),
        "discount": discount, "service_fee": service_fee, "final_total": final_total,
        "customer_name": b["customer_name"], "customer_email": email,
        "pay_method": b["pay_method"], "created_at": b["created_at"], "expires_at": b["expires_at"],
        "paid_at": b["paid_at"],
        "showtime": {"id": st["id"], "starts_at": st["starts_at"], "studio": st["studio"],
                     "cinema": "Royal Plaza Surabaya", "ticket_type": "Regular 2D",
                     "date": dt.strftime("%Y-%m-%d"), "time": dt.strftime("%H:%M"),
                     "day_label": day_label, "date_nice": dt.strftime("%d %b %Y"),
                     "screen_format": st["screen_format"], "movie_id": st["movie_id"], "title": st["title"],
                     "poster": st["poster"], "rating": st["rating"], "duration_min": st["duration_min"]},
    }


def get_hold(c: db.Conn, booking_id: int, token: str | None) -> dict:
    b = _owned(c, booking_id, token)
    return view(c, b)


def release(c: db.Conn, booking_id: int, token: str | None) -> None:
    with c.tx():
        b = _owned(c, booking_id, token)
        if b["status"] == "paid":
            raise BookingError(409, "Pemesanan sudah dibayar, tidak bisa dibatalkan di sini")
        c.execute("UPDATE bookings SET status='cancelled' WHERE id = ? AND status IN ('held','pending')", (booking_id,))
        c.execute("DELETE FROM booking_seats WHERE booking_id = ?", (booking_id,))


def new_code(c: db.Conn) -> str:
    while True:
        code = "SP" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        if not c.one("SELECT 1 AS x FROM bookings WHERE code = ?", (code,)):
            return code


def apply_promo(
    c: db.Conn,
    booking_id: int,
    token: str | None,
    promo_code: str | None,
    pay_method: str | None = None,
    user_id: int | None = None,
) -> dict:
    with c.tx():
        b = _owned(c, booking_id, token)
        if b["status"] == "paid":
            raise BookingError(409, "Pemesanan sudah dibayar")
        _alive(b)
        if not promo_code or not promo_code.strip():
            c.execute("UPDATE bookings SET promo_code=NULL, discount=0 WHERE id = ?", (booking_id,))
        else:
            st = get_showtime(c, b["showtime_id"])
            try:
                norm, disc = promo.evaluate(c, promo_code, b["total"], st, pay_method=pay_method, user_id=user_id)
            except ValueError as e:
                raise BookingError(422, str(e))
            c.execute("UPDATE bookings SET promo_code=?, discount=? WHERE id = ?", (norm, disc, booking_id))
        b = c.one("SELECT * FROM bookings WHERE id = ?", (booking_id,))
    return view(c, b)


def confirm(
    c: db.Conn,
    booking_id: int,
    token: str | None,
    name: str,
    email: str,
    user_id: int | None = None,
    promo_code: str | None = None,
    pay_method: str | None = None,
    service_fee: int = 0,
) -> dict:
    """Isi data pemesan -> status pending, dapat kode, batas bayar PAY_TTL detik dari sekarang."""
    with c.tx():
        b = _owned(c, booking_id, token)
        if b["status"] == "paid":
            raise BookingError(409, "Pemesanan sudah dibayar")
        _alive(b)
        pcode = b.get("promo_code") if promo_code is None else (promo_code.strip() or None)
        disc = b.get("discount") or 0
        if pcode:
            st = get_showtime(c, b["showtime_id"])
            try:
                pcode, disc = promo.evaluate(c, pcode, b["total"], st, pay_method=pay_method, user_id=user_id)
            except ValueError as e:
                raise BookingError(422, str(e))
        elif promo_code == "":
            pcode, disc = None, 0
        code = b["code"] or new_code(c)
        c.execute(
            "UPDATE bookings SET status='pending', code=?, customer_name=?, customer_email=?, "
            "user_id=COALESCE(?, user_id), promo_code=?, discount=?, service_fee=?, expires_at=? WHERE id = ?",
            (code, name, email, user_id, pcode, disc, max(0, int(service_fee)), db.now() + config.PAY_TTL, booking_id),
        )
        b = c.one("SELECT * FROM bookings WHERE id = ?", (booking_id,))
    return view(c, b)


def pay(
    c: db.Conn,
    code: str,
    token: str | None,
    method: str,
    user_id: int | None = None,
    promo_code: str | None = None,
    service_fee: int | None = None,
) -> dict:
    """Pembayaran DISIMULASIKAN: tidak ada uang/payment gateway, status langsung lunas."""
    with c.tx():
        row = c.one("SELECT id FROM bookings WHERE code = ?", (code.upper(),))
        if not row:
            raise BookingError(404, "Kode pemesanan tidak ditemukan")
        b = _owned(c, row["id"], token)
        if b["status"] == "paid":
            return view(c, b)   # idempoten: klik bayar dua kali tidak menggandakan transaksi
        if b["status"] != "pending":
            _alive(b)
            raise BookingError(409, "Isi data pemesan dulu sebelum membayar")
        _alive(b)
        pcode = b.get("promo_code") if promo_code is None else (promo_code.strip() or None)
        disc = b.get("discount") or 0
        if pcode:
            st = get_showtime(c, b["showtime_id"])
            try:
                pcode, disc = promo.evaluate(c, pcode, b["total"], st, pay_method=method, user_id=user_id or b.get("user_id"))
            except ValueError as e:
                raise BookingError(422, str(e))
        elif promo_code == "":
            pcode, disc = None, 0
        fee = b.get("service_fee") or 0 if service_fee is None else max(0, int(service_fee))
        c.execute(
            "UPDATE bookings SET status='paid', paid_at=?, pay_method=?, user_id=COALESCE(?, user_id), "
            "promo_code=?, discount=?, service_fee=?, expires_at=NULL WHERE id = ?",
            (db.now(), method, user_id, pcode, disc, fee, b["id"]),
        )
        b = c.one("SELECT * FROM bookings WHERE id = ?", (b["id"],))
    return view(c, b)


def ticket(c: db.Conn, code: str) -> dict:
    b = c.one("SELECT * FROM bookings WHERE code = ?", (code.upper(),))
    if not b or b["status"] not in ("pending", "paid"):
        raise BookingError(404, "Tiket tidak ditemukan")
    return view(c, b, private=False)
