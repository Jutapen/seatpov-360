"""Autentikasi akun pengguna ringan (PBKDF2-HMAC-SHA256 + JWT HS256).

Tamu tetap dapat melihat jadwal, SeatPOV 3D, dan memesan kursi tanpa wajib login;
akun yang login mendapat pengisian otomatis data pemesan dan riwayat tiket tersimpan di database.
"""
import hashlib
import hmac
import secrets
import time

import jwt
from fastapi import Depends, Header, HTTPException

from . import config, db

AUTH_TTL = 7 * 86400   # 7 hari
PBKDF2_ITERS = 120_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERS)
    return f"{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERS)
    return hmac.compare_digest(actual, expected)


def issue_token(user: dict) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "typ": "auth",
            "uid": user["id"],
            "email": user["email"],
            "name": user["name"],
            "iat": now,
            "exp": now + AUTH_TTL,
        },
        config.SECRET,
        algorithm="HS256",
    )


def decode_token(token: str) -> dict | None:
    try:
        claims = jwt.decode(token, config.SECRET, algorithms=["HS256"])
        return claims if claims.get("typ") == "auth" else None
    except jwt.PyJWTError:
        return None


def optional_user(authorization: str | None = Header(None), c: db.Conn = Depends(db.get_conn)) -> dict | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    claims = decode_token(authorization[7:].strip())
    if not claims:
        return None
    u = c.one("SELECT id, name, email, created_at FROM users WHERE id = ?", (claims.get("uid"),))
    return u


def require_user(user: dict | None = Depends(optional_user)) -> dict:
    if not user:
        raise HTTPException(401, "Silakan masuk ke akun Anda terlebih dahulu")
    return user
