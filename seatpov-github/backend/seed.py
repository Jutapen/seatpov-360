"""Isi awal database: katalog film berlisensi terbuka + jadwal tayang 7 hari ke depan.

Dipanggil otomatis saat server start dan saat tanggal berganti, jadi aman walau database direset
(misalnya hosting gratis dengan disk sementara). Bisa juga dijalankan manual:
    python -m backend.seed
"""
import random
from datetime import datetime, timedelta

from . import config, db
from .layout import SELLABLE

# Semua film: (c) Blender Foundation, lisensi Creative Commons Attribution 3.0. Atribusi wajib ditampilkan.
MOVIES = [
    {
        "id": "sintel", "title": "Sintel", "year": 2010, "genre": "Animasi, Fantasi", "rating": "13+",
        "duration_min": 15, "aspect": "2.39:1", "score": "9,2", "status": "now_showing",
        "synopsis": "Seorang gadis pengembara bernama Sintel menjelajahi negeri bersalju yang keras untuk "
                    "mencari naga kecil sahabatnya. Pencariannya membawanya pada kenyataan yang tak terduga.",
        "credit": "© copyright Blender Foundation | durian.blender.org",
        "source_url": "https://durian.blender.org/",
        "times": ["13:00", "16:00", "19:00"], "studio": "Studio 3", "screen_format": "scope",
    },
    {
        "id": "bbb", "title": "Big Buck Bunny", "year": 2008, "genre": "Animasi, Komedi", "rating": "SU",
        "duration_min": 10, "aspect": "16:9", "score": "8,7", "status": "now_showing",
        "synopsis": "Seekor kelinci raksasa yang ramah terus diganggu tiga hewan pengerat usil di hutan. "
                    "Kesabarannya habis, dan ia menyiapkan pembalasan yang jenaka.",
        "credit": "© copyright 2008, Blender Foundation | www.bigbuckbunny.org",
        "source_url": "https://peach.blender.org/",
        "times": ["13:00", "16:00", "19:00"], "studio": "Studio 2", "screen_format": "flat",
    },
    {
        "id": "tos", "title": "Tears of Steel", "year": 2012, "genre": "Sci-Fi, Aksi", "rating": "13+",
        "duration_min": 12, "aspect": "2.39:1", "score": "8,4", "status": "now_showing",
        "synopsis": "Di Amsterdam masa depan yang terancam robot raksasa, sekelompok ilmuwan dan pejuang "
                    "berusaha memutar ulang kenangan penting demi menyelamatkan kota.",
        "credit": "© copyright Blender Foundation | mango.blender.org",
        "source_url": "https://mango.blender.org/",
        "times": ["14:15", "17:00", "20:15"], "studio": "Studio 1", "screen_format": "scope",
    },
    {
        "id": "spring", "title": "Spring (Segera Hadir)", "year": 2019, "genre": "Animasi, Petualangan", "rating": "SU",
        "duration_min": 8, "aspect": "2.39:1", "score": "9,0", "status": "coming_soon",
        "synopsis": "Seorang penggembala muda bersama anjing setianya menghadapi roh-roh kuno di balik kabut "
                    "gunung agar musim semi dapat kembali bergulir.",
        "credit": "© copyright Blender Foundation | studio.blender.org",
        "source_url": "https://studio.blender.org/films/spring/",
        "times": [], "studio": "Studio 3", "screen_format": "scope",
    },
]
LICENSE, LICENSE_URL = "CC BY 3.0", "https://creativecommons.org/licenses/by/3.0/"
CINEMA_NAME = "Royal Plaza Surabaya"


def price_for(day: datetime) -> int:
    """Asumsi harga demo: Senin-Kamis Rp50.000, Jumat-Minggu Rp60.000 (bukan harga bioskop nyata)."""
    return 60000 if day.weekday() >= 4 else 50000


