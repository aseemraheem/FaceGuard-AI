"""SQLite database layer. No GUI or recognition code lives here."""
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import config
from security import BiometricVault, VaultError

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS admins (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL,
    salt          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id  TEXT UNIQUE NOT NULL,
    full_name  TEXT NOT NULL,
    embeddings BLOB NOT NULL,             -- encrypted, see security.py
    is_active  INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS access_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    person_id  TEXT,
    full_name  TEXT,
    timestamp  TEXT NOT NULL,
    result     TEXT NOT NULL CHECK (result IN ('GRANTED','DENIED')),
    method     TEXT NOT NULL DEFAULT 'FACE',
    reason     TEXT,
    distance   REAL
);
CREATE INDEX IF NOT EXISTS idx_logs_time ON access_logs(timestamp);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class DatabaseError(Exception):
    """Any database problem, with a message that is safe to show to the user."""


class DuplicateError(DatabaseError):
    """A UNIQUE constraint was violated (e.g. person ID already exists)."""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    def __init__(self, db_path: Path, vault: BiometricVault, backup_dir: Path):
        self.db_path = Path(db_path)
        self.vault = vault
        self.backup_dir = Path(backup_dir)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    # ---------- infrastructure ----------
    @contextmanager
    def _conn(self):
        try:
            conn = sqlite3.connect(self.db_path, timeout=10)
        except sqlite3.Error as exc:
            raise DatabaseError(f"Cannot open the database: {exc}") from exc
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise DuplicateError("That record already exists.") from exc
        except sqlite3.Error as exc:
            conn.rollback()
            logger.exception("Database error")
            raise DatabaseError(f"Database error: {exc}") from exc
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(SCHEMA)
            for key, value in config.DEFAULT_SETTINGS.items():
                conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (key, value))

    # ---------- settings ----------
    def get_setting(self, key: str) -> str:
        with self._conn() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else config.DEFAULT_SETTINGS[key]

    def set_setting(self, key: str, value) -> None:
        with self._conn() as conn:
            conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)", (key, str(value)))

    # ---------- admins ----------
    def admin_count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0]

    def create_admin(self, username: str, salt: str, password_hash: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO admins(username, salt, password_hash, created_at) VALUES (?,?,?,?)",
                (username, salt, password_hash, _now()),
            )

    def get_admin(self, username: str):
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM admins WHERE username = ?", (username,)).fetchone()
        return dict(row) if row else None

    # ---------- users ----------
    def add_user(self, person_id: str, full_name: str, embeddings: list[list[float]]) -> int:
        blob = self.vault.encrypt_embeddings(embeddings)
        try:
            with self._conn() as conn:
                cur = conn.execute(
                    "INSERT INTO users(person_id, full_name, embeddings, is_active, created_at) "
                    "VALUES (?,?,?,1,?)",
                    (person_id, full_name, blob, _now()),
                )
                return cur.lastrowid
        except DuplicateError as exc:
            raise DuplicateError(f"A user with ID '{person_id}' already exists.") from exc

    def person_id_exists(self, person_id: str) -> bool:
        with self._conn() as conn:
            return conn.execute("SELECT 1 FROM users WHERE person_id = ?", (person_id,)).fetchone() is not None

    def list_users(self, search: str = "") -> list[dict]:
        like = f"%{search.strip()}%"
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, person_id, full_name, is_active, created_at FROM users "
                "WHERE full_name LIKE ? OR person_id LIKE ? ORDER BY full_name COLLATE NOCASE",
                (like, like),
            ).fetchall()
        return [dict(r) for r in rows]

    def set_user_active(self, user_id: int, active: bool) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if active else 0, user_id))

    def delete_user(self, user_id: int) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))

    def get_active_embeddings(self) -> list[dict]:
        """Decrypted embeddings of ACTIVE users. Users whose data cannot be
        decrypted are skipped (fail closed) and reported in the log."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, person_id, full_name, embeddings FROM users WHERE is_active = 1"
            ).fetchall()
        result = []
        for row in rows:
            try:
                embeddings = self.vault.decrypt_embeddings(row["embeddings"])
            except VaultError:
                logger.error("Skipping user %s: face data cannot be decrypted.", row["person_id"])
                continue
            result.append({"user_id": row["id"], "person_id": row["person_id"],
                           "full_name": row["full_name"], "embeddings": embeddings})
        return result

    # ---------- access logs ----------
    def add_log(self, result: str, method: str = "FACE", reason: str = "", user_id=None,
                person_id=None, full_name=None, distance=None) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO access_logs(user_id, person_id, full_name, timestamp, result, method, reason, distance) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (user_id, person_id, full_name, _now(), result, method, reason, distance),
            )

    def query_logs(self, search: str = "", result: str = "ALL", date_from: str = "",
                   date_to: str = "", limit: int = 1000) -> list[dict]:
        sql = "SELECT * FROM access_logs WHERE 1=1"
        params: list = []
        if search.strip():
            sql += " AND (full_name LIKE ? OR person_id LIKE ? OR reason LIKE ?)"
            params += [f"%{search.strip()}%"] * 3
        if result in ("GRANTED", "DENIED"):
            sql += " AND result = ?"
            params.append(result)
        if date_from:
            sql += " AND date(timestamp) >= date(?)"
            params.append(date_from)
        if date_to:
            sql += " AND date(timestamp) <= date(?)"
            params.append(date_to)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def get_stats(self) -> dict:
        with self._conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            active = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0]
            counts = dict(conn.execute("SELECT result, COUNT(*) FROM access_logs GROUP BY result").fetchall())
        return {"total_users": total, "active_users": active,
                "granted": counts.get("GRANTED", 0), "denied": counts.get("DENIED", 0)}

    # ---------- backup ----------
    def backup(self) -> Path:
        """Copy the database using SQLite's online backup API."""
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        dest = self.backup_dir / f"faceguard_{datetime.now():%Y%m%d_%H%M%S}.db"
        src = dst = None
        try:
            src = sqlite3.connect(self.db_path)
            dst = sqlite3.connect(dest)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            raise DatabaseError(f"Backup failed: {exc}") from exc
        finally:
            for c in (src, dst):
                if c:
                    c.close()
        return dest
