import os
import sys
import sqlite3
import json
import uuid
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

def get_data_dir() -> Path:
    """Safely resolve data directory with fallbacks."""
    env_dir = os.environ.get("SORTWISE_DATA_DIR")
    if env_dir:
        try:
            p = Path(env_dir)
            p.mkdir(parents=True, exist_ok=True)
            return p
        except Exception:
            pass

    # In frozen Windows builds, prefer %APPDATA%\SortWise if SORTWISE_DATA_DIR is unset
    if getattr(sys, "frozen", False):
        appdata = os.environ.get("APPDATA")
        if appdata:
            try:
                p = Path(appdata) / "SortWise"
                p.mkdir(parents=True, exist_ok=True)
                test_f = p / ".test_write"
                test_f.touch()
                test_f.unlink()
                return p
            except Exception:
                pass

    try:
        home_dir = Path.home() / ".sortwise"
        home_dir.mkdir(parents=True, exist_ok=True)
        test_f = home_dir / ".test_write"
        test_f.touch()
        test_f.unlink()
        return home_dir
    except Exception:
        pass

    # Safe local fallback inside project folder (development only)
    local_dir = Path(__file__).resolve().parent.parent / "data"
    local_dir.mkdir(parents=True, exist_ok=True)
    return local_dir

DATA_DIR = get_data_dir()
DB_PATH = DATA_DIR / "sortwise.db"

