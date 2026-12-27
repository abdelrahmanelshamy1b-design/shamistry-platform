#!/usr/bin/env python3
"""
SHAMISTRY Chemistry Academy Platform — Backend (FastAPI + SQLite)
100% Free, Self-Hosted / Cloud-Ready, Activation-Code Protected YouTube Unlisted Learning Platform
Built for Mr. Abdelrahman (Senior 1, Senior 2, Senior 3 Chemistry).
"""

from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
IS_VERCEL = bool(os.environ.get("VERCEL"))
DATA_DIR = Path("/tmp") if IS_VERCEL else BASE_DIR
DB_PATH = DATA_DIR / "shamistry.db"
SECRET_KEY_PATH = DATA_DIR / ".session_secret"

COOKIE_NAME = "shamistry_session"


def get_session_secret() -> bytes:
    env_key = os.environ.get("SHAMISTRY_SECRET_KEY")
    if env_key:
        return env_key.encode("utf-8")
    if IS_VERCEL:
        return b"shamistry-vercel-session-key-2026-abdelrahman"
    if SECRET_KEY_PATH.exists():
        return SECRET_KEY_PATH.read_bytes().strip()
    key = secrets.token_hex(32).encode("utf-8")
    SECRET_KEY_PATH.write_bytes(key)
    return key


SESSION_SECRET = get_session_secret()


