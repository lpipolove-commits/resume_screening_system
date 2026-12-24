import json
import os
import sqlite3
import uuid

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "candidates.db")
LEGACY_JSON_FILE = os.path.join(BASE_DIR, "candidates.json")


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS candidates (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                contact TEXT NOT NULL,
                target_role TEXT NOT NULL,
                responsibilities TEXT NOT NULL,
                resume_text TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scope TEXT NOT NULL,          -- 'candidate' หรือ 'hr'
                candidate_id TEXT NOT NULL,   -- ผูกกับ id ผู้สมัคร หรือ 'global'
                role TEXT NOT NULL,           -- 'user' หรือ 'assistant'
                content TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        _migrate_legacy_json_if_needed(conn)


def _migrate_legacy_json_if_needed(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0]
    if count > 0 or not os.path.exists(LEGACY_JSON_FILE):
        return
    try:
        with open(LEGACY_JSON_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            return
        for item in data:
            if not isinstance(item, dict):
                continue
            cid = str(item.get("id") or uuid.uuid4())
            conn.execute(
                """
                INSERT OR IGNORE INTO candidates
                (id, name, contact, target_role, responsibilities, resume_text)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    str(item.get("name") or "-"),
                    str(item.get("contact") or "-"),
                    str(item.get("target_role") or "-"),
                    str(item.get("responsibilities") or "-"),
                    str(item.get("resume_text") or ""),
                ),
            )
    except Exception:
        pass


def _normalize_text(text: str) -> str:
    return " ".join((text or "").strip().lower().split())


def load_candidates() -> list[dict]:
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, name, contact, target_role, responsibilities, resume_text
            FROM candidates
            ORDER BY updated_at DESC, rowid DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def save_candidate(
    name: str,
    contact: str,
    target_role: str,
    responsibilities: str,
    resume_text: str,
) -> dict:
    init_db()
    norm_name = _normalize_text(name)
    norm_resume = _normalize_text(resume_text)

    candidates = load_candidates()
    matched_id = None

    if norm_resume:
        for existing in candidates:
            same_name = (not norm_name) or (_normalize_text(existing.get("name", "")) == norm_name)
            same_resume = _normalize_text(existing.get("resume_text", "")) == norm_resume
            if same_name and same_resume:
                matched_id = existing["id"]
                new_contact = contact or existing.get("contact", "-")
                new_role = target_role or existing.get("target_role", "-")
                new_resp = responsibilities or existing.get("responsibilities", "-")
                with _get_conn() as conn:
                    conn.execute(
                        """
                        UPDATE candidates
                        SET contact = ?, target_role = ?, responsibilities = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        (new_contact, new_role, new_resp, matched_id),
                    )
                return {
                    "id": matched_id,
                    "name": existing.get("name", name or "-"),
                    "contact": new_contact,
                    "target_role": new_role,
                    "responsibilities": new_resp,
                    "resume_text": existing.get("resume_text", resume_text),
                }

    new_record = {
        "id": str(uuid.uuid4()),
        "name": name or "-",
        "contact": contact or "-",
        "target_role": target_role or "-",
        "responsibilities": responsibilities or "-",
        "resume_text": resume_text or "",
    }
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO candidates
            (id, name, contact, target_role, responsibilities, resume_text)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                new_record["id"],
                new_record["name"],
                new_record["contact"],
                new_record["target_role"],
                new_record["responsibilities"],
                new_record["resume_text"],
            ),
        )
    return new_record


def delete_candidate(candidate_id: str) -> bool:
    init_db()
    with _get_conn() as conn:
        cur = conn.execute("DELETE FROM candidates WHERE id = ?", (str(candidate_id),))
        conn.execute("DELETE FROM chat_messages WHERE candidate_id = ?", (str(candidate_id),))
    return cur.rowcount > 0


def clear_all_candidates() -> None:
    init_db()
    with _get_conn() as conn:
        conn.execute("DELETE FROM candidates")
        conn.execute("DELETE FROM chat_messages WHERE scope = 'candidate'")


def load_chat_history(scope: str, candidate_id: str = "global") -> list[dict]:
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT role, content
            FROM chat_messages
            WHERE scope = ? AND candidate_id = ?
            ORDER BY id ASC
            """,
            (scope, str(candidate_id or "global")),
        ).fetchall()
    return [dict(r) for r in rows]


def append_chat_message(scope: str, role: str, content: str, candidate_id: str = "global") -> None:
    init_db()
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO chat_messages (scope, candidate_id, role, content)
            VALUES (?, ?, ?, ?)
            """,
            (scope, str(candidate_id or "global"), role, content),
        )


def clear_chat_history(scope: str, candidate_id: str = "global") -> None:
    init_db()
    with _get_conn() as conn:
        conn.execute(
            "DELETE FROM chat_messages WHERE scope = ? AND candidate_id = ?",
            (scope, str(candidate_id or "global")),
        )
