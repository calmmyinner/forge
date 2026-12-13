import json
from typing import Any

import aiosqlite

from .config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  prompt TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft',
  stage TEXT NOT NULL DEFAULT 'idle',
  analysis_json TEXT,
  architecture_json TEXT,
  html_code TEXT,
  review_notes TEXT,
  readiness_json TEXT,
  metrics_json TEXT,
  template_id TEXT,
  error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  meta_json TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS versions (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  label TEXT NOT NULL,
  html_code TEXT NOT NULL,
  analysis_json TEXT,
  architecture_json TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  status TEXT NOT NULL,
  mode TEXT,
  total_ms INTEGER,
  stages_json TEXT,
  ship_score INTEGER,
  shippable INTEGER,
  error TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_project ON messages(project_id, created_at);
CREATE INDEX IF NOT EXISTS idx_versions_project ON versions(project_id, created_at);
CREATE INDEX IF NOT EXISTS idx_runs_created ON pipeline_runs(created_at);
"""


async def get_db() -> aiosqlite.Connection:
    settings = get_settings()
    db = await aiosqlite.connect(settings.db_file)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = ON")
    return db


async def _ensure_columns(db: aiosqlite.Connection) -> None:
    """轻量迁移：老库补 readiness/metrics 列。"""
    cur = await db.execute("PRAGMA table_info(projects)")
    cols = {row[1] for row in await cur.fetchall()}
    if "readiness_json" not in cols:
        await db.execute("ALTER TABLE projects ADD COLUMN readiness_json TEXT")
    if "metrics_json" not in cols:
        await db.execute("ALTER TABLE projects ADD COLUMN metrics_json TEXT")


async def init_db() -> None:
    db = await get_db()
    try:
        await db.executescript(SCHEMA)
        await _ensure_columns(db)
        await db.commit()
    finally:
        await db.close()


def row_to_dict(row: aiosqlite.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)


def loads_json(value: str | None, default: Any = None) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default