# ---------------------------------------------------------------------------
# Security helpers (stdlib PBKDF2-SHA256 + HMAC-SHA256 signed cookies)
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_b64, dk_b64 = stored.split("$", 1)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_session_token(user_id: int, role: str) -> str:
    exp = int((datetime.now(timezone.utc) + timedelta(days=14)).timestamp())
    payload = f"{user_id}:{role}:{exp}"
    sig = hmac.new(SESSION_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_session_token(token: str) -> Optional[tuple[int, str]]:
    try:
        user_id_s, role, exp_s, sig = token.split(":", 3)
        payload = f"{user_id_s}:{role}:{exp_s}"
        expected = hmac.new(SESSION_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        if int(exp_s) < int(datetime.now(timezone.utc).timestamp()):
            return None
        return int(user_id_s), role
    except Exception:
        return None


def extract_youtube_id(url_or_id: str) -> str:
    s = url_or_id.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    patterns = [
        r"(?:youtu\.be/)([A-Za-z0-9_-]{11})",
        r"(?:youtube\.com/watch\?.*?v=)([A-Za-z0-9_-]{11})",
        r"(?:youtube\.com/embed/)([A-Za-z0-9_-]{11})",
        r"(?:youtube\.com/shorts/)([A-Za-z0-9_-]{11})",
        r"(?:youtube-nocookie\.com/embed/)([A-Za-z0-9_-]{11})",
    ]
    for pat in patterns:
        m = re.search(pat, s)
        if m:
            return m.group(1)
    raise HTTPException(status_code=400, detail="Invalid YouTube URL or Video ID")


def generate_code_string(prefix: str = "SHAM") -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # Avoid confusing 0/O/1/I
    p1 = "".join(secrets.choice(alphabet) for _ in range(4))
    p2 = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"{prefix.upper()}-{p1}-{p2}"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Database layer (SQLite)
# ---------------------------------------------------------------------------

def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = get_db()
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT NOT NULL UNIQUE,
        grade TEXT NOT NULL DEFAULT 'sec3',
        role TEXT NOT NULL DEFAULT 'student',
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS lessons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        grade TEXT NOT NULL,
        chapter TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        youtube_id TEXT NOT NULL,
        duration TEXT NOT NULL DEFAULT '',
        pdf_url TEXT NOT NULL DEFAULT '',
        is_free INTEGER NOT NULL DEFAULT 0,
        order_index INTEGER NOT NULL DEFAULT 1,
        highlights_json TEXT NOT NULL DEFAULT '[]',
        quiz_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS activation_codes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL UNIQUE,
        scope_type TEXT NOT NULL,         -- 'lesson', 'grade', 'all'
        scope_value TEXT NOT NULL,        -- lesson_id, 'sec1'|'sec2'|'sec3', or 'all'
        max_views INTEGER NOT NULL DEFAULT 5,     -- 0 = unlimited
        validity_days INTEGER NOT NULL DEFAULT 30,-- 0 = never expires
        note TEXT NOT NULL DEFAULT '',
        is_revoked INTEGER NOT NULL DEFAULT 0,
        redeemed_by_user_id INTEGER,
        redeemed_at TEXT,
        expires_at TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (redeemed_by_user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS lesson_views (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        lesson_id INTEGER NOT NULL,
        code_id INTEGER,
        views_count INTEGER NOT NULL DEFAULT 0,
        last_viewed_at TEXT NOT NULL,
        UNIQUE(user_id, lesson_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (lesson_id) REFERENCES lessons(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS quiz_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        lesson_id INTEGER NOT NULL,
        score INTEGER NOT NULL,
        total INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (lesson_id) REFERENCES lessons(id) ON DELETE CASCADE
    );
    """)

    # Seed Admin account if missing
    admin = cur.execute("SELECT id FROM users WHERE role = 'admin'").fetchone()
    if not admin:
        cur.execute(
            "INSERT INTO users (name, phone, grade, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("Mr. Abdelrahman", "admin", "sec3", "admin", hash_password("shamistry2026"), utc_now_iso()),
        )

    # Seed initial real SHAMISTRY Chapter 5 lessons if empty
    lesson_count = cur.execute("SELECT COUNT(*) AS c FROM lessons").fetchone()["c"]
    if lesson_count == 0:
        highlights_alc = [
            {"time": 33,   "label": "00:33 — High-Yield Exam Point", "type": "EXAM"},
            {"time": 299,  "label": "04:59 — Converted Alcohol (Red Spirit)", "type": "FUN"},
            {"time": 1167, "label": "19:27 — Boiling Point & Hydrogen Bonding", "type": "EXAM"},
            {"time": 1375, "label": "22:55 — Ethanol vs Ethylene Glycol vs Glycerol", "type": "TIP"},
            {"time": 2472, "label": "41:12 — Ester Trap: Cannot Start with 1 Carbon", "type": "TRAP"},
            {"time": 2880, "label": "48:00 — IUPAC Name Correction Question", "type": "TRAP"},
            {"time": 3323, "label": "55:23 — 2024 Exam Question: C3H8O2 (Dihydric Alcohol)", "type": "EXAM"},
        ]
        quiz_alc = [
            {
                "question": "Which of the following compounds has the HIGHEST boiling point?",
                "options": ["Ethanol (C2H5OH)", "Ethylene glycol C2H4(OH)2", "Glycerol C3H5(OH)3", "Dimethyl ether (CH3OCH3)"],
                "correct": 2,
                "explanation": "Glycerol has 3 polar hydroxyl (-OH) groups, forming the greatest number of intermolecular hydrogen bonds (b.p. = 290°C)."
            },
            {
                "question": "The chemical formula C3H8O2 represents which of the following compounds? (1st Session 2024)",
                "options": ["Propanoic acid and ethyl formate", "1,2-dihydroxy propane and 1,3-dihydroxy propane", "Propanal and propanone", "Ethyl methyl ether and propanol"],
                "correct": 1,
                "explanation": "C3H8O2 follows the general formula CnH2n+2O2 (Alkane + O2), which corresponds to a Dihydric Alcohol, NOT a carboxylic acid or ester (CnH2nO2)."
            },
            {
                "question": "Why are the first members of alcohols completely miscible with water?",
                "options": ["Because they have high molecular mass", "Due to polar -OH groups forming hydrogen bonds with water", "Because they are strong ionic bases", "Because they contain double bonds"],
                "correct": 1,
                "explanation": "The polar hydroxyl group (-OH) in lower alcohols forms hydrogen bonds with water molecules."
            },
            {
                "question": "What are the main components of converted alcohol (Red Spirit)?",
                "options": ["85% ethanol + 5% methanol + pyridine & colored dyes", "50% ethanol + 50% acetone", "95% methanol + 5% water", "85% glycerol + 15% ethanol"],
                "correct": 0,
                "explanation": "Red spirit contains 85% ethanol + 5% toxic methanol + bad-smelling pyridine & colored dyes to prevent drinking it."
            }
        ]

        cur.execute(
            """INSERT INTO lessons
            (grade, chapter, title, description, youtube_id, duration, pdf_url, is_free, order_index, highlights_json, quiz_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "sec3",
                "Chapter 5",
                "Lecture 2 — Alcohols: Physical Properties & Exam Practice",
                "Complete explanation of Alcohols physical properties (Hydrogen Bonding, Boiling Point, Solubility, Red Spirit) plus high-yield Sec 3 exam practice questions.",
                "TFq8gYH2M-M",
                "01:16:03",
                "",
                0,
                2,
                json.dumps(highlights_alc, ensure_ascii=False),
                json.dumps(quiz_alc, ensure_ascii=False),
                utc_now_iso(),
            ),
        )
        lesson1_id = cur.lastrowid

        cur.execute(
            """INSERT INTO lessons
            (grade, chapter, title, description, youtube_id, duration, pdf_url, is_free, order_index, highlights_json, quiz_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "sec3",
                "Chapter 5",
                "Free Preview — Alcohols Highlights & Quick Quiz",
                "Free sample lesson inside Chapter 5 (Organic Chemistry) so you can experience THE SHAMISTRY video quality, timestamped exam tricks, and auto-graded quizzes.",
                "TFq8gYH2M-M",
                "01:16:03",
                "",
                1,
                0,
                json.dumps(highlights_alc[:3], ensure_ascii=False),
                json.dumps(quiz_alc[:2], ensure_ascii=False),
                utc_now_iso(),
            ),
        )

        # Seed ready-to-test activation codes (Lesson, Chapter 5, and Full Sec 3)
        seed_codes = [
            ("SHAM-CH5-0001",  "chapter", "sec3:Chapter 5", 5,  30, "Chapter 5 (Organic Chemistry) Full Access"),
            ("SHAM-SEC3-0001", "lesson",  str(lesson1_id),  5,  30, "Single Lecture Access — Alcohols"),
            ("SHAM-SEC3-0002", "lesson",  str(lesson1_id),  5,  30, "Single Lecture Access — Alcohols"),
            ("SHAM-VIP3-2026", "grade",   "sec3",           10, 30, "Full Sec 3 General Secondary Pack"),
        ]
        for code, stype, sval, mv, vd, note in seed_codes:
            cur.execute(
                """INSERT OR IGNORE INTO activation_codes
                (code, scope_type, scope_value, max_views, validity_days, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (code, stype, sval, mv, vd, note, utc_now_iso()),
            )

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# FastAPI App & Auth Dependencies
# ---------------------------------------------------------------------------

app = FastAPI(title="SHAMISTRY Chemistry Academy")
init_db()


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def get_current_user(request: Request) -> Optional[dict[str, Any]]:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    parsed = verify_session_token(token)
    if not parsed:
        return None
    user_id, _ = parsed
    conn = get_db()
    row = conn.execute(
        "SELECT id, name, phone, grade, role, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def require_user(user: Optional[dict[str, Any]] = Depends(get_current_user)) -> dict[str, Any]:
    if not user:
        raise HTTPException(status_code=401, detail="يرجى تسجيل الدخول أولاً")
    return user


def require_admin(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="غير مسموح — خاص بلوحة تحكم المدرس فقط")
    return user


def check_lesson_access(conn: sqlite3.Connection, user: Optional[dict[str, Any]], lesson: sqlite3.Row) -> dict[str, Any]:
    """Return access status without leaking YouTube ID if locked."""
    if lesson["is_free"]:
        return {"unlocked": True, "reason": "free", "remaining_views": None, "code_id": None}
    if not user:
        return {"unlocked": False, "reason": "login_required", "remaining_views": None, "code_id": None}
    if user["role"] == "admin":
        return {"unlocked": True, "reason": "admin", "remaining_views": None, "code_id": None}

    now_iso = utc_now_iso()
    chapter_key = f"{lesson['grade']}:{lesson['chapter']}"
    codes = conn.execute(
        """SELECT * FROM activation_codes
        WHERE redeemed_by_user_id = ?
          AND is_revoked = 0
          AND (expires_at IS NULL OR expires_at > ?)
          AND (
              scope_type = 'all'
              OR (scope_type = 'grade' AND scope_value = ?)
              OR (scope_type = 'chapter' AND (scope_value = ? OR scope_value = ?))
              OR (scope_type = 'lesson' AND scope_value = ?)
          )
        ORDER BY max_views = 0 DESC, max_views DESC""",
        (user["id"], now_iso, lesson["grade"], chapter_key, lesson["chapter"], str(lesson["id"])),
    ).fetchall()

    if not codes:
        return {"unlocked": False, "reason": "code_required", "remaining_views": None, "code_id": None}

    view_row = conn.execute(
        "SELECT views_count FROM lesson_views WHERE user_id = ? AND lesson_id = ?",
        (user["id"], lesson["id"]),
    ).fetchone()
    used_views = view_row["views_count"] if view_row else 0

    for c in codes:
        mv = c["max_views"]
        if mv == 0:
            return {"unlocked": True, "reason": "code", "remaining_views": None, "code_id": c["id"], "expires_at": c["expires_at"]}
        if used_views < mv:
            return {"unlocked": True, "reason": "code", "remaining_views": mv - used_views, "code_id": c["id"], "expires_at": c["expires_at"]}

    return {"unlocked": False, "reason": "views_exhausted", "remaining_views": 0, "code_id": None}


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------

VALID_GRADES_PATTERN = "^(sec3|sec2_gen|sec2_bac|sec1)$"


class RegisterReq(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    phone: str = Field(..., min_length=6, max_length=25)
    grade: str = Field("sec3", pattern=VALID_GRADES_PATTERN)
    password: str = Field(..., min_length=4, max_length=64)


class LoginReq(BaseModel):
    phone: str
    password: str


class RedeemReq(BaseModel):
    code: str = Field(..., min_length=4, max_length=40)


class HighlightItem(BaseModel):
    time: int
    label: str
    type: str = "TIP"


class QuizQuestion(BaseModel):
    question: str
    options: list[str]
    correct: int
    explanation: str = ""


class LessonCreateReq(BaseModel):
    grade: str = Field(..., pattern=VALID_GRADES_PATTERN)
    chapter: str = Field(..., min_length=1, max_length=120)
    title: str = Field(..., min_length=2, max_length=160)
    description: str = ""
    youtube_url: str
    duration: str = ""
    pdf_url: str = ""
    is_free: bool = False
    order_index: int = 1
    highlights: list[HighlightItem] = []
    quiz: list[QuizQuestion] = []


class CodeGenerateReq(BaseModel):
    scope_type: str = Field(..., pattern="^(lesson|chapter|grade|all)$")
    scope_value: str
    count: int = Field(10, ge=1, le=200)
    max_views: int = Field(5, ge=0, le=999)
    validity_days: int = Field(30, ge=0, le=365)
    prefix: str = Field("SHAM", min_length=2, max_length=8)
    note: str = ""


class QuizSubmitReq(BaseModel):
    answers: list[int]


class ChangePasswordReq(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=4, max_length=64)


# ---------------------------------------------------------------------------
# Auth Routes
# ---------------------------------------------------------------------------

@app.post("/api/auth/register")
def register(req: RegisterReq, response: Response):
    phone = re.sub(r"\s+", "", req.phone)
    if phone.lower() == "admin":
        raise HTTPException(status_code=400, detail="لا يمكن استخدام هذا الاسم")
    conn = get_db()
    exists = conn.execute("SELECT id FROM users WHERE phone = ?", (phone,)).fetchone()
    if exists:
        conn.close()
        raise HTTPException(status_code=409, detail="رقم التليفون مسجل بالفعل — جرّب تسجيل الدخول")

    cur = conn.cursor()
    cur.execute(
        "INSERT INTO users (name, phone, grade, role, password_hash, created_at) VALUES (?, ?, ?, 'student', ?, ?)",
        (req.name.strip(), phone, req.grade, hash_password(req.password), utc_now_iso()),
    )
    user_id = cur.lastrowid
    conn.commit()
    user = dict(cur.execute("SELECT id, name, phone, grade, role, created_at FROM users WHERE id = ?", (user_id,)).fetchone())
    conn.close()

    token = create_session_token(user_id, "student")
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=14 * 86400)
    return {"user": user}


@app.post("/api/auth/login")
def login(req: LoginReq, response: Response):
    phone = re.sub(r"\s+", "", req.phone)
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE LOWER(phone) = LOWER(?)", (phone,)).fetchone()
    conn.close()
    if not row or not verify_password(req.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="رقم التليفون أو كلمة السر غير صحيحة")

    token = create_session_token(row["id"], row["role"])
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=14 * 86400)
    return {
        "user": {
            "id": row["id"],
            "name": row["name"],
            "phone": row["phone"],
            "grade": row["grade"],
            "role": row["role"],
        }
    }


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: Optional[dict[str, Any]] = Depends(get_current_user)):
    if not user:
        return {"user": None, "active_codes": []}
    conn = get_db()
    codes = conn.execute(
        """SELECT code, scope_type, scope_value, max_views, redeemed_at, expires_at, note
        FROM activation_codes
        WHERE redeemed_by_user_id = ? AND is_revoked = 0
        ORDER BY redeemed_at DESC""",
        (user["id"],),
    ).fetchall()
    conn.close()
    return {"user": user, "active_codes": [dict(c) for c in codes]}


# ---------------------------------------------------------------------------
# Student Lessons, Code Redemption & Quiz Routes
# ---------------------------------------------------------------------------

@app.get("/api/lessons")
def list_lessons(grade: Optional[str] = None, user: Optional[dict[str, Any]] = Depends(get_current_user)):
    conn = get_db()
    if grade and grade in ("sec3", "sec2_gen", "sec2_bac", "sec1"):
        rows = conn.execute(
            "SELECT * FROM lessons WHERE grade = ? ORDER BY order_index ASC, id DESC",
            (grade,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM lessons ORDER BY grade DESC, order_index ASC, id DESC").fetchall()

    result = []
    for r in rows:
        access = check_lesson_access(conn, user, r)
        quiz_list = json.loads(r["quiz_json"] or "[]")
        item = {
            "id": r["id"],
            "grade": r["grade"],
            "chapter": r["chapter"],
            "title": r["title"],
            "description": r["description"],
            "duration": r["duration"],
            "is_free": bool(r["is_free"]),
            "order_index": r["order_index"],
            "has_pdf": bool(r["pdf_url"]),
            "quiz_count": len(quiz_list),
            "unlocked": access["unlocked"],
            "lock_reason": None if access["unlocked"] else access["reason"],
            "remaining_views": access["remaining_views"],
        }
        # Only reveal youtube_id to Admin inside listing; students fetch via /watch
        if user and user["role"] == "admin":
            item["youtube_id"] = r["youtube_id"]
            item["pdf_url"] = r["pdf_url"]
            item["highlights"] = json.loads(r["highlights_json"] or "[]")
            item["quiz"] = quiz_list
        result.append(item)
    conn.close()
    return {"lessons": result}


@app.get("/api/lessons/{lesson_id}/watch")
def watch_lesson(lesson_id: int, user: Optional[dict[str, Any]] = Depends(get_current_user)):
    conn = get_db()
    lesson = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    if not lesson:
        conn.close()
        raise HTTPException(status_code=404, detail="الحصة غير موجودة")

    access = check_lesson_access(conn, user, lesson)
    if not access["unlocked"]:
        conn.close()
        reason_map = {
            "login_required": "سجّل دخولك الأول عشان تقدر تفتح الحصة",
            "code_required": "الحصة دي مقفولة — فعّل كود التفعيل عشان تتفرج عليها",
            "views_exhausted": "استنفدت عدد المشاهدات المسموح به للكود ده — تواصل مع مستر عبد الرحمن",
        }
        raise HTTPException(status_code=403, detail=reason_map.get(access["reason"], "الحصة مقفولة"))

    # Track view count for code-locked student watches
    remaining = access["remaining_views"]
    if user and user["role"] == "student" and not lesson["is_free"]:
        existing = conn.execute(
            "SELECT id, views_count FROM lesson_views WHERE user_id = ? AND lesson_id = ?",
            (user["id"], lesson_id),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE lesson_views SET views_count = views_count + 1, last_viewed_at = ? WHERE id = ?",
                (utc_now_iso(), existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO lesson_views (user_id, lesson_id, code_id, views_count, last_viewed_at) VALUES (?, ?, ?, 1, ?)",
                (user["id"], lesson_id, access["code_id"], utc_now_iso()),
            )
        conn.commit()
        if remaining is not None:
            remaining = max(0, remaining - 1)

    quiz_raw = json.loads(lesson["quiz_json"] or "[]")
    quiz_public = [{"question": q["question"], "options": q["options"]} for q in quiz_raw]
    conn.close()

    return {
        "lesson": {
            "id": lesson["id"],
            "grade": lesson["grade"],
            "chapter": lesson["chapter"],
            "title": lesson["title"],
            "description": lesson["description"],
            "youtube_id": lesson["youtube_id"],
            "duration": lesson["duration"],
            "pdf_url": lesson["pdf_url"],
            "is_free": bool(lesson["is_free"]),
            "highlights": json.loads(lesson["highlights_json"] or "[]"),
            "quiz": quiz_public,
            "remaining_views": remaining,
        },
        "watermark": f"{user['name']} • {user['phone']}" if user else "SHAMISTRY Academy",
    }


@app.post("/api/codes/redeem")
def redeem_code(req: RedeemReq, user: dict[str, Any] = Depends(require_user)):
    code_clean = re.sub(r"\s+", "", req.code).upper()
    conn = get_db()
    row = conn.execute("SELECT * FROM activation_codes WHERE UPPER(code) = ?", (code_clean,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="الكود ده غير صحيح — تأكد من الحروف والأرقام")
    if row["is_revoked"]:
        conn.close()
        raise HTTPException(status_code=400, detail="الكود ده تم إلغاؤه من الإدارة")
    if row["redeemed_by_user_id"] is not None:
        if row["redeemed_by_user_id"] == user["id"]:
            conn.close()
            raise HTTPException(status_code=400, detail="أنت فعّلت الكود ده على حسابك بالفعل!")
        conn.close()
        raise HTTPException(status_code=400, detail="الكود ده مستخدم بالفعل على حساب طالب تاني")

    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(days=row["validity_days"])).isoformat() if row["validity_days"] > 0 else None
    conn.execute(
        "UPDATE activation_codes SET redeemed_by_user_id = ?, redeemed_at = ?, expires_at = ? WHERE id = ?",
        (user["id"], now.isoformat(), expires_at, row["id"]),
    )
    conn.commit()

    scope_desc = "VIP All-Access"
    if row["scope_type"] == "grade":
        gmap = {
            "sec3": "Sec 3 — General Secondary",
            "sec2_gen": "Sec 2 — General Secondary",
            "sec2_bac": "Sec 2 — Baccalaureate",
            "sec1": "Sec 1 Chemistry",
        }
        scope_desc = gmap.get(row["scope_value"], row["scope_value"])
    elif row["scope_type"] == "chapter":
        scope_desc = row["scope_value"].split(":", 1)[-1]
    elif row["scope_type"] == "lesson":
        lrow = conn.execute("SELECT title FROM lessons WHERE id = ?", (int(row["scope_value"]),)).fetchone()
        scope_desc = lrow["title"] if lrow else f"Lesson #{row['scope_value']}"
    conn.close()

    return {
        "ok": True,
        "message": f"Code activated! Unlocked: {scope_desc}",
        "scope_type": row["scope_type"],
        "scope_value": row["scope_value"],
        "expires_at": expires_at,
    }


@app.post("/api/lessons/{lesson_id}/quiz")
def submit_quiz(lesson_id: int, req: QuizSubmitReq, user: Optional[dict[str, Any]] = Depends(get_current_user)):
    conn = get_db()
    lesson = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    if not lesson:
        conn.close()
        raise HTTPException(status_code=404, detail="الحصة غير موجودة")
    quiz = json.loads(lesson["quiz_json"] or "[]")
    if not quiz:
        conn.close()
        raise HTTPException(status_code=400, detail="لا يوجد كويز لهذه الحصة")

    score = 0
    results = []
    for idx, q in enumerate(quiz):
        chosen = req.answers[idx] if idx < len(req.answers) else -1
        is_right = chosen == q["correct"]
        if is_right:
            score += 1
        results.append({
            "question": q["question"],
            "chosen": chosen,
            "correct": q["correct"],
            "is_correct": is_right,
            "explanation": q.get("explanation", ""),
        })

    if user:
        conn.execute(
            "INSERT INTO quiz_attempts (user_id, lesson_id, score, total, created_at) VALUES (?, ?, ?, ?, ?)",
            (user["id"], lesson_id, score, len(quiz), utc_now_iso()),
        )
        conn.commit()
    conn.close()
    return {"score": score, "total": len(quiz), "results": results}


# ---------------------------------------------------------------------------
# Teacher Admin Routes
# ---------------------------------------------------------------------------

@app.get("/api/admin/stats")
def admin_stats(_: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    students = conn.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'student'").fetchone()["c"]
    lessons = conn.execute("SELECT COUNT(*) AS c FROM lessons").fetchone()["c"]
    codes_total = conn.execute("SELECT COUNT(*) AS c FROM activation_codes").fetchone()["c"]
    codes_used = conn.execute("SELECT COUNT(*) AS c FROM activation_codes WHERE redeemed_by_user_id IS NOT NULL").fetchone()["c"]
    codes_avail = conn.execute("SELECT COUNT(*) AS c FROM activation_codes WHERE redeemed_by_user_id IS NULL AND is_revoked = 0").fetchone()["c"]
    views = conn.execute("SELECT COALESCE(SUM(views_count), 0) AS c FROM lesson_views").fetchone()["c"]
    conn.close()
    return {
        "students": students,
        "lessons": lessons,
        "codes_total": codes_total,
        "codes_used": codes_used,
        "codes_available": codes_avail,
        "total_views": views,
    }


@app.post("/api/admin/lessons")
def admin_create_lesson(req: LessonCreateReq, _: dict[str, Any] = Depends(require_admin)):
    yt_id = extract_youtube_id(req.youtube_url)
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO lessons
        (grade, chapter, title, description, youtube_id, duration, pdf_url, is_free, order_index, highlights_json, quiz_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            req.grade,
            req.chapter.strip(),
            req.title.strip(),
            req.description.strip(),
            yt_id,
            req.duration.strip(),
            req.pdf_url.strip(),
            1 if req.is_free else 0,
            req.order_index,
            json.dumps([h.model_dump() for h in req.highlights], ensure_ascii=False),
            json.dumps([q.model_dump() for q in req.quiz], ensure_ascii=False),
            utc_now_iso(),
        ),
    )
    lid = cur.lastrowid
    conn.commit()
    conn.close()
    return {"ok": True, "id": lid, "youtube_id": yt_id}


@app.put("/api/admin/lessons/{lesson_id}")
def admin_update_lesson(lesson_id: int, req: LessonCreateReq, _: dict[str, Any] = Depends(require_admin)):
    yt_id = extract_youtube_id(req.youtube_url)
    conn = get_db()
    conn.execute(
        """UPDATE lessons SET
        grade=?, chapter=?, title=?, description=?, youtube_id=?, duration=?, pdf_url=?, is_free=?, order_index=?, highlights_json=?, quiz_json=?
        WHERE id=?""",
        (
            req.grade,
            req.chapter.strip(),
            req.title.strip(),
            req.description.strip(),
            yt_id,
            req.duration.strip(),
            req.pdf_url.strip(),
            1 if req.is_free else 0,
            req.order_index,
            json.dumps([h.model_dump() for h in req.highlights], ensure_ascii=False),
            json.dumps([q.model_dump() for q in req.quiz], ensure_ascii=False),
            lesson_id,
        ),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/admin/lessons/{lesson_id}")
def admin_delete_lesson(lesson_id: int, _: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    conn.execute("DELETE FROM lessons WHERE id = ?", (lesson_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/admin/codes/generate")
def admin_generate_codes(req: CodeGenerateReq, _: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    cur = conn.cursor()
    created: list[str] = []
    now = utc_now_iso()
    attempts = 0
    while len(created) < req.count and attempts < req.count * 5:
        attempts += 1
        code = generate_code_string(req.prefix)
        try:
            cur.execute(
                """INSERT INTO activation_codes
                (code, scope_type, scope_value, max_views, validity_days, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (code, req.scope_type, req.scope_value, req.max_views, req.validity_days, req.note.strip(), now),
            )
            created.append(code)
        except sqlite3.IntegrityError:
            continue
    conn.commit()
    conn.close()
    return {"ok": True, "count": len(created), "codes": created}


@app.get("/api/admin/codes")
def admin_list_codes(status: Optional[str] = None, _: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    rows = conn.execute(
        """SELECT c.*, u.name AS student_name, u.phone AS student_phone, l.title AS lesson_title
        FROM activation_codes c
        LEFT JOIN users u ON c.redeemed_by_user_id = u.id
        LEFT JOIN lessons l ON (c.scope_type = 'lesson' AND CAST(c.scope_value AS INTEGER) = l.id)
        ORDER BY c.id DESC
        LIMIT 500"""
    ).fetchall()
    conn.close()
    items = []
    for r in rows:
        d = dict(r)
        if d["is_revoked"]:
            d["status"] = "revoked"
        elif d["redeemed_by_user_id"]:
            d["status"] = "used"
        else:
            d["status"] = "available"
        if status and status != "all" and d["status"] != status:
            continue
        items.append(d)
    return {"codes": items}


@app.post("/api/admin/codes/{code_id}/revoke")
def admin_revoke_code(code_id: int, _: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    conn.execute("UPDATE activation_codes SET is_revoked = 1 WHERE id = ?", (code_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/admin/codes/export.csv")
def admin_export_codes_csv(only_available: bool = True, _: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    q = """SELECT c.code, c.scope_type, c.scope_value, c.max_views, c.validity_days, c.note,
                  u.name AS student_name, u.phone AS student_phone, c.redeemed_at, c.created_at
           FROM activation_codes c
           LEFT JOIN users u ON c.redeemed_by_user_id = u.id """
    if only_available:
        q += "WHERE c.redeemed_by_user_id IS NULL AND c.is_revoked = 0 "
    q += "ORDER BY c.id DESC"
    rows = conn.execute(q).fetchall()
    conn.close()

    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for Excel Arabic support
    writer = csv.writer(buf)
    writer.writerow(["Code", "Scope Type", "Scope Value", "Max Views", "Validity Days", "Note", "Student Name", "Student Phone", "Redeemed At", "Created At"])
    for r in rows:
        writer.writerow([r[k] for k in r.keys()])

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=shamistry_codes.csv"},
    )


@app.get("/api/admin/students")
def admin_list_students(_: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    rows = conn.execute(
        """SELECT u.id, u.name, u.phone, u.grade, u.created_at,
                  (SELECT COUNT(*) FROM activation_codes c WHERE c.redeemed_by_user_id = u.id) AS codes_count,
                  (SELECT COALESCE(SUM(views_count), 0) FROM lesson_views v WHERE v.user_id = u.id) AS total_views
           FROM users u
           WHERE u.role = 'student'
           ORDER BY u.id DESC"""
    ).fetchall()
    conn.close()
    return {"students": [dict(r) for r in rows]}


@app.post("/api/admin/change-password")
def admin_change_password(req: ChangePasswordReq, admin: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (admin["id"],)).fetchone()
    if not verify_password(req.old_password, row["password_hash"]):
        conn.close()
        raise HTTPException(status_code=400, detail="كلمة السر الحالية غير صحيحة")
    conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(req.new_password), admin["id"]))
    conn.commit()
    conn.close()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Static Frontend
# ---------------------------------------------------------------------------

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots_txt():
    return "User-agent: *\nAllow: /\nSitemap: https://shamistry.vercel.app/sitemap.xml\n"


@app.get("/sitemap.xml")
def sitemap_xml():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://shamistry.vercel.app/</loc>
    <lastmod>2026-12-27</lastmod>
    <changefreq>weekly</changefreq>
    <priority>1.0</priority>
  </url>
</urlset>
"""
    return Response(content=xml, media_type="application/xml")


@app.get("/")
def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))
