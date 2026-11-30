"""Rute pemesanan kursi: hold, promo, konfirmasi data pemesan, bayar simulasi, tiket."""
import re

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import auth, booking, db, promo

router = APIRouter(prefix="/api")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class HoldReq(BaseModel):
    seats: list[str] = Field(..., min_length=1, max_length=6)


class PromoApplyReq(BaseModel):
    hold_token: str | None = None
    promo_code: str | None = Field(default=None, max_length=32)
    pay_method: str | None = Field(default=None, max_length=40)


class ConfirmReq(BaseModel):
    hold_id: int
    hold_token: str | None = None
    customer_name: str = Field(..., min_length=2, max_length=80)
    customer_email: str = Field(..., min_length=5, max_length=120)
    promo_code: str | None = Field(default=None, max_length=32)
    pay_method: str | None = Field(default=None, max_length=40)
    service_fee: int = 0


class PayReq(BaseModel):
    hold_token: str | None = None
    pay_method: str = Field(default="QRIS (Simulasi)", max_length=40)
    promo_code: str | None = Field(default=None, max_length=32)
    service_fee: int | None = None


def _err(e: booking.BookingError):
    return JSONResponse(status_code=e.status, content={"detail": e.msg, **e.extra})


@router.get("/promos")
def list_promos():
    return {"promos": promo.PROMOS}


@router.post("/showtimes/{showtime_id}/hold")
def hold_seats(showtime_id: int, req: HoldReq, c: db.Conn = Depends(db.get_conn)):
    try:
        return booking.hold(c, showtime_id, req.seats)
    except booking.BookingError as e:
        return _err(e)


@router.get("/holds/{hold_id}")
def get_hold(
    hold_id: int,
    token: str | None = None,
    x_hold_token: str | None = Header(None),
    c: db.Conn = Depends(db.get_conn),
):
    try:
        return booking.get_hold(c, hold_id, token or x_hold_token)
    except booking.BookingError as e:
        return _err(e)


@router.post("/holds/{hold_id}/promo")
def apply_hold_promo(
    hold_id: int,
    req: PromoApplyReq,
    x_hold_token: str | None = Header(None),
    user: dict | None = Depends(auth.optional_user),
    c: db.Conn = Depends(db.get_conn),
):
    try:
        return booking.apply_promo(
            c,
            hold_id,
            req.hold_token or x_hold_token,
            req.promo_code,
            pay_method=req.pay_method,
            user_id=user["id"] if user else None,
        )
    except booking.BookingError as e:
        return _err(e)


@router.delete("/holds/{hold_id}")
def release_hold(
    hold_id: int,
    token: str | None = None,
    x_hold_token: str | None = Header(None),
    c: db.Conn = Depends(db.get_conn),
):
    try:
        booking.release(c, hold_id, token or x_hold_token)
        return {"released": True}
    except booking.BookingError as e:
        return _err(e)


@router.post("/bookings")
def confirm_booking(
    req: ConfirmReq,
    x_hold_token: str | None = Header(None),
    user: dict | None = Depends(auth.optional_user),
    c: db.Conn = Depends(db.get_conn),
):
    name = req.customer_name.strip()
    email = req.customer_email.strip()
    if len(name) < 2:
        raise HTTPException(422, "Nama pemesan minimal 2 karakter")
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Alamat email tidak valid")
    try:
        return booking.confirm(
            c,
            req.hold_id,
            req.hold_token or x_hold_token,
            name,
            email,
            user_id=user["id"] if user else None,
            promo_code=req.promo_code,
            pay_method=req.pay_method,
            service_fee=req.service_fee,
        )
    except booking.BookingError as e:
        return _err(e)


@router.post("/bookings/{code}/pay")
def pay_booking(
    code: str,
    req: PayReq,
    x_hold_token: str | None = Header(None),
    user: dict | None = Depends(auth.optional_user),
    c: db.Conn = Depends(db.get_conn),
):
    try:
        return booking.pay(
            c,
            code,
            req.hold_token or x_hold_token,
            req.pay_method.strip() or "QRIS (Simulasi)",
            user_id=user["id"] if user else None,
            promo_code=req.promo_code,
            service_fee=req.service_fee,
        )
    except booking.BookingError as e:
        return _err(e)


@router.get("/bookings/{code}")
def get_ticket(code: str, c: db.Conn = Depends(db.get_conn)):
    try:
        return booking.ticket(c, code)
    except booking.BookingError as e:
        return _err(e)