def seed_movies(c: db.Conn) -> None:
    for i, m in enumerate(MOVIES):
        poster = f"assets/posters/{m['id']}.webp" if (config.POSTERS / f"{m['id']}.webp").is_file() else None
        hls = m["id"] if (config.MEDIA / m["id"] / "master.m3u8").is_file() else None
        c.execute(
            "INSERT INTO movies (id,title,synopsis,genre,rating,duration_min,year,poster,hls_id,aspect,credit,"
            "license,license_url,source_url,score,status,sort) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT (id) DO UPDATE SET poster=excluded.poster, hls_id=excluded.hls_id, "
            "title=excluded.title, synopsis=excluded.synopsis, score=excluded.score, status=excluded.status, "
            "sort=excluded.sort",
            (m["id"], m["title"], m["synopsis"], m["genre"], m["rating"], m["duration_min"], m["year"], poster,
             hls, m["aspect"], m["credit"], LICENSE, LICENSE_URL, m["source_url"], m["score"], m["status"], i),
        )


def seed_showtimes(c: db.Conn, days: int = config.DAYS_AHEAD, today: datetime | None = None) -> int:
    """Buat jadwal yang belum ada untuk 'days' hari mulai hari ini (WIB). Mengembalikan jumlah jadwal baru."""
    today = (today or datetime.fromtimestamp(db.now(), config.WIB)).replace(hour=0, minute=0, second=0, microsecond=0)
    created = 0
    for d in range(days):
        day = today + timedelta(days=d)
        for m in MOVIES:
            for hhmm in m["times"]:
                h, mi = map(int, hhmm.split(":"))
                ts = int((day + timedelta(hours=h, minutes=mi)).timestamp())
                row = c.one(
                    "INSERT INTO showtimes (movie_id, starts_at, studio, screen_format, price) VALUES (?,?,?,?,?) "
                    "ON CONFLICT (movie_id, starts_at) DO NOTHING RETURNING id",
                    (m["id"], ts, m["studio"], m["screen_format"], price_for(day)),
                )
                if row:
                    created += 1
                    if config.DEMO_SOLD:
                        _demo_sold(c, row["id"], price_for(day))
    return created


def _demo_sold(c: db.Conn, showtime_id: int, price: int) -> None:
    """Kursi 'terjual' tiruan supaya denah tidak kosong. Ditandai source='seed' (bukan pembeli nyata)."""
    rng = random.Random(showtime_id)
    candidates = [s for s in SELLABLE if s not in ("C3", "F8")]   # biarkan C3 & F8 selalu siap untuk demo perbandingan
    seats = rng.sample(candidates, rng.randint(6, 28))
    b = c.one(
        "INSERT INTO bookings (showtime_id,status,seats_count,total,source,created_at,paid_at) "
        "VALUES (?, 'paid', ?, ?, 'seed', ?, ?) RETURNING id",
        (showtime_id, len(seats), len(seats) * price, db.now(), db.now()),
    )
    for s in seats:
        c.execute("INSERT INTO booking_seats (booking_id, showtime_id, seat_id) VALUES (?,?,?)",
                  (b["id"], showtime_id, s))


_last_seed_day = None


def ensure(force: bool = False) -> None:
    """Idempoten. Dipanggil saat start dan setiap kali tanggal (WIB) berganti."""
    global _last_seed_day
    day = datetime.fromtimestamp(db.now(), config.WIB).date()
    if day == _last_seed_day and not force:
        return
    c = db.connect()
    try:
        with c.tx():
            seed_movies(c)
            seed_showtimes(c)
    finally:
        c.close()
    _last_seed_day = day


if __name__ == "__main__":
    db.init()
    ensure(force=True)
    c = db.connect()
    print("Film:", c.one("SELECT COUNT(*) AS n FROM movies")["n"],
          "| Jadwal:", c.one("SELECT COUNT(*) AS n FROM showtimes")["n"])
    c.close()
