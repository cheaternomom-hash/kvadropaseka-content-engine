"""SQLite schema and small persistence helpers for content drafts."""
from pathlib import Path
import sqlite3
from typing import Any

from app.statuses import DraftStatus, transition_status


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS content_packages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'telegram',
    campaign TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    package_id INTEGER NOT NULL REFERENCES content_packages(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','in_review','changes_requested','approved','rejected','published')),
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS text_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_by TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(draft_id, version_number)
);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    from_status TEXT,
    to_status TEXT NOT NULL,
    actor TEXT,
    comment TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_drafts_package_id ON drafts(package_id);
CREATE INDEX IF NOT EXISTS idx_drafts_status ON drafts(status);
CREATE INDEX IF NOT EXISTS idx_versions_draft_id ON text_versions(draft_id);
CREATE INDEX IF NOT EXISTS idx_approvals_draft_id ON approvals(draft_id);
"""


class Database:
    """Thin SQLite wrapper. It never publishes content to external services."""

    def __init__(self, path: str | Path = "data/content_engine.sqlite3") -> None:
        self.path = Path(path)

    def connect(self) -> sqlite3.Connection:
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(self.path))
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)

    def create_package(self, title: str, channel: str = "telegram", campaign: str | None = None) -> int:
        with self.connect() as connection:
            cursor = connection.execute(
                "INSERT INTO content_packages (title, channel, campaign) VALUES (?, ?, ?)",
                (title, channel, campaign),
            )
            return int(cursor.lastrowid)

    def create_draft(self, package_id: int, title: str, body: str, created_by: str | None = None) -> int:
        with self.connect() as connection:
            cursor = connection.execute(
                "INSERT INTO drafts (package_id, title, status) VALUES (?, ?, 'draft')", (package_id, title)
            )
            draft_id = int(cursor.lastrowid)
            connection.execute(
                "INSERT INTO text_versions (draft_id, version_number, body, created_by) VALUES (?, 1, ?, ?)",
                (draft_id, body, created_by),
            )
            return draft_id

    def add_text_version(self, draft_id: int, body: str, created_by: str | None = None) -> int:
        with self.connect() as connection:
            row = connection.execute("SELECT MAX(version_number) FROM text_versions WHERE draft_id = ?", (draft_id,)).fetchone()
            version = int(row[0] or 0) + 1
            connection.execute(
                "INSERT INTO text_versions (draft_id, version_number, body, created_by) VALUES (?, ?, ?, ?)",
                (draft_id, version, body, created_by),
            )
            connection.execute(
                "UPDATE drafts SET current_version = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (version, draft_id),
            )
            return version

    def get_draft(self, draft_id: int) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
            return dict(row) if row else None

    def get_versions(self, draft_id: int) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM text_versions WHERE draft_id = ? ORDER BY version_number", (draft_id,)
            ).fetchall()
            return [dict(row) for row in rows]

    def record_transition(self, draft_id: int, from_status: str | None, to_status: str, actor: str | None = None, comment: str | None = None) -> int:
        """Validate and persist a status change plus its audit record."""
        with self.connect() as connection:
            row = connection.execute("SELECT status FROM drafts WHERE id = ?", (draft_id,)).fetchone()
            if row is None:
                raise ValueError(f"Draft not found: {draft_id}")

            current = DraftStatus(row["status"])
            if from_status is not None and DraftStatus(from_status) != current:
                raise ValueError(
                    f"Draft {draft_id} has status {current.value}, not {from_status}"
                )
            target = transition_status(current, to_status)
            cursor = connection.execute(
                "INSERT INTO approvals (draft_id, from_status, to_status, actor, comment) VALUES (?, ?, ?, ?, ?)",
                (draft_id, current.value, target.value, actor, comment),
            )
            connection.execute(
                "UPDATE drafts SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (target.value, draft_id),
            )
            return int(cursor.lastrowid)
