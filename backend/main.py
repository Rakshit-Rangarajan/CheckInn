import os
import re
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from .store import DATA, DEMO, SESSION_TTL, bootstrap, connect, hash_password, new_demo, token_hash, verify_password

COOKIE = "checkinn_session"
USERNAME = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
LABEL = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
MONEY = Annotated[Decimal, Field(gt=0, le=10000000, decimal_places=2)]
DEMO_ROLES = {"admin": 1, "warden": 2, "resident": 3}


@asynccontextmanager
async def lifespan(app):
    bootstrap()
    yield


app = FastAPI(title="CheckInn", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def protect_requests(request, call_next):
    if request.url.path.startswith("/api/"):
        if request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get("x-checkinn-request") != "1":
            return JSONResponse({"detail": "Missing request header."}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
    else:
        response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    username: USERNAME
    password: Annotated[str, Field(min_length=1, max_length=128)]


class Account(Login):
    password: Annotated[str, Field(min_length=12, max_length=128)]
    role: Literal["admin", "warden", "resident"]
    resident_id: int | None = None


class Room(Input):
    building: LABEL
    floor: LABEL
    name: LABEL
    capacity: Annotated[int, Field(ge=1, le=100)]


class Resident(Input):
    name: LABEL
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)] = ""

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address.")
        return value


class Placement(Input):
    room_id: int
    bed: Annotated[int, Field(ge=1, le=100)]


