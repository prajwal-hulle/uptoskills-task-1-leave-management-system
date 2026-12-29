"""SQLite setup, password hashing and seed data (shared by admin and employee)."""
import hashlib, os, secrets, sqlite3
from datetime import datetime

DB_PATH = os.getenv("DB_PATH", "leave.db")
DEFAULT_BALANCE = {"casual": 12, "sick": 10, "earned": 15}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','employee')));
CREATE TABLE IF NOT EXISTS tokens(token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id), expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS balances(user_id INTEGER NOT NULL REFERENCES users(id),
  leave_type TEXT NOT NULL, days INTEGER NOT NULL CHECK(days >= 0),
  PRIMARY KEY(user_id, leave_type));
CREATE TABLE IF NOT EXISTS leaves(id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id), leave_type TEXT NOT NULL,
  start_date TEXT NOT NULL, end_date TEXT NOT NULL, days INTEGER NOT NULL,
  reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
  admin_comment TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,
  leave_id INTEGER NOT NULL REFERENCES leaves(id), action TEXT NOT NULL,
  by_user INTEGER NOT NULL REFERENCES users(id), comment TEXT, at TEXT NOT NULL);
"""

def connect():
    con = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def get_db():
    con = connect()
    try:
        yield con
    finally:
        con.close()

def now():
    return datetime.now().isoformat(timespec="seconds")

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000)
    return f"{salt}${digest.hex()}"

def verify_password(password, stored):
    return secrets.compare_digest(hash_password(password, stored.split("$")[0]), stored)

def create_user(con, name, email, password, role="employee"):
    uid = con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                      (name, email.lower(), hash_password(password), role)).lastrowid
    if role == "employee":
        con.executemany("INSERT INTO balances VALUES(?,?,?)",
                        [(uid, t, d) for t, d in DEFAULT_BALANCE.items()])
    return uid

def add_history(con, leave_id, action, user_id, comment=None):
    con.execute("INSERT INTO history(leave_id,action,by_user,comment,at) VALUES(?,?,?,?,?)",
                (leave_id, action, user_id, comment, now()))

def init_db():
    con = connect()
    con.executescript(SCHEMA)
    if not con.execute("SELECT 1 FROM users").fetchone():
        create_user(con, "Admin", "admin@company.com", "admin123", "admin")
        create_user(con, "Demo Employee", "employee@company.com", "emp123")
    con.close()
