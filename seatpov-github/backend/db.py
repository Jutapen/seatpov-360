"""Lapisan database tipis yang sama untuk SQLite (lokal/uji) dan PostgreSQL (deploy).

Kunci anti double-booking ada di skema: PRIMARY KEY (showtime_id, seat_id) pada booking_seats.
Dua pemesan yang menulis kursi yang sama pada jam tayang yang sama tidak mungkin sama-sama berhasil;
yang kalah mendapat IntegrityError dan API mengembalikan 409. Ini dijamin database, bukan kode Python,
jadi tetap benar walau ada beberapa proses/thread server sekaligus.
"""
import re
import sqlite3
import time
from contextlib import contextmanager

from . import config

try:  # opsional, hanya dipakai bila DATABASE_URL = postgresql://...
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover
    psycopg = None

IS_PG = config.DATABASE_URL.startswith(("postgres://", "postgresql://"))
IntegrityError = (sqlite3.IntegrityError,) + ((psycopg.IntegrityError,) if psycopg else ())


def now() -> int:
    """Waktu sekarang (epoch detik). Lewat fungsi supaya uji bisa memajukan jam (monkeypatch)."""
    return int(time.time())


_PK = "BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS movies (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, synopsis TEXT, genre TEXT, rating TEXT,
    duration_min INTEGER, year INTEGER, poster TEXT, hls_id TEXT, aspect TEXT,
    credit TEXT, license TEXT, license_url TEXT, source_url TEXT,
    score TEXT DEFAULT '8,5', status TEXT DEFAULT 'now_showing', sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS showtimes (
    id {_PK},
    movie_id TEXT NOT NULL REFERENCES movies(id),
    starts_at BIGINT NOT NULL, studio TEXT NOT NULL, screen_format TEXT NOT NULL, price INTEGER NOT NULL,
    UNIQUE (movie_id, starts_at)
);
CREATE TABLE IF NOT EXISTS users (
    id {_PK},
    name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL, created_at BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id {_PK},
    code TEXT UNIQUE, showtime_id BIGINT NOT NULL REFERENCES showtimes(id),
    user_id BIGINT REFERENCES users(id),
    status TEXT NOT NULL CHECK (status IN ('held','pending','paid','expired','cancelled')),
    token_hash TEXT, seats_count INTEGER NOT NULL, total INTEGER NOT NULL,
    promo_code TEXT, discount INTEGER NOT NULL DEFAULT 0, service_fee INTEGER NOT NULL DEFAULT 0,
    customer_name TEXT, customer_email TEXT, pay_method TEXT, source TEXT NOT NULL DEFAULT 'web',
    created_at BIGINT NOT NULL, expires_at BIGINT, paid_at BIGINT
);
CREATE TABLE IF NOT EXISTS booking_seats (
    booking_id BIGINT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    showtime_id BIGINT NOT NULL, seat_id TEXT NOT NULL,
    PRIMARY KEY (showtime_id, seat_id)
);
CREATE TABLE IF NOT EXISTS stream_sessions (
    viewer_id TEXT PRIMARY KEY, showtime_id BIGINT, seat_id TEXT, ip TEXT, created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_showtimes_start ON showtimes (starts_at);
CREATE INDEX IF NOT EXISTS ix_bookings_expiry ON bookings (status, expires_at);
CREATE INDEX IF NOT EXISTS ix_bookings_user ON bookings (user_id);
CREATE INDEX IF NOT EXISTS ix_booking_seats_booking ON booking_seats (booking_id);
"""


class Conn:
    """Pembungkus koneksi: placeholder '?' di semua SQL, baris dikembalikan sebagai dict."""

    def __init__(self, raw):
        self.raw = raw

    def _sql(self, sql: str) -> str:
        return re.sub(r"\?", "%s", sql) if IS_PG else sql

    def execute(self, sql: str, params=()):
        if IS_PG:
            return self.raw.execute(self._sql(sql), params)
        return self.raw.execute(sql, params)

    def one(self, sql: str, params=()) -> dict | None:
        row = self.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def all(self, sql: str, params=()) -> list[dict]:
        return [dict(r) for r in self.execute(sql, params).fetchall()]

    @contextmanager
    def tx(self):
        """Transaksi tulis. SQLite: BEGIN IMMEDIATE langsung mengunci penulis lain (antre, tidak balapan)."""
        if IS_PG:
            with self.raw.transaction():
                yield self
            return
        self.raw.execute("BEGIN IMMEDIATE")
        try:
            yield self
        except BaseException:
            self.raw.execute("ROLLBACK")
            raise
        self.raw.execute("COMMIT")

    def close(self):
        self.raw.close()


def connect() -> Conn:
    if IS_PG:
        if psycopg is None:
            raise RuntimeError("DATABASE_URL PostgreSQL diisi tetapi paket psycopg belum terpasang")
        return Conn(psycopg.connect(config.DATABASE_URL, autocommit=True, row_factory=dict_row))
    config.SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(config.SQLITE_PATH, timeout=10, isolation_level=None, check_same_thread=False)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA foreign_keys = ON")
    raw.execute("PRAGMA busy_timeout = 10000")
    return Conn(raw)


def init() -> None:
    c = connect()
    try:
        if not IS_PG:
            c.execute("PRAGMA journal_mode = WAL")   # pembaca tidak terblokir saat ada penulis
        for stmt in filter(str.strip, SCHEMA.split(";")):
            c.execute(stmt)
        for table, col, ddl in (
            ("movies", "score", "TEXT DEFAULT '8,5'"),
            ("movies", "status", "TEXT DEFAULT 'now_showing'"),
            ("bookings", "user_id", "BIGINT"),
            ("bookings", "promo_code", "TEXT"),
            ("bookings", "discount", "INTEGER NOT NULL DEFAULT 0"),
            ("bookings", "service_fee", "INTEGER NOT NULL DEFAULT 0"),
        ):
            try:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
            except Exception:
                pass
    finally:
        c.close()


def get_conn():
    """Dependency FastAPI: satu koneksi per permintaan."""
    c = connect()
    try:
        yield c
    finally:
        c.close()
