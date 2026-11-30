"""Rute katalog film, jadwal tayang (per tanggal WIB), dan denah kursi per jadwal."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import booking, config, db, seed

router = APIRouter(prefix="/api")


def _fmt_time(ts: int) -> dict:
    dt = datetime.fromtimestamp(ts, config.WIB)
    return {
        "date": dt.strftime("%Y-%m-%d"),
        "time": dt.strftime("%H:%M"),
        "day_label": ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"][dt.weekday()],
    }


@router.get("/movies")
def list_movies(date: str | None = Query(None, description="YYYY-MM-DD (WIB)"), c: db.Conn = Depends(db.get_conn)):
    """Daftar film beserta jadwal tayang pada tanggal yang dipilih (default: hari ini WIB)."""
    seed.ensure()
    now_dt = datetime.fromtimestamp(db.now(), config.WIB)
    if date:
        try:
            day0 = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=config.WIB)
        except ValueError:
            raise HTTPException(422, "Format tanggal harus YYYY-MM-DD")
    else:
        day0 = now_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    day1 = day0 + timedelta(days=1)

    movies = c.all("SELECT * FROM movies ORDER BY sort, id")
    showtimes = c.all(
        "SELECT * FROM showtimes WHERE starts_at >= ? AND starts_at < ? ORDER BY starts_at",
        (int(day0.timestamp()), int(day1.timestamp())),
    )
    by_movie: dict[str, list] = {m["id"]: [] for m in movies}
    now_ts = db.now()
    for s in showtimes:
        t = _fmt_time(s["starts_at"])
        by_movie.setdefault(s["movie_id"], []).append({
            "id": s["id"],
            "starts_at": s["starts_at"],
            "date": t["date"],
            "time": t["time"],
            "studio": s["studio"],
            "cinema": seed.CINEMA_NAME,
            "ticket_type": "Regular 2D",
            "screen_format": s["screen_format"],
            "price": s["price"],
            "is_past": s["starts_at"] <= now_ts,
        })

    dates = []
    base_day = now_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    for d in range(config.DAYS_AHEAD):
        dt = base_day + timedelta(days=d)
        dates.append({
            "date": dt.strftime("%Y-%m-%d"),
            "day": ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"][dt.weekday()],
            "num": dt.strftime("%d %b"),
            "price": seed.price_for(dt),
        })

    for m in movies:
        m["showtimes"] = by_movie.get(m["id"], [])
    return {
        "selected_date": day0.strftime("%Y-%m-%d"),
        "today_wib": now_dt.strftime("%Y-%m-%d"),
        "now_wib": now_dt.strftime("%H:%M"),
        "dates": dates,
        "movies": movies,
    }


@router.get("/movies/{movie_id}")
def get_movie(movie_id: str, c: db.Conn = Depends(db.get_conn)):
    seed.ensure()
    m = c.one("SELECT * FROM movies WHERE id = ?", (movie_id,))
    if not m:
        raise HTTPException(404, "Film tidak ditemukan")
    return m


@router.get("/showtimes/{showtime_id}/seats")
def get_showtime_seats(showtime_id: int, c: db.Conn = Depends(db.get_conn)):
    """Denah 138 kursi untuk satu jam tayang beserta statusnya (available / held / sold / blocked)."""
    seed.ensure()
    try:
        st = booking.get_showtime(c, showtime_id)
        smap = booking.seat_map(c, showtime_id)
    except booking.BookingError as e:
        raise HTTPException(e.status, e.msg)
    t = _fmt_time(st["starts_at"])
    smap["showtime"] = {
        "id": st["id"],
        "movie_id": st["movie_id"],
        "title": st["title"],
        "poster": st["poster"],
        "rating": st["rating"],
        "duration_min": st["duration_min"],
        "genre": st["genre"],
        "studio": st["studio"],
        "cinema": seed.CINEMA_NAME,
        "ticket_type": "Regular 2D",
        "screen_format": st["screen_format"],
        "price": st["price"],
        "starts_at": st["starts_at"],
        "date": t["date"],
        "time": t["time"],
        "day_label": t["day_label"],
        "is_past": st["starts_at"] <= db.now(),
    }
    return smap
