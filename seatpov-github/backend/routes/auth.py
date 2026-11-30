"""Rute autentikasi pengguna (/api/auth/register, login, demo, me, me/tickets)."""
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import auth, booking, db
from .stream import check_rate

router = APIRouter(prefix="/api/auth")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterReq(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=100)


class LoginReq(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=1, max_length=100)


@router.post("/register")
def register(req: RegisterReq, request: Request, c: db.Conn = Depends(db.get_conn)):
    ip = request.client.host if request.client else "?"
    check_rate(ip)
    name = req.name.strip()
    email = req.email.strip().lower()
    if len(name) < 2:
        raise HTTPException(422, "Nama minimal 2 karakter")
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Format email tidak valid")
    try:
        with c.tx():
            u = c.one(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?,?,?,?) "
                "RETURNING id, name, email, created_at",
                (name, email, auth.hash_password(req.password), db.now()),
            )
    except db.IntegrityError:
        raise HTTPException(409, "Email sudah terdaftar, silakan masuk")
    return {"token": auth.issue_token(u), "user": u}


@router.post("/login")
def login(req: LoginReq, request: Request, c: db.Conn = Depends(db.get_conn)):
    ip = request.client.host if request.client else "?"
    check_rate(ip)
    email = req.email.strip().lower()
    u = c.one("SELECT * FROM users WHERE email = ?", (email,))
    if not u or not auth.verify_password(req.password, u["password_hash"]):
        raise HTTPException(401, "Email atau kata sandi salah")
    safe_user = {"id": u["id"], "name": u["name"], "email": u["email"], "created_at": u["created_at"]}
    return {"token": auth.issue_token(safe_user), "user": safe_user}


@router.post("/demo")
def demo_login(request: Request, c: db.Conn = Depends(db.get_conn)):
    """Masuk 1-klik ke akun demo untuk keperluan presentasi & pengujian."""
    ip = request.client.host if request.client else "?"
    check_rate(ip)
    email = "demo@seatpov.id"
    u = c.one("SELECT id, name, email, created_at FROM users WHERE email = ?", (email,))
    if not u:
        with c.tx():
            u = c.one(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?,?,?,?) "
                "RETURNING id, name, email, created_at",
                ("Pecinta Film Demo", email, auth.hash_password("seatpovdemo"), db.now()),
            )
    return {"token": auth.issue_token(u), "user": u}


@router.get("/me")
def me(user: dict = Depends(auth.require_user)):
    return {"user": user}


@router.get("/me/tickets")
def my_tickets(user: dict = Depends(auth.require_user), c: db.Conn = Depends(db.get_conn)):
    with c.tx():
        booking.release_expired(c)
    rows = c.all(
        "SELECT * FROM bookings WHERE user_id = ? AND status IN ('pending','paid') ORDER BY created_at DESC LIMIT 30",
        (user["id"],),
    )
    return {"tickets": [booking.view(c, r, private=True) for r in rows]}
