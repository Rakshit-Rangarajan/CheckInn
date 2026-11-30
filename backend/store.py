import hashlib
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

DEMO = os.getenv("CHECKINN_DEMO") == "1"
DATA = Path(os.getenv("CHECKINN_DATA_DIR", "data")).resolve()
SESSION_TTL = 12 * 60 * 60
DEMO_CREATION_LOCK = Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversions(kind TEXT, record_id INTEGER, currency TEXT, original TEXT, rate TEXT, PRIMARY KEY(kind,record_id));
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY, building TEXT NOT NULL, floor TEXT NOT NULL,
    name TEXT NOT NULL, capacity INTEGER NOT NULL, UNIQUE (building, floor, name)
);
CREATE TABLE IF NOT EXISTS residents (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL COLLATE NOCASE UNIQUE,
    phone TEXT NOT NULL DEFAULT '',
    room_id INTEGER REFERENCES rooms(id), bed INTEGER, checked_in TEXT, checked_out TEXT,
    CHECK ((room_id IS NULL AND bed IS NULL) OR (room_id IS NOT NULL AND bed IS NOT NULL)),
    UNIQUE (room_id, bed)
);
CREATE TABLE IF NOT EXISTS stays (
    id INTEGER PRIMARY KEY, resident_id INTEGER NOT NULL REFERENCES residents(id),
    room_id INTEGER NOT NULL REFERENCES rooms(id), bed INTEGER NOT NULL,
    started TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, ended TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS current_stay ON stays(resident_id) WHERE ended IS NULL;
CREATE TABLE IF NOT EXISTS charges (
    id INTEGER PRIMARY KEY, resident_id INTEGER NOT NULL REFERENCES residents(id),
    kind TEXT NOT NULL CHECK (kind IN ('Rent','Deposit','Other')),
    amount INTEGER NOT NULL CHECK (amount > 0), due TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY, charge_id INTEGER NOT NULL REFERENCES charges(id),
    amount INTEGER NOT NULL CHECK (amount > 0), method TEXT NOT NULL,
    paid TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY, resident_id INTEGER NOT NULL REFERENCES residents(id),
    room_id INTEGER REFERENCES rooms(id), title TEXT NOT NULL, details TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','In progress','Resolved')),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN ('admin','warden','resident')),
    resident_id INTEGER UNIQUE REFERENCES residents(id),
    CHECK ((role = 'resident') = (resident_id IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL
);
"""


@contextmanager
def connect(path):
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    if DEMO:
        db.execute("PRAGMA max_page_count = 256")
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize(path):
    with connect(path) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{digest.hex()}"


def verify_password(password, stored):
    return secrets.compare_digest(hash_password(password, stored.split(":")[0]), stored)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def bootstrap():
    DATA.mkdir(parents=True, exist_ok=True)
    if DEMO:
        for existing in DATA.glob("demo-*.sqlite3"):
            initialize(existing)
        return
    initialize(DATA / "checkinn.sqlite3")
    with connect(DATA / "checkinn.sqlite3") as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT id FROM users WHERE role='admin'").fetchone():
            return
        password = os.getenv("CHECKINN_ADMIN_PASSWORD", "")
        if len(password) < 12:
            raise RuntimeError("Set CHECKINN_ADMIN_PASSWORD to at least 12 characters for initial setup.")
        db.execute("INSERT INTO users(username,password,role) VALUES (?,?, 'admin')",
                   (os.getenv("CHECKINN_ADMIN_USERNAME", "admin"), hash_password(password)))


def new_demo(key):
    path = DATA / f"demo-{key}.sqlite3"
    with DEMO_CREATION_LOCK:
        # Expired sessions are reclaimed when another demo starts.
        for old in DATA.glob("demo-*.sqlite3"):
            if time.time() - old.stat().st_mtime > SESSION_TTL + 60:
                old.unlink(missing_ok=True)
        if sum(1 for _ in DATA.glob("demo-*.sqlite3")) >= 200:
            return None
        initialize(path)
    with connect(path) as db:
        db.executemany("INSERT INTO rooms VALUES (?,?,?,?,?)", [
            (1, "Maple House", "1", "101", 4),
            (2, "Maple House", "1", "102", 4),
            (3, "Maple House", "2", "201", 2),
            (4, "Cedar House", "1", "103", 4),
            (5, "Cedar House", "2", "204", 2),
        ])
        db.executemany(
            """INSERT INTO residents(id,name,email,room_id,bed,checked_in)
               VALUES (?,?,?,?,?,date('now','-14 days'))""",
            [(i, name, f"guest{i}@example.test", room, bed) for i, (name, room, bed) in enumerate([
                ("Ananya Rao", 1, 1), ("Diya Shah", 1, 2), ("Maya Iyer", 1, 3),
                ("Aarav Mehta", 2, 1), ("Kabir Sen", 2, 2), ("Riya Kapur", 3, 1),
                ("Neha Das", 3, 2), ("Arjun Menon", 4, 1), ("Ishaan Nair", 4, 2),
                ("Sara Joseph", 5, 1), ("Leah Roy", 5, 2),
            ], 1)])
        db.execute("""INSERT INTO stays(resident_id,room_id,bed,started)
                      SELECT id,room_id,bed,checked_in FROM residents""")
        db.execute("""INSERT INTO charges(resident_id,kind,amount,due)
                      SELECT id,'Rent',650000,date('now','-2 days') FROM residents""")
        db.execute("INSERT INTO payments(charge_id,amount,method) SELECT id,amount,'UPI' FROM charges WHERE id<=8")
        db.executemany("INSERT INTO requests(resident_id,room_id,title,details,status) VALUES (?,?,?,?,?)", [
            (1, 1, "Desk light flickering", "The light above the study desk flickers after use.", "Open"),
            (6, 3, "Loose cupboard hinge", "One cupboard door is difficult to close.", "In progress"),
            (8, 4, "Slow sink drain", "Water is draining slowly in the shared washroom.", "Open"),
        ])
        db.executemany("INSERT INTO users(id,username,password,role,resident_id) VALUES (?,?,?,?,?)", [
            (1, "demo-admin", "", "admin", None), (2, "demo-warden", "", "warden", None),
            (3, "demo-resident", "", "resident", 1),
        ])
    return path
