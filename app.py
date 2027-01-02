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
ACCESS_COOKIE_NAME = "shamistry_access"
SESSION_MAX_AGE = 30 * 86400  # 30 days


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


def _sign_b64_payload(data: dict[str, Any]) -> str:
    raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(SESSION_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_b64_payload(token: str) -> Optional[dict[str, Any]]:
    try:
        b64, sig = token.rsplit(".", 1)
        expected = hmac.new(SESSION_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        padded = b64 + "=" * (-len(b64) % 4)
        return json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        return None


def create_session_token(user: dict[str, Any], days: int = 30) -> str:
    exp = int((datetime.now(timezone.utc) + timedelta(days=days)).timestamp())
    return _sign_b64_payload({
        "uid": int(user["id"]),
        "name": str(user["name"]),
        "phone": str(user["phone"]),
        "grade": str(user.get("grade", "sec3")),
        "role": str(user["role"]),
        "exp": exp,
    })


def verify_session_token(token: str) -> Optional[dict[str, Any]]:
    now_ts = int(datetime.now(timezone.utc).timestamp())
    if "." in token:
        data = _verify_b64_payload(token)
        if not data or int(data.get("exp", 0)) < now_ts:
            return None
        return data
    # Backward compatibility with legacy id:role:exp:sig tokens
    try:
        user_id_s, role, exp_s, sig = token.split(":", 3)
        payload = f"{user_id_s}:{role}:{exp_s}"
        expected = hmac.new(SESSION_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        if int(exp_s) < now_ts:
            return None
        return {"uid": int(user_id_s), "role": role, "legacy": True}
    except Exception:
        return None


def get_signed_access_passes(request: Request, user_phone: Optional[str] = None) -> list[dict[str, Any]]:
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        return []
    data = _verify_b64_payload(token)
    if not data or not isinstance(data.get("passes"), list):
        return []
    if user_phone and data.get("phone") and data["phone"].lower() != user_phone.lower():
        return []
    now_iso = utc_now_iso()
    valid: list[dict[str, Any]] = []
    for p in data["passes"]:
        exp = p.get("expires_at")
        if exp and exp <= now_iso:
            continue
        valid.append(p)
    return valid


def create_access_cookie_value(user_phone: str, passes: list[dict[str, Any]]) -> str:
    return _sign_b64_payload({"phone": user_phone, "passes": passes[-10:]})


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

    CREATE TABLE IF NOT EXISTS student_lesson_unlocks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        lesson_id INTEGER NOT NULL,
        code_id INTEGER,
        unlocked_at TEXT NOT NULL,
        expires_at TEXT,
        max_views INTEGER NOT NULL DEFAULT 0,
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

    CREATE TABLE IF NOT EXISTS platform_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """)

    # Default platform mode: ALL lessons free until teacher switches to Activation Code mode
    cur.execute("INSERT OR IGNORE INTO platform_settings (key, value) VALUES ('all_free', '1')")
    cur.execute("INSERT OR IGNORE INTO platform_settings (key, value) VALUES ('free_until', '')")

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
        highlights_lec1 = [
            {"time": 14,   "label": "00:14 — Organic Foundation: Functional Groups", "type": "TIP"},
            {"time": 1505, "label": "25:05 — Key Difference: Amide vs Amine", "type": "TIP"},
            {"time": 1656, "label": "27:36 — High-Yield Sec 3 Exam Point", "type": "EXAM"},
            {"time": 2432, "label": "40:32 — IUPAC Trap: Correct Numbering Direction", "type": "TRAP"},
            {"time": 2927, "label": "48:47 — Previous Year Exam Question Idea", "type": "EXAM"},
            {"time": 3363, "label": "56:03 — Quick Check: Molecular Formula Trick", "type": "TRAP"},
            {"time": 3944, "label": "01:05:44 — Sec 3 Exam Mindset (46 Questions Strategy)", "type": "EXAM"},
            {"time": 5265, "label": "01:27:45 — Key Ethanol Note", "type": "TIP"},
        ]
        quiz_lec1 = [
            {
                "question": "Which functional group distinguishes an Amide from an Amine?",
                "options": ["Hydroxyl group (-OH)", "Carbonyl bonded to amino group (-CONH2) vs (-NH2)", "Ether linkage (-O-)", "Aldehyde group (-CHO)"],
                "correct": 1,
                "explanation": "Amides contain a carbonyl group directly attached to a nitrogen atom (-CONH2), whereas Amines contain an amino group (-NH2) directly attached to a hydrocarbon carbon."
            },
            {
                "question": "When naming an alcohol by the IUPAC system, numbering of the longest continuous carbon chain must start from the end:",
                "options": ["Nearest to any alkyl branch", "Nearest to the hydroxyl (-OH) functional group", "With the largest number of methyl groups", "From left to right only"],
                "correct": 1,
                "explanation": "In IUPAC nomenclature for alcohols, the hydroxyl (-OH) functional group takes priority over alkyl branches and must receive the lowest possible locant number."
            },
            {
                "question": "Alcohols and Ethers with the same number of carbon atoms share which general molecular formula?",
                "options": ["CnH2nO2", "CnH2nO", "CnH2n+2O", "CnH2n-2O"],
                "correct": 2,
                "explanation": "Monohydric saturated aliphatic alcohols and saturated aliphatic ethers are functional group isomers sharing the general formula CnH2n+2O."
            },
            {
                "question": "How is a secondary (2°) alcohol structurally identified?",
                "options": ["The carbinol carbon is bonded to 2 hydrogen atoms and 1 alkyl group", "The carbinol carbon is bonded to 1 hydrogen atom and 2 alkyl groups", "The carbinol carbon is bonded to 3 alkyl groups and no hydrogen", "The molecule contains two -OH groups"],
                "correct": 1,
                "explanation": "In a secondary (2°) alcohol, the carbinol carbon attached to -OH carries exactly 1 hydrogen atom and 2 carbon (alkyl) groups (R2CH-OH)."
            }
        ]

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
                "Chapter 5 — Hydrocarbon Derivatives",
                "Lecture 1 — Hydrocarbon Derivatives & Alcohols Introduction",
                "Complete foundation of Organic Chemistry Part 2: Functional Groups, Hydrocarbon Derivatives, Alcohols classification, IUPAC nomenclature traps, and high-yield Sec 3 exam insights.",
                "kyIrnbz9GNU",
                "01:49:50",
                "",
                0,
                1,
                json.dumps(highlights_lec1, ensure_ascii=False),
                json.dumps(quiz_lec1, ensure_ascii=False),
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
                "Chapter 5 — Hydrocarbon Derivatives",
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
        lesson2_id = cur.lastrowid

        cur.execute(
            """INSERT INTO lessons
            (grade, chapter, title, description, youtube_id, duration, pdf_url, is_free, order_index, highlights_json, quiz_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "sec3",
                "Chapter 5 — Hydrocarbon Derivatives",
                "Free Preview — Alcohols Highlights & Quick Quiz",
                "Free sample lesson inside Chapter 5 — Hydrocarbon Derivatives so you can experience THE SHAMISTRY video quality, timestamped exam tricks, and auto-graded quizzes.",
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
            ("SHAM-SEC3-0001", "lesson",  str(lesson1_id),  5,  30, "Single Lecture Access — Lecture 1"),
            ("SHAM-SEC3-0002", "lesson",  str(lesson2_id),  5,  30, "Single Lecture Access — Lecture 2"),
            ("SHAM-VIP3-2026", "grade",   "sec3",           0,  30, "Full Sec 3 General Secondary Pack (Unlimited)"),
        ]
        for code, stype, sval, mv, vd, note in seed_codes:
            cur.execute(
                """INSERT OR IGNORE INTO activation_codes
                (code, scope_type, scope_value, max_views, validity_days, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (code, stype, sval, mv, vd, note, utc_now_iso()),
            )

    # Always ensure Lecture 3 — Chemical Properties of Alcohols exists
    lec3_exists = cur.execute("SELECT id FROM lessons WHERE youtube_id = '5Uf-FLTfRsQ'").fetchone()
    if not lec3_exists:
        quiz_chem_alc = [
            {
                "question": "Why does ethanol react with active metals like sodium (Na), but does NOT react with sodium hydroxide (NaOH)?",
                "options": [
                    "Ethanol is a strong mineral acid",
                    "Ethanol has very weak acidic character due to the polar O-H bond, so only active metals replace its H atom",
                    "Ethanol contains a double bond that blocks NaOH",
                    "NaOH reacts only with ethers"
                ],
                "correct": 1,
                "explanation": "Alcohols are neutral to litmus with very weak acidity; active metals (Na/K) can displace the hydroxyl hydrogen forming alkoxides + H2 gas, whereas alkalis like NaOH cannot."
            },
            {
                "question": "What is the role of concentrated H2SO4 in the esterification reaction between ethanol and acetic acid?",
                "options": [
                    "Acts as an oxidizing agent",
                    "Removes produced water to prevent the reversible reaction (shifts equilibrium forward)",
                    "Neutralizes the ester formed",
                    "Reduces acetic acid to ethanol"
                ],
                "correct": 1,
                "explanation": "Concentrated H2SO4 acts as a dehydrating agent, absorbing H2O produced during esterification so the ester does not hydrolyze back into acid and alcohol."
            },
            {
                "question": "Which alcohol does NOT oxidize with acidified KMnO4 or K2Cr2O7 under normal conditions?",
                "options": [
                    "Primary alcohol (e.g. ethanol)",
                    "Secondary alcohol (e.g. 2-propanol)",
                    "Tertiary alcohol (e.g. 2-methyl-2-propanol)",
                    "Methanol"
                ],
                "correct": 2,
                "explanation": "Tertiary alcohols have NO hydrogen atom attached to the carbinol carbon atom, so they resist oxidation under normal conditions."
            },
            {
                "question": "Heating excess ethanol with concentrated H2SO4 at 140°C produces which main organic product?",
                "options": [
                    "Ethene (C2H4)",
                    "Diethyl ether (C2H5-O-C2H5)",
                    "Acetic acid (CH3COOH)",
                    "Ethyl hydrogen sulphate only"
                ],
                "correct": 1,
                "explanation": "Dehydration of 2 molecules of ethanol at 140°C yields diethyl ether + H2O, whereas heating at 180°C yields ethene + H2O."
            }
        ]
        cur.execute(
            """INSERT INTO lessons
            (grade, chapter, title, description, youtube_id, duration, pdf_url, is_free, order_index, highlights_json, quiz_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "sec3",
                "Chapter 5 — Hydrocarbon Derivatives",
                "Lecture 3 — Chemical Properties of Alcohols",
                "Complete explanation of Chemical Properties of Alcohols: reactions of hydroxyl H (acidity & esterification), reactions of -OH group, oxidation of 1°, 2°, and 3° alcohols (KMnO4 / K2Cr2O7), and dehydration with conc. H2SO4 at 140°C & 180°C.",
                "5Uf-FLTfRsQ",
                "02:04:04",
                "",
                0,
                3,
                json.dumps([], ensure_ascii=False),
                json.dumps(quiz_chem_alc, ensure_ascii=False),
                utc_now_iso(),
            ),
        )

    # Always ensure the 20 Monthly Full-Access Codes (30 Days, Unlimited Views, Entire Platform) exist
    monthly_all_access_codes = [
        "SHAM-5PL2-SF9M",
        "SHAM-5WZ4-TYU4",
        "SHAM-8D47-HFZ8",
        "SHAM-9N2T-J4PV",
        "SHAM-9NC4-DVBN",
        "SHAM-AFYW-VSFM",
        "SHAM-ASUL-GK4Z",
        "SHAM-AY4C-7SJY",
        "SHAM-B3VD-GV8Z",
        "SHAM-BXXT-EEYH",
        "SHAM-CQH5-ZT9H",
        "SHAM-CX5N-WB26",
        "SHAM-H3Y5-EWAC",
        "SHAM-KS6B-VLD8",
        "SHAM-Q7WX-CZTF",
        "SHAM-R6Q6-YF3Q",
        "SHAM-RR8T-X9LJ",
        "SHAM-TXQJ-WA8R",
        "SHAM-ZJ46-F8XS",
        "SHAM-ZZ8E-AHVL",
    ]
    for idx, mcode in enumerate(monthly_all_access_codes, 1):
        cur.execute(
            """INSERT OR IGNORE INTO activation_codes
            (code, scope_type, scope_value, max_views, validity_days, note, created_at)
            VALUES (?, 'all', 'all', 0, 30, ?, ?)""",
            (mcode, f"Monthly Full-Access Pass (30 Days — Unlimited Views) #{idx:02d}", utc_now_iso()),
        )

    # Always ensure the 50 Four-Lecture Pack Codes (4 Lectures, 60 Days, Unlimited Replays per unlocked lecture) exist
    four_lecture_codes = [
        "SH4L-23S2-U23Y", "SH4L-2A6R-EEKT", "SH4L-3RKK-T8TY", "SH4L-4A3B-7H4X", "SH4L-6HXJ-JGKA",
        "SH4L-6WQV-MQXZ", "SH4L-7HJU-HW5F", "SH4L-7LZ4-AK2S", "SH4L-87VN-732R", "SH4L-8B8W-MMX5",
        "SH4L-8R22-JJVM", "SH4L-93BP-U9V2", "SH4L-A6TF-5CKA", "SH4L-AV8B-W744", "SH4L-B2MC-R9F3",
        "SH4L-C7L9-VY7N", "SH4L-CFVL-Q2M8", "SH4L-CYNU-N6AE", "SH4L-DHKX-EXTF", "SH4L-E47F-4Z5H",
        "SH4L-E7EW-HCXA", "SH4L-F682-9YQ7", "SH4L-FNE7-FJRB", "SH4L-FYKP-RF3L", "SH4L-J4FY-EZZ3",
        "SH4L-J669-DDSN", "SH4L-JUSV-VKJ8", "SH4L-KTFG-KLJ6", "SH4L-KXRQ-JUG7", "SH4L-L64Y-J37G",
        "SH4L-LZQY-CRXB", "SH4L-MUZL-KDLW", "SH4L-P2JT-FNMY", "SH4L-P3ZT-78UY", "SH4L-P45V-Z56Z",
        "SH4L-PAFZ-3V57", "SH4L-PW8C-7DUA", "SH4L-PZRF-THML", "SH4L-QMEW-PK9N", "SH4L-QTQ8-YTVQ",
        "SH4L-RM7X-MKQX", "SH4L-SNPJ-CEJC", "SH4L-SVDC-V7HL", "SH4L-UV5H-2LG6", "SH4L-W6TG-XACK",
        "SH4L-WMPG-EFHZ", "SH4L-XLHX-FBWF", "SH4L-XVZ3-J7T8", "SH4L-Y9NW-YXBS", "SH4L-YGH4-6RVB",
    ]
    for idx, fcode in enumerate(four_lecture_codes, 1):
        cur.execute(
            """INSERT OR IGNORE INTO activation_codes
            (code, scope_type, scope_value, max_views, validity_days, note, created_at)
            VALUES (?, 'credits', '4', 0, 60, ?, ?)""",
            (fcode, f"باقة 4 حصص — 4-Lecture Pack #{idx:02d}", utc_now_iso()),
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
    conn = get_db()
    row = conn.execute(
        "SELECT id, name, phone, grade, role, created_at FROM users WHERE id = ?",
        (parsed["uid"],),
    ).fetchone()
    if not row and parsed.get("phone"):
        row = conn.execute(
            "SELECT id, name, phone, grade, role, created_at FROM users WHERE LOWER(phone) = LOWER(?)",
            (parsed["phone"],),
        ).fetchone()
    # Auto-restore student row if serverless /tmp cold-started so 30-day sessions never break
    if not row and not parsed.get("legacy") and parsed.get("role") == "student" and parsed.get("phone"):
        cur = conn.cursor()
        cur.execute(
            "INSERT OR IGNORE INTO users (name, phone, grade, role, password_hash, created_at) VALUES (?, ?, ?, 'student', ?, ?)",
            (
                parsed.get("name", "Student"),
                parsed["phone"],
                parsed.get("grade", "sec3"),
                hash_password(secrets.token_hex(16)),
                utc_now_iso(),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, name, phone, grade, role, created_at FROM users WHERE LOWER(phone) = LOWER(?)",
            (parsed["phone"],),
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


def _pass_matches_lesson(scope_type: str, scope_value: str, lesson: sqlite3.Row) -> bool:
    if scope_type == "all":
        return True
    if scope_type == "grade" and scope_value == lesson["grade"]:
        return True
    if scope_type == "chapter":
        chapter_key = f"{lesson['grade']}:{lesson['chapter']}"
        return (
            scope_value == chapter_key
            or scope_value == lesson["chapter"]
            or chapter_key.startswith(scope_value)
            or lesson["chapter"].startswith(scope_value)
        )
    if scope_type == "lesson" and scope_value == str(lesson["id"]):
        return True
    return False


def get_student_credit_summary(
    conn: sqlite3.Connection,
    user: Optional[dict[str, Any]],
    request: Optional[Request] = None,
) -> dict[str, Any]:
    """Compute remaining lecture credits and credit-unlocked lessons across DB + signed cookie."""
    if not user or user["role"] != "student":
        return {"remaining_credits": 0, "unlocked_map": {}}

    now_iso = utc_now_iso()
    unlocked_map: dict[int, dict[str, Any]] = {}
    remaining = 0
    seen_codes: set[str] = set()

    # 1. Check DB credit codes & unlocks
    db_credit_codes = conn.execute(
        """SELECT * FROM activation_codes
        WHERE redeemed_by_user_id = ?
          AND scope_type = 'credits'
          AND is_revoked = 0
          AND (expires_at IS NULL OR expires_at > ?)
        ORDER BY redeemed_at ASC""",
        (user["id"], now_iso),
    ).fetchall()

    db_unlocks = conn.execute(
        """SELECT u.lesson_id, u.code_id, u.expires_at, u.max_views, c.is_revoked
        FROM student_lesson_unlocks u
        LEFT JOIN activation_codes c ON c.id = u.code_id
        WHERE u.user_id = ? AND (u.expires_at IS NULL OR u.expires_at > ?)""",
        (user["id"], now_iso),
    ).fetchall()

    used_per_code_id: dict[int, int] = {}
    for urow in db_unlocks:
        if urow["is_revoked"]:
            continue
        lid = int(urow["lesson_id"])
        unlocked_map[lid] = {
            "code_id": urow["code_id"],
            "max_views": int(urow["max_views"] or 0),
            "expires_at": urow["expires_at"],
        }
        if urow["code_id"] is not None:
            cid = int(urow["code_id"])
            used_per_code_id[cid] = used_per_code_id.get(cid, 0) + 1

    for c in db_credit_codes:
        seen_codes.add(c["code"].upper())
        total = max(0, int(c["scope_value"] or 0))
        used = used_per_code_id.get(int(c["id"]), 0)
        remaining += max(0, total - used)

    # 2. Merge cold-start-resilient signed cookie credit passes
    if request is not None:
        for sp in get_signed_access_passes(request, user["phone"]):
            if sp.get("scope_type") != "credits":
                continue
            code_u = str(sp.get("code", "")).upper()
            db_code = conn.execute("SELECT id, is_revoked FROM activation_codes WHERE UPPER(code) = ?", (code_u,)).fetchone()
            if db_code and db_code["is_revoked"]:
                continue
            cookie_unlocked = [int(x) for x in sp.get("unlocked_lessons", []) if str(x).isdigit()]
            for lid in cookie_unlocked:
                if lid not in unlocked_map:
                    unlocked_map[lid] = {
                        "code_id": db_code["id"] if db_code else None,
                        "max_views": int(sp.get("max_views", 0)),
                        "expires_at": sp.get("expires_at"),
                    }
            if code_u not in seen_codes:
                total = max(0, int(sp.get("scope_value", 0) or 0))
                remaining += max(0, total - len(cookie_unlocked))
                seen_codes.add(code_u)

    return {"remaining_credits": remaining, "unlocked_map": unlocked_map}


def get_platform_access_mode(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = conn.execute("SELECT key, value FROM platform_settings WHERE key IN ('all_free', 'free_until')").fetchall()
    kv = {r["key"]: r["value"] for r in rows}
    all_free = kv.get("all_free", "1") == "1"
    free_until = (kv.get("free_until") or "").strip()
    scheduled_free = False
    if free_until:
        try:
            iso_s = free_until if "T" in free_until else f"{free_until}T23:59:59+00:00"
            dt = datetime.fromisoformat(iso_s.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            scheduled_free = datetime.now(timezone.utc) <= dt
        except Exception:
            scheduled_free = False
    return {
        "all_free": all_free,
        "free_until": free_until,
        "scheduled_free": scheduled_free,
        "effective_all_free": all_free or scheduled_free,
    }


def check_lesson_access(
    conn: sqlite3.Connection,
    user: Optional[dict[str, Any]],
    lesson: sqlite3.Row,
    request: Optional[Request] = None,
) -> dict[str, Any]:
    """Return access status without leaking YouTube ID if locked."""
    if lesson["is_free"] or get_platform_access_mode(conn)["effective_all_free"]:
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

    # Check if this lesson was unlocked via a 1/4/8-lecture credit pack (DB or signed cookie)
    credit_summary = get_student_credit_summary(conn, user, request)
    c_unlock = credit_summary["unlocked_map"].get(int(lesson["id"]))
    if c_unlock:
        mv = int(c_unlock.get("max_views", 0))
        if mv == 0:
            return {"unlocked": True, "reason": "credit_unlock", "remaining_views": None, "code_id": c_unlock.get("code_id"), "expires_at": c_unlock.get("expires_at")}
        if used_views < mv:
            return {"unlocked": True, "reason": "credit_unlock", "remaining_views": mv - used_views, "code_id": c_unlock.get("code_id"), "expires_at": c_unlock.get("expires_at")}

    # Also honor cryptographically signed 30-day pass cookie so serverless cold starts never lock out paid students
    if request is not None:
        signed_passes = get_signed_access_passes(request, user["phone"])
        for sp in signed_passes:
            if not _pass_matches_lesson(sp.get("scope_type", ""), str(sp.get("scope_value", "")), lesson):
                continue
            # Respect revocation if code exists in DB
            db_code = conn.execute("SELECT id, is_revoked FROM activation_codes WHERE UPPER(code) = ?", (str(sp.get("code", "")).upper(),)).fetchone()
            if db_code and db_code["is_revoked"]:
                continue
            mv = int(sp.get("max_views", 0))
            cid = db_code["id"] if db_code else None
            if mv == 0:
                return {"unlocked": True, "reason": "code", "remaining_views": None, "code_id": cid, "expires_at": sp.get("expires_at")}
            if used_views < mv:
                return {"unlocked": True, "reason": "code", "remaining_views": mv - used_views, "code_id": cid, "expires_at": sp.get("expires_at")}

    if codes or c_unlock:
        return {"unlocked": False, "reason": "views_exhausted", "remaining_views": 0, "code_id": None}
    return {"unlocked": False, "reason": "code_required", "remaining_views": None, "code_id": None}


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
    scope_type: str = Field(..., pattern="^(credits|lesson|chapter|grade|all)$")
    scope_value: str
    count: int = Field(10, ge=1, le=200)
    max_views: int = Field(0, ge=0, le=999)
    validity_days: int = Field(60, ge=0, le=365)
    prefix: str = Field("SHAM", min_length=2, max_length=8)
    note: str = ""


class QuizSubmitReq(BaseModel):
    answers: list[int]


class ChangePasswordReq(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=4, max_length=64)


class PlatformSettingsReq(BaseModel):
    all_free: bool
    free_until: str = ""


class BulkFreeReq(BaseModel):
    is_free: bool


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

    token = create_session_token(user, days=30)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=SESSION_MAX_AGE)
    return {"user": user}


@app.post("/api/auth/login")
def login(req: LoginReq, response: Response):
    phone = re.sub(r"\s+", "", req.phone)
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE LOWER(phone) = LOWER(?)", (phone,)).fetchone()
    conn.close()
    if not row or not verify_password(req.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="رقم التليفون أو كلمة السر غير صحيحة")

    user_dict = {
        "id": row["id"],
        "name": row["name"],
        "phone": row["phone"],
        "grade": row["grade"],
        "role": row["role"],
    }
    token = create_session_token(user_dict, days=30)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=SESSION_MAX_AGE)
    return {"user": user_dict}


@app.post("/api/teacher/login")
def teacher_login(req: LoginReq, response: Response):
    username = re.sub(r"\s+", "", req.phone)
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE LOWER(phone) = LOWER(?) AND role = 'admin'", (username,)).fetchone()
    conn.close()
    if not row or not verify_password(req.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="بيانات دخول المدرس غير صحيحة")

    user_dict = {
        "id": row["id"],
        "name": row["name"],
        "phone": row["phone"],
        "grade": row["grade"],
        "role": row["role"],
    }
    token = create_session_token(user_dict, days=30)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=SESSION_MAX_AGE)
    return {"user": user_dict}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    response.delete_cookie(ACCESS_COOKIE_NAME)
    return {"ok": True}


@app.get("/api/auth/me")
def me(request: Request, user: Optional[dict[str, Any]] = Depends(get_current_user)):
    if not user:
        return {"user": None, "active_codes": [], "remaining_credits": 0}
    conn = get_db()
    codes = conn.execute(
        """SELECT code, scope_type, scope_value, max_views, redeemed_at, expires_at, note
        FROM activation_codes
        WHERE redeemed_by_user_id = ? AND is_revoked = 0
        ORDER BY redeemed_at DESC""",
        (user["id"],),
    ).fetchall()
    credit_summary = get_student_credit_summary(conn, user, request)
    conn.close()
    merged = [dict(c) for c in codes]
    seen_codes = {c["code"].upper() for c in merged}
    for sp in get_signed_access_passes(request, user["phone"]):
        if str(sp.get("code", "")).upper() not in seen_codes:
            merged.append(sp)
            seen_codes.add(str(sp.get("code", "")).upper())
    return {
        "user": user,
        "active_codes": merged,
        "remaining_credits": credit_summary["remaining_credits"],
    }


# ---------------------------------------------------------------------------
# Student Lessons, Code Redemption & Quiz Routes
# ---------------------------------------------------------------------------

@app.get("/api/lessons")
def list_lessons(request: Request, grade: Optional[str] = None, user: Optional[dict[str, Any]] = Depends(get_current_user)):
    conn = get_db()
    if grade and grade in ("sec3", "sec2_gen", "sec2_bac", "sec1"):
        rows = conn.execute(
            "SELECT * FROM lessons WHERE grade = ? ORDER BY order_index ASC, id DESC",
            (grade,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM lessons ORDER BY grade DESC, order_index ASC, id DESC").fetchall()

    credit_summary = get_student_credit_summary(conn, user, request)
    access_mode = get_platform_access_mode(conn)
    platform_all_free = access_mode["effective_all_free"]
    result = []
    for r in rows:
        access = check_lesson_access(conn, user, r, request)
        quiz_list = json.loads(r["quiz_json"] or "[]")
        item = {
            "id": r["id"],
            "grade": r["grade"],
            "chapter": r["chapter"],
            "title": r["title"],
            "description": r["description"],
            "duration": r["duration"],
            "is_free": bool(r["is_free"]) or platform_all_free,
            "base_is_free": bool(r["is_free"]),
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
    return {
        "lessons": result,
        "remaining_credits": credit_summary["remaining_credits"],
        "platform_all_free": platform_all_free,
    }


@app.post("/api/lessons/{lesson_id}/unlock")
def unlock_lesson_with_credit(
    lesson_id: int,
    request: Request,
    response: Response,
    user: dict[str, Any] = Depends(require_user),
):
    conn = get_db()
    lesson = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    if not lesson:
        conn.close()
        raise HTTPException(status_code=404, detail="الحصة غير موجودة")

    access = check_lesson_access(conn, user, lesson, request)
    if access["unlocked"]:
        rem = get_student_credit_summary(conn, user, request)["remaining_credits"]
        conn.close()
        return {"ok": True, "already_unlocked": True, "remaining_credits": rem, "message": "الحصة مفتوحة لك بالفعل"}

    now_iso = utc_now_iso()
    # Find an active credit code in DB with available slot
    chosen_code_id: Optional[int] = None
    chosen_code_str: Optional[str] = None
    chosen_exp: Optional[str] = None
    chosen_mv = 0

    db_codes = conn.execute(
        """SELECT * FROM activation_codes
        WHERE redeemed_by_user_id = ? AND scope_type = 'credits' AND is_revoked = 0
          AND (expires_at IS NULL OR expires_at > ?)
        ORDER BY redeemed_at ASC""",
        (user["id"], now_iso),
    ).fetchall()

    for c in db_codes:
        used_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM student_lesson_unlocks WHERE user_id = ? AND code_id = ?",
            (user["id"], c["id"]),
        ).fetchone()["cnt"]
        if used_cnt < int(c["scope_value"] or 0):
            chosen_code_id = int(c["id"])
            chosen_code_str = c["code"]
            chosen_exp = c["expires_at"]
            chosen_mv = int(c["max_views"] or 0)
            break

    # Fallback to signed cookie credit pass (e.g. after Vercel cold start)
    existing_passes = get_signed_access_passes(request, user["phone"])
    cookie_updated = False
    if chosen_code_str is None:
        for sp in existing_passes:
            if sp.get("scope_type") != "credits":
                continue
            code_u = str(sp.get("code", "")).upper()
            db_c = conn.execute("SELECT id, is_revoked FROM activation_codes WHERE UPPER(code) = ?", (code_u,)).fetchone()
            if db_c and db_c["is_revoked"]:
                continue
            used_list = [int(x) for x in sp.get("unlocked_lessons", []) if str(x).isdigit()]
            total = int(sp.get("scope_value", 0) or 0)
            if len(used_list) < total:
                chosen_code_id = db_c["id"] if db_c else None
                chosen_code_str = sp.get("code")
                chosen_exp = sp.get("expires_at")
                chosen_mv = int(sp.get("max_views", 0))
                if lesson_id not in used_list:
                    used_list.append(lesson_id)
                sp["unlocked_lessons"] = used_list
                cookie_updated = True
                break

    if chosen_code_str is None:
        conn.close()
        raise HTTPException(status_code=403, detail="رصيد الحصص خلص — فعّل كود جديد عشان تفتح الحصة")

    # Record unlock in DB
    conn.execute(
        """INSERT OR IGNORE INTO student_lesson_unlocks (user_id, lesson_id, code_id, unlocked_at, expires_at, max_views)
        VALUES (?, ?, ?, ?, ?, ?)""",
        (user["id"], lesson_id, chosen_code_id, now_iso, chosen_exp, chosen_mv),
    )
    conn.commit()

    # Also update matching pass in signed cookie so unlock survives cold starts
    if not cookie_updated:
        for sp in existing_passes:
            if str(sp.get("code", "")).upper() == chosen_code_str.upper():
                used_list = [int(x) for x in sp.get("unlocked_lessons", []) if str(x).isdigit()]
                if lesson_id not in used_list:
                    used_list.append(lesson_id)
                sp["unlocked_lessons"] = used_list
                cookie_updated = True
                break

    if cookie_updated:
        response.set_cookie(
            ACCESS_COOKIE_NAME,
            create_access_cookie_value(user["phone"], existing_passes),
            httponly=True,
            samesite="lax",
            max_age=60 * 86400,
        )

    rem = max(0, get_student_credit_summary(conn, user, request)["remaining_credits"] - (0 if chosen_code_id is not None else 1))
    conn.close()
    return {
        "ok": True,
        "already_unlocked": False,
        "remaining_credits": rem,
        "message": f"تم فتح الحصة من رصيدك بنجاح! متبقي في رصيدك: {rem} {'حصة' if rem == 1 else 'حصص'}",
    }


@app.get("/api/lessons/{lesson_id}/watch")
def watch_lesson(lesson_id: int, request: Request, user: Optional[dict[str, Any]] = Depends(get_current_user)):
    conn = get_db()
    lesson = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    if not lesson:
        conn.close()
        raise HTTPException(status_code=404, detail="الحصة غير موجودة")

    access = check_lesson_access(conn, user, lesson, request)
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
def redeem_code(req: RedeemReq, request: Request, response: Response, user: dict[str, Any] = Depends(require_user)):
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

    # Persist pass inside HMAC-signed HttpOnly cookie so access survives serverless cold starts
    existing_passes = get_signed_access_passes(request, user["phone"])
    new_pass: dict[str, Any] = {
        "code": row["code"],
        "scope_type": row["scope_type"],
        "scope_value": row["scope_value"],
        "max_views": row["max_views"],
        "redeemed_at": now.isoformat(),
        "expires_at": expires_at,
        "note": row["note"],
    }
    if row["scope_type"] == "credits":
        new_pass["unlocked_lessons"] = []
    updated_passes = [p for p in existing_passes if str(p.get("code", "")).upper() != row["code"].upper()] + [new_pass]
    cookie_max_age = max(row["validity_days"], 30) * 86400 if row["validity_days"] > 0 else 365 * 86400
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        create_access_cookie_value(user["phone"], updated_passes),
        httponly=True,
        samesite="lax",
        max_age=cookie_max_age,
    )

    scope_desc = "Full Platform VIP All-Access (30 Days — Unlimited)"
    if row["scope_type"] == "credits":
        n_cred = int(row["scope_value"] or 1)
        if n_cred == 1:
            msg = "تم تفعيل الكود! تم إضافة رصيد حصة واحدة لحسابك — اختار أي حصة وافتحها الآن"
        else:
            msg = f"تم تفعيل الكود! تم إضافة رصيد {n_cred} حصص لحسابك — اختار أي {n_cred} حصص وافتحهم"
        conn.close()
        return {
            "ok": True,
            "message": msg,
            "scope_type": row["scope_type"],
            "scope_value": row["scope_value"],
            "expires_at": expires_at,
        }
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


@app.get("/api/admin/settings")
def admin_get_settings(_: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    mode = get_platform_access_mode(conn)
    conn.close()
    return mode


@app.post("/api/admin/settings")
def admin_update_settings(req: PlatformSettingsReq, _: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO platform_settings (key, value) VALUES ('all_free', ?)",
        ("1" if req.all_free else "0",),
    )
    conn.execute(
        "INSERT OR REPLACE INTO platform_settings (key, value) VALUES ('free_until', ?)",
        (req.free_until.strip(),),
    )
    conn.commit()
    mode = get_platform_access_mode(conn)
    conn.close()
    return {"ok": True, **mode}


@app.post("/api/admin/lessons/{lesson_id}/toggle-free")
def admin_toggle_lesson_free(lesson_id: int, _: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    row = conn.execute("SELECT is_free FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="الحصة غير موجودة")
    new_val = 0 if row["is_free"] else 1
    conn.execute("UPDATE lessons SET is_free = ? WHERE id = ?", (new_val, lesson_id))
    conn.commit()
    conn.close()
    return {"ok": True, "is_free": bool(new_val)}


@app.post("/api/admin/lessons/bulk-free")
def admin_bulk_free(req: BulkFreeReq, _: dict[str, Any] = Depends(require_admin)):
    conn = get_db()
    if req.is_free:
        conn.execute("UPDATE lessons SET is_free = 1")
    else:
        conn.execute("UPDATE lessons SET is_free = CASE WHEN order_index = 0 THEN 1 ELSE 0 END")
    conn.commit()
    conn.close()
    return {"ok": True, "is_free": req.is_free}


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


@app.get("/shamy-portal")
def serve_teacher_portal():
    return FileResponse(
        str(STATIC_DIR / "teacher.html"),
        headers={
            "X-Robots-Tag": "noindex, nofollow",
            "Cache-Control": "no-store",
        },
    )


@app.get("/")
def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))