DEFAULT_SUBJECTS = [
    {
        "id": "subj-cs",
        "name": "Computer Science",
        "subcategories": ["Python", "Java", "Web Development", "Data Structures", "Algorithms", "Machine Learning", "Databases"],
        "is_active": 1
    },
    {
        "id": "subj-math",
        "name": "Mathematics",
        "subcategories": ["Calculus", "Linear Algebra", "Statistics", "Discrete Math", "Differential Equations"],
        "is_active": 1
    },
    {
        "id": "subj-electronics",
        "name": "Electronics",
        "subcategories": ["Circuits", "Microcontrollers", "Embedded Systems", "Signal Processing", "Digital Logic"],
        "is_active": 1
    },
    {
        "id": "subj-finance",
        "name": "Finance",
        "subcategories": ["Invoices", "Tax Documents", "Bank Statements", "Budgets", "Receipts", "Reports"],
        "is_active": 1
    },
    {
        "id": "subj-personal",
        "name": "Personal Documents",
        "subcategories": ["Identity & Passports", "Medical Records", "Certificates", "Contracts", "Correspondence"],
        "is_active": 1
    },
    {
        "id": "subj-office",
        "name": "Office & Work",
        "subcategories": ["Meeting Minutes", "Project Proposals", "Client Deliverables", "Presentations", "HR & Employment"],
        "is_active": 1
    }
]

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def run_migrations(conn):
    """Safe, non-destructive schema migrations."""
    cursor = conn.cursor()

    # Migrate history_sessions
    cursor.execute("PRAGMA table_info(history_sessions);")
    sess_cols = {row[1] for row in cursor.fetchall()}
    if "error_detail" not in sess_cols:
        cursor.execute("ALTER TABLE history_sessions ADD COLUMN error_detail TEXT;")
    if "undone_at" not in sess_cols:
        cursor.execute("ALTER TABLE history_sessions ADD COLUMN undone_at TEXT;")

    # Migrate history_moves
    cursor.execute("PRAGMA table_info(history_moves);")
    move_cols = {row[1] for row in cursor.fetchall()}
    if "restored_path" not in move_cols:
        cursor.execute("ALTER TABLE history_moves ADD COLUMN restored_path TEXT;")
    if "restored_at" not in move_cols:
        cursor.execute("ALTER TABLE history_moves ADD COLUMN restored_at TEXT;")
    if "error_detail" not in move_cols:
        cursor.execute("ALTER TABLE history_moves ADD COLUMN error_detail TEXT;")

    # Migrate any obsolete Auto-Discover mode setting to Subject Mode
    cursor.execute("""
        UPDATE settings
        SET value = 'subject'
        WHERE key IN ('mode', 'default_mode', 'organize_mode')
          AND LOWER(value) IN ('autodiscover', 'auto-discover', 'auto_discover');
    """)

    conn.commit()

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    
    # Settings table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """)
    
    # Subjects table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS subjects (
        id TEXT PRIMARY KEY,
        name TEXT UNIQUE NOT NULL,
        subcategories TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    );
    """)
    
    # History sessions table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS history_sessions (
        session_id TEXT PRIMARY KEY,
        source TEXT NOT NULL,
        destination TEXT NOT NULL,
        mode TEXT NOT NULL,
        created_at TEXT NOT NULL,
        moved_count INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL
    );
    """)
    
    # History moves table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS history_moves (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL,
        original_path TEXT NOT NULL,
        new_path TEXT NOT NULL,
        filename TEXT NOT NULL,
        file_type TEXT NOT NULL,
        category TEXT NOT NULL,
        subcategory TEXT NOT NULL,
        status TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        error TEXT,
        FOREIGN KEY (session_id) REFERENCES history_sessions (session_id) ON DELETE CASCADE
    );
    """)

    # Run non-destructive column additions
    run_migrations(conn)
    
    # Seed default subjects if empty
    cursor.execute("SELECT COUNT(*) FROM subjects;")
    if cursor.fetchone()[0] == 0:
        now = datetime.now(timezone.utc).isoformat()
        for subj in DEFAULT_SUBJECTS:
            cursor.execute(
                "INSERT INTO subjects (id, name, subcategories, is_active, created_at) VALUES (?, ?, ?, ?, ?)",
                (subj["id"], subj["name"], json.dumps(subj["subcategories"]), subj["is_active"], now)
            )
            
    # Seed default settings if empty
    default_settings = {
        "ollama_url": "http://127.0.0.1:11434",
        "ollama_model": "llama3.2:3b",
        "default_source": str(Path.home() / "Downloads"),
        "default_destination": str(Path.home() / "Documents" / "Organized Files"),
        "theme": "light",
        "auto_confirm": "false",
        "smart_rename": "false"
    }
    for k, v in default_settings.items():
        cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
        
    conn.commit()
    conn.close()

# Settings helpers
def get_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    conn = get_connection()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default

def get_all_settings() -> Dict[str, str]:
    conn = get_connection()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    conn.close()
    return {row["key"]: row["value"] for row in rows}

def set_setting(key: str, value: str):
    conn = get_connection()
    conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
    conn.commit()
    conn.close()

# Subject helpers
def list_subjects() -> List[Dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute("SELECT id, name, subcategories, is_active, created_at FROM subjects ORDER BY name ASC").fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "subcategories": json.loads(r["subcategories"]),
            "is_active": bool(r["is_active"]),
            "created_at": r["created_at"]
        }
        for r in rows
    ]

def get_active_subjects() -> List[Dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute("SELECT id, name, subcategories FROM subjects WHERE is_active = 1 ORDER BY name ASC").fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "subcategories": json.loads(r["subcategories"])
        }
        for r in rows
    ]

def create_subject(name: str, subcategories: List[str]) -> Dict[str, Any]:
    subj_id = f"subj-{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat()
    clean_name = name.strip()
    clean_subcats = [s.strip() for s in subcategories if s.strip()]
    conn = get_connection()
    conn.execute(
        "INSERT INTO subjects (id, name, subcategories, is_active, created_at) VALUES (?, ?, ?, 1, ?)",
        (subj_id, clean_name, json.dumps(clean_subcats), now)
    )
    conn.commit()
    conn.close()
    return {"id": subj_id, "name": clean_name, "subcategories": clean_subcats, "is_active": True, "created_at": now}

def update_subject(subj_id: str, name: str, subcategories: List[str], is_active: bool) -> bool:
    conn = get_connection()
    clean_name = name.strip()
    clean_subcats = [s.strip() for s in subcategories if s.strip()]
    cursor = conn.execute(
        "UPDATE subjects SET name = ?, subcategories = ?, is_active = ? WHERE id = ?",
        (clean_name, json.dumps(clean_subcats), 1 if is_active else 0, subj_id)
    )
    conn.commit()
    updated = cursor.rowcount > 0
    conn.close()
    return updated

def delete_subject(subj_id: str) -> bool:
    conn = get_connection()
    cursor = conn.execute("DELETE FROM subjects WHERE id = ?", (subj_id,))
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    return deleted

def add_subcategory(subj_id: str, subcategory: str) -> bool:
    conn = get_connection()
    row = conn.execute("SELECT subcategories FROM subjects WHERE id = ?", (subj_id,)).fetchone()
    if not row:
        conn.close()
        return False
    subcats = json.loads(row["subcategories"])
    clean = subcategory.strip()
    if clean and clean not in subcats:
        subcats.append(clean)
        conn.execute("UPDATE subjects SET subcategories = ? WHERE id = ?", (json.dumps(subcats), subj_id))
        conn.commit()
    conn.close()
    return True

def rename_subcategory(subj_id: str, old_subcat: str, new_subcat: str) -> bool:
    conn = get_connection()
    row = conn.execute("SELECT subcategories FROM subjects WHERE id = ?", (subj_id,)).fetchone()
    if not row:
        conn.close()
        return False
    subcats = json.loads(row["subcategories"])
    clean_new = new_subcat.strip()
    if not clean_new:
        conn.close()
        return False
    updated = False
    new_list = []
    for s in subcats:
        if s.lower() == old_subcat.strip().lower():
            new_list.append(clean_new)
            updated = True
        else:
            new_list.append(s)
    if updated:
        conn.execute("UPDATE subjects SET subcategories = ? WHERE id = ?", (json.dumps(new_list), subj_id))
        conn.commit()
    conn.close()
    return updated

def delete_subcategory(subj_id: str, subcategory: str) -> bool:
    conn = get_connection()
    row = conn.execute("SELECT subcategories FROM subjects WHERE id = ?", (subj_id,)).fetchone()
    if not row:
        conn.close()
        return False
    subcats = json.loads(row["subcategories"])
    new_list = [s for s in subcats if s.lower() != subcategory.strip().lower()]
    conn.execute("UPDATE subjects SET subcategories = ? WHERE id = ?", (json.dumps(new_list), subj_id))
    conn.commit()
    conn.close()
    return True

# History helpers
def record_history_session(
    session_id: str,
    source: str,
    destination: str,
    mode: str,
    moves: List[Dict[str, Any]],
    status: str = "completed",
    error_detail: Optional[str] = None
) -> str:
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    conn.execute(
        """INSERT INTO history_sessions 
           (session_id, source, destination, mode, created_at, moved_count, status, error_detail) 
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (session_id, source, destination, mode, now, len(moves), status, error_detail)
    )
    for m in moves:
        conn.execute(
            """INSERT INTO history_moves 
               (session_id, original_path, new_path, filename, file_type, category, subcategory, status, timestamp, error) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                m["from"],
                m["to"],
                m.get("filename", Path(m["from"]).name),
                m.get("file_type", Path(m["from"]).suffix.lower()),
                m.get("category", "General"),
                m.get("subcategory", ""),
                m.get("status", "moved"),
                now,
                m.get("error", None)
            )
        )
    conn.commit()
    conn.close()
    return session_id

def list_history_sessions(limit: int = 100) -> List[Dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute(
        """SELECT session_id, source, destination, mode, created_at, moved_count, status, error_detail, undone_at 
           FROM history_sessions 
           ORDER BY created_at DESC LIMIT ?""",
        (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_session_moves(session_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute(
        """SELECT id, session_id, original_path, new_path, filename, file_type, category, subcategory, 
                  status, timestamp, error, restored_path, restored_at, error_detail 
           FROM history_moves 
           WHERE session_id = ? 
           ORDER BY id ASC""",
        (session_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def update_move_undo_status(
    move_id: int,
    status: str,
    restored_path: Optional[str] = None,
    error: Optional[str] = None
):
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    conn.execute(
        """UPDATE history_moves 
           SET status = ?, restored_path = ?, restored_at = ?, error = ?, error_detail = ? 
           WHERE id = ?""",
        (status, restored_path, now, error, error, move_id)
    )
    conn.commit()
    conn.close()

def mark_session_undone(
    session_id: str,
    restored_count: int,
    failed_count: int,
    error_summary: Optional[str] = None
):
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    if failed_count == 0 and restored_count > 0:
        status = "undone"
    elif restored_count > 0 and failed_count > 0:
        status = "partially_undone"
    else:
        status = "undo_failed"

    conn.execute(
        """UPDATE history_sessions 
           SET status = ?, undone_at = ?, error_detail = ? 
           WHERE session_id = ?""",
        (status, now, error_summary, session_id)
    )
    conn.commit()
    conn.close()

# Initialize DB on module import
init_db()