class ConvertedAmount(Input):
    currency: Literal["INR","USD","EUR","GBP","CAD","AUD","SGD","AED","LKR"] = "INR"
    rate: Annotated[Decimal, Field(gt=0, le=100000, decimal_places=6)] | None = None

    def in_paise(self):
        if self.currency != "INR" and self.rate is None:
            raise HTTPException(422, "Enter the exchange rate for this currency.")
        if self.currency == "INR" and self.rate not in (None, Decimal(1)):
            raise HTTPException(422, "INR uses an exchange rate of 1.")
        paise = int((self.amount * (self.rate or Decimal(1)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        if not 0 < paise <= 1000000000000:
            raise HTTPException(422, "Converted amount is outside the supported range.")
        return paise

    def save_conversion(self, db, kind, record_id):
        if self.currency == "INR":
            return
        db.execute("INSERT INTO conversions VALUES(?,?,?,?,?)",
                   (kind, record_id, self.currency, str(self.amount), str(self.rate)))


class Charge(ConvertedAmount):
    resident_id: int
    kind: Literal["Rent", "Deposit", "Other"]
    amount: MONEY
    due: date


class Payment(ConvertedAmount):
    amount: MONEY
    method: Literal["Cash", "UPI", "Bank transfer", "Card", "Other"]


class Ticket(Input):
    resident_id: int | None = None
    title: LABEL
    details: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class TicketStatus(Input):
    status: Literal["Open", "In progress", "Resolved"]


def require(condition, message, status=400):
    if not condition:
        raise HTTPException(status, message)


def find(db, table, identifier):
    row = db.execute(f"SELECT * FROM {table} WHERE id = ?", (identifier,)).fetchone()
    require(row, "Record not found.", 404)
    return row


def rows(db, query, params=()):
    return [dict(row) for row in db.execute(query, params)]


def session_parts(request):
    cookie = request.cookies.get(COOKIE, "")
    if DEMO:
        key, _, token = cookie.partition(".")
        if re.fullmatch(r"[a-f0-9]{32}", key) and re.fullmatch(r"[a-f0-9]{64}", token):
            path = DATA / f"demo-{key}.sqlite3"
            if path.is_file():
                return path, token
        return None, None
    if re.fullmatch(r"[a-f0-9]{64}", cookie):
        return DATA / "checkinn.sqlite3", cookie
    return None, None


def save_session(request, response, db, user_id, prefix=""):
    token = secrets.token_hex(32)
    db.execute("DELETE FROM sessions WHERE expires <= ?", (int(time.time()),))
    db.execute("INSERT INTO sessions VALUES (?,?,?)", (token_hash(token), user_id, int(time.time()) + SESSION_TTL))
    response.set_cookie(COOKIE, prefix + token, max_age=SESSION_TTL, httponly=True,
                        secure=request.url.scheme == "https" or bool(os.getenv("RENDER")),
                        samesite="lax")


def identity(request: Request):
    path, token = session_parts(request)
    require(path, "Sign in to continue.", 401)
    with connect(path) as db:
        user = db.execute("""SELECT u.id,u.username,u.role,u.resident_id FROM sessions s
                             JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>?""",
                          (token_hash(token), int(time.time()))).fetchone()
        require(user, "Sign in to continue.", 401)
        yield db, user


def staff(user):
    require(user["role"] in {"admin", "warden"}, "Staff access required.", 403)


def admin(user):
    require(user["role"] == "admin", "Administrator access required.", 403)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/config")
def config():
    return {"demo": DEMO, "currency": "INR"}


@app.post("/api/demo")
def start_demo(request: Request, response: Response):
    require(DEMO, "Demo mode is disabled.", 404)
    key = secrets.token_hex(16)
    path = new_demo(key)
    require(path, "Demo capacity reached. Try again later.", 503)
    with connect(path) as db:
        save_session(request, response, db, 1, f"{key}.")
    return {"ok": True}


@app.post("/api/demo/{role}")
def switch_demo(role: Literal["admin", "warden", "resident"], request: Request,
                response: Response, current=Depends(identity, scope="function")):
    require(DEMO, "Demo mode is disabled.", 404)
    db, _ = current
    key, _, old = request.cookies[COOKIE].partition(".")
    db.execute("DELETE FROM sessions WHERE token=?", (token_hash(old),))
    save_session(request, response, db, DEMO_ROLES[role], f"{key}.")
    return {"ok": True}


@app.post("/api/login")
def login(data: Login, request: Request, response: Response):
    require(not DEMO, "Use the demo entry point.", 404)
    with connect(DATA / "checkinn.sqlite3") as db:
        user = db.execute("SELECT * FROM users WHERE username=?", (data.username,)).fetchone()
        stored = user["password"] if user else "00" * 16 + ":" + "00" * 64
        valid = verify_password(data.password, stored)
        require(user and valid, "Invalid username or password.", 401)
        _, old = session_parts(request)
        if old:
            db.execute("DELETE FROM sessions WHERE token=?", (token_hash(old),))
        save_session(request, response, db, user["id"])
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    path, token = session_parts(request)
    if path:
        with connect(path) as db:
            db.execute("DELETE FROM sessions WHERE token=?", (token_hash(token),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.exception_handler(sqlite3.IntegrityError)
async def conflict(request, error):
    return JSONResponse({"detail": "That record conflicts with an existing entry."}, status_code=409)


CHARGES = """
SELECT c.*,fx.currency AS original_currency,fx.original AS original_amount,fx.rate AS exchange_rate,r.name AS resident, COALESCE(SUM(p.amount),0) AS paid,
       c.amount-COALESCE(SUM(p.amount),0) AS balance
FROM charges c JOIN residents r ON r.id=c.resident_id
LEFT JOIN conversions fx ON fx.kind='add_charge' AND fx.record_id=c.id
LEFT JOIN payments p ON c.id=p.charge_id
"""


@app.get("/api/workspace")
def workspace(current=Depends(identity, scope="function")):
    db, user = current
    db.execute("BEGIN")
    resident = user["resident_id"]
    restricted = user["role"] == "resident"
    where = " WHERE c.resident_id=?" if restricted else ""
    params = (resident,) if restricted else ()
    return {
        "user": dict(user),
        "rooms": rows(db, "SELECT * FROM rooms ORDER BY building,floor,name") if not restricted else [],
        "residents": rows(db, "SELECT * FROM residents" + (" WHERE id=?" if restricted else "") + " ORDER BY name", params),
        "stays": rows(db, """SELECT s.*,rm.name AS room, rm.building FROM stays s JOIN rooms rm ON rm.id=s.room_id"""
                      + (" WHERE s.resident_id=?" if restricted else "") + " ORDER BY s.id DESC", params),
        "charges": rows(db, CHARGES + where + " GROUP BY c.id ORDER BY c.due DESC,c.id DESC", params),
        "payments": rows(db, """SELECT p.*,r.name AS resident,c.kind FROM payments p
                                JOIN charges c ON c.id=p.charge_id JOIN residents r ON r.id=c.resident_id"""
                         + where + " ORDER BY p.id DESC", params),
        "requests": rows(db, """SELECT q.*,r.name AS resident,rm.name AS room FROM requests q
                                JOIN residents r ON r.id=q.resident_id LEFT JOIN rooms rm ON rm.id=q.room_id"""
                         + (" WHERE q.resident_id=?" if restricted else "") + " ORDER BY q.id DESC", params),
        "users": rows(db, "SELECT id,username,role,resident_id FROM users ORDER BY username")
                 if user["role"] == "admin" else [],
    }


@app.post("/api/rooms")
def add_room(data: Room, current=Depends(identity, scope="function")):
    db, user = current
    staff(user)
    cursor = db.execute("INSERT INTO rooms(building,floor,name,capacity) VALUES (?,?,?,?)",
                        (data.building, data.floor, data.name, data.capacity))
    return {"id": cursor.lastrowid}


@app.put("/api/rooms/{room_id}")
def edit_room(room_id: int, data: Room, current=Depends(identity, scope="function")):
    db, user = current
    staff(user)
    db.execute("BEGIN IMMEDIATE")
    find(db, "rooms", room_id)
    require(not db.execute("SELECT 1 FROM residents WHERE room_id=? AND bed>?", (room_id, data.capacity)).fetchone(),
            "Move residents from beds above the new capacity first.", 409)
    db.execute("UPDATE rooms SET building=?,floor=?,name=?,capacity=? WHERE id=?",
               (data.building, data.floor, data.name, data.capacity, room_id))
    return {"ok": True}


@app.post("/api/residents")
def add_resident(data: Resident, current=Depends(identity, scope="function")):
    db, user = current
    staff(user)
    cursor = db.execute("INSERT INTO residents(name,email,phone) VALUES (?,?,?)",
                        (data.name, data.email, data.phone))
    return {"id": cursor.lastrowid}


@app.put("/api/residents/{resident_id}")
def edit_resident(resident_id: int, data: Resident, current=Depends(identity, scope="function")):
    db, user = current
    staff(user)
    find(db, "residents", resident_id)
    db.execute("UPDATE residents SET name=?,email=?,phone=? WHERE id=?",
               (data.name, data.email, data.phone, resident_id))
    return {"ok": True}


@app.post("/api/residents/{resident_id}/placement")
def assign(resident_id: int, data: Placement, current=Depends(identity, scope="function")):
    db, user = current
    staff(user)
    db.execute("BEGIN IMMEDIATE")
    resident = find(db, "residents", resident_id)
    room = find(db, "rooms", data.room_id)
    require(data.bed <= room["capacity"], "Bed number exceeds room capacity.")
    if (resident["room_id"], resident["bed"]) == (data.room_id, data.bed):
        return {"ok": True}
    require(not db.execute("SELECT 1 FROM residents WHERE room_id=? AND bed=?", (data.room_id, data.bed)).fetchone(),
            "That bed is already occupied.", 409)
    db.execute("UPDATE stays SET ended=CURRENT_TIMESTAMP WHERE resident_id=? AND ended IS NULL", (resident_id,))
    db.execute("INSERT INTO stays(resident_id,room_id,bed) VALUES (?,?,?)", (resident_id, data.room_id, data.bed))
    db.execute("""UPDATE residents SET room_id=?,bed=?,checked_out=NULL,
                  checked_in=CASE WHEN room_id IS NULL THEN CURRENT_TIMESTAMP ELSE checked_in END WHERE id=?""",
               (data.room_id, data.bed, resident_id))
    return {"ok": True}


@app.post("/api/residents/{resident_id}/checkout")
def checkout(resident_id: int, current=Depends(identity, scope="function")):
    db, user = current
    staff(user)
    db.execute("BEGIN IMMEDIATE")
    find(db, "residents", resident_id)
    db.execute("UPDATE stays SET ended=CURRENT_TIMESTAMP WHERE resident_id=? AND ended IS NULL", (resident_id,))
    db.execute("""UPDATE residents SET room_id=NULL,bed=NULL,checked_out=CURRENT_TIMESTAMP
                  WHERE id=? AND room_id IS NOT NULL""", (resident_id,))
    return {"ok": True}


@app.post("/api/charges")
def add_charge(data: Charge, current=Depends(identity, scope="function")):
    db, user = current
    staff(user)
    find(db, "residents", data.resident_id)
    cursor = db.execute("INSERT INTO charges(resident_id,kind,amount,due) VALUES (?,?,?,?)",
                        (data.resident_id, data.kind, data.in_paise(), data.due.isoformat()))
    data.save_conversion(db, "add_charge", cursor.lastrowid)
    return {"id": cursor.lastrowid}


@app.post("/api/charges/{charge_id}/payments")
def record_payment(charge_id: int, data: Payment, current=Depends(identity, scope="function")):
    db, user = current
    staff(user)
    db.execute("BEGIN IMMEDIATE")
    charge = find(db, "charges", charge_id)
    paid = db.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE charge_id=?", (charge_id,)).fetchone()[0]
    amount = data.in_paise()
    require(amount <= charge["amount"] - paid, "Payment exceeds the outstanding balance.", 409)
    cursor = db.execute("INSERT INTO payments(charge_id,amount,method) VALUES (?,?,?)",
                        (charge_id, amount, data.method))
    data.save_conversion(db, "record_payment", cursor.lastrowid)
    return {"id": cursor.lastrowid}


@app.get("/api/payments/{payment_id}/receipt")
def receipt(payment_id: int, current=Depends(identity, scope="function")):
    db, user = current
    payment = db.execute("""SELECT p.*,c.kind,c.resident_id,r.name FROM payments p JOIN charges c ON c.id=p.charge_id
                            JOIN residents r ON r.id=c.resident_id WHERE p.id=?""", (payment_id,)).fetchone()
    require(payment and (user["role"] != "resident" or payment["resident_id"] == user["resident_id"]),
            "Receipt not found.", 404)
    body = (f"CHECKINN PAYMENT RECEIPT\n\nReceipt #CI-{payment_id:06d}\nResident: {payment['name']}\n"
            f"Charge: {payment['kind']}\nAmount: INR {Decimal(payment['amount']) / 100:,.2f}\n"
            f"Method: {payment['method']}\nRecorded: {payment['paid']} UTC\n")
    fx = db.execute("SELECT * FROM conversions WHERE kind='record_payment' AND record_id=?", (payment_id,)).fetchone()
    if fx:
        body += f"Paid in: {fx['currency']} {fx['original']}\nExchange rate: INR {fx['rate']} per {fx['currency']}\n"
    return Response(body, media_type="text/plain", headers={
        "Content-Disposition": f'attachment; filename="checkinn-receipt-{payment_id:06d}.txt"'
    })


@app.post("/api/requests")
def add_ticket(data: Ticket, current=Depends(identity, scope="function")):
    db, user = current
    identifier = user["resident_id"] if user["role"] == "resident" else data.resident_id
    resident = find(db, "residents", identifier)
    require(resident["room_id"], "Assign a bed before submitting a maintenance request.", 409)
    cursor = db.execute("INSERT INTO requests(resident_id,room_id,title,details) VALUES (?,?,?,?)",
                        (identifier, resident["room_id"], data.title, data.details))
    return {"id": cursor.lastrowid}


@app.put("/api/requests/{request_id}")
def update_ticket(request_id: int, data: TicketStatus, current=Depends(identity, scope="function")):
    db, user = current
    staff(user)
    find(db, "requests", request_id)
    db.execute("UPDATE requests SET status=? WHERE id=?", (data.status, request_id))
    return {"ok": True}


@app.post("/api/users")
def create_account(data: Account, current=Depends(identity, scope="function")):
    db, user = current
    admin(user)
    require(not DEMO, "Account creation is available in a live workspace.", 403)
    require((data.role == "resident") == (data.resident_id is not None), "Link resident accounts to a resident record.")
    if data.resident_id is not None:
        find(db, "residents", data.resident_id)
    cursor = db.execute("INSERT INTO users(username,password,role,resident_id) VALUES (?,?,?,?)",
                        (data.username, hash_password(data.password), data.role, data.resident_id))
    return {"id": cursor.lastrowid}


FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if (FRONTEND / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")


@app.get("/")
def home():
    if not (FRONTEND / "index.html").is_file():
        return Response("Build the React frontend or run the Vite development server.", status_code=503)
    return FileResponse(FRONTEND / "index.html")
