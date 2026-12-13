from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from ..db import get_db, loads_json, row_to_dict


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id() -> str:
    return uuid.uuid4().hex[:12]


async def list_projects() -> list[dict[str, Any]]:
    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT id, title, prompt, status, stage, template_id, created_at, updated_at, "
            "CASE WHEN html_code IS NULL OR html_code='' THEN 0 ELSE 1 END AS has_preview "
            "FROM projects ORDER BY updated_at DESC"
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


async def get_project(project_id: str) -> dict[str, Any] | None:
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM projects WHERE id=?", (project_id,))
        row = row_to_dict(await cur.fetchone())
        if not row:
            return None
        row["analysis"] = loads_json(row.pop("analysis_json"), None)
        row["architecture"] = loads_json(row.pop("architecture_json"), None)
        row["readiness"] = loads_json(row.pop("readiness_json", None), None)
        row["metrics"] = loads_json(row.pop("metrics_json", None), None)
        if "review_notes" in row and isinstance(row["review_notes"], str):
            parsed = loads_json(row["review_notes"], None)
            if parsed is not None:
                row["review_notes"] = parsed
        msgs = await db.execute(
            "SELECT id, role, content, meta_json, created_at FROM messages "
            "WHERE project_id=? ORDER BY created_at ASC",
            (project_id,),
        )
        messages = []
        for m in await msgs.fetchall():
            item = dict(m)
            item["meta"] = loads_json(item.pop("meta_json"), None)
            messages.append(item)
        row["messages"] = messages
        vers = await db.execute(
            "SELECT id, label, created_at FROM versions WHERE project_id=? ORDER BY created_at DESC",
            (project_id,),
        )
        row["versions"] = [dict(v) for v in await vers.fetchall()]
        return row
    finally:
        await db.close()


async def create_project(prompt: str, title: str | None = None, template_id: str | None = None) -> dict[str, Any]:
    project_id = _id()
    now = _now()
    title = title or (prompt.strip()[:24] or "未命名项目")
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO projects(id,title,prompt,status,stage,template_id,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (project_id, title, prompt, "pending", "idle", template_id, now, now),
        )
        await db.execute(
            "INSERT INTO messages(id,project_id,role,content,meta_json,created_at) VALUES(?,?,?,?,?,?)",
            (_id(), project_id, "user", prompt, json.dumps({"kind": "create"}), now),
        )
        await db.commit()
    finally:
        await db.close()
    return await get_project(project_id)  # type: ignore[return-value]


async def add_message(
    project_id: str,
    role: str,
    content: str,
    meta: dict[str, Any] | None = None,
) -> None:
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO messages(id,project_id,role,content,meta_json,created_at) VALUES(?,?,?,?,?,?)",
            (_id(), project_id, role, content, json.dumps(meta) if meta else None, _now()),
        )
        await db.execute(
            "UPDATE projects SET updated_at=? WHERE id=?",
            (_now(), project_id),
        )
        await db.commit()
    finally:
        await db.close()


async def update_project(project_id: str, **fields: Any) -> None:
    mapping = {
        "title": "title",
        "status": "status",
        "stage": "stage",
        "analysis": "analysis_json",
        "architecture": "architecture_json",
        "html_code": "html_code",
        "review_notes": "review_notes",
        "readiness": "readiness_json",
        "metrics": "metrics_json",
        "error": "error",
        "prompt": "prompt",
    }
    sets = []
    values: list[Any] = []
    for key, col in mapping.items():
        if key not in fields:
            continue
        val = fields[key]
        if key in {"analysis", "architecture", "readiness", "metrics"} and val is not None and not isinstance(val, str):
            val = json.dumps(val, ensure_ascii=False)
        if key == "review_notes" and val is not None and not isinstance(val, str):
            val = json.dumps(val, ensure_ascii=False)
        sets.append(f"{col}=?")
        values.append(val)
    if not sets:
        return
    sets.append("updated_at=?")
    values.append(_now())
    values.append(project_id)
    db = await get_db()
    try:
        await db.execute(f"UPDATE projects SET {', '.join(sets)} WHERE id=?", values)
        await db.commit()
    finally:
        await db.close()


async def save_version(project_id: str, label: str, html_code: str, analysis=None, architecture=None) -> dict[str, Any]:
    version_id = _id()
    now = _now()
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO versions(id,project_id,label,html_code,analysis_json,architecture_json,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (
                version_id,
                project_id,
                label,
                html_code,
                json.dumps(analysis, ensure_ascii=False) if analysis else None,
                json.dumps(architecture, ensure_ascii=False) if architecture else None,
                now,
            ),
        )
        await db.commit()
        return {"id": version_id, "label": label, "created_at": now}
    finally:
        await db.close()


async def get_version(project_id: str, version_id: str) -> dict[str, Any] | None:
    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT * FROM versions WHERE id=? AND project_id=?",
            (version_id, project_id),
        )
        row = row_to_dict(await cur.fetchone())
        if not row:
            return None
        row["analysis"] = loads_json(row.pop("analysis_json"), None)
        row["architecture"] = loads_json(row.pop("architecture_json"), None)
        return row
    finally:
        await db.close()


async def delete_project(project_id: str) -> bool:
    db = await get_db()
    try:
        cur = await db.execute("DELETE FROM projects WHERE id=?", (project_id,))
        await db.execute("DELETE FROM messages WHERE project_id=?", (project_id,))
        await db.execute("DELETE FROM versions WHERE project_id=?", (project_id,))
        await db.execute("DELETE FROM pipeline_runs WHERE project_id=?", (project_id,))
        await db.commit()
        return cur.rowcount > 0
    finally:
        await db.close()


async def record_run(
    project_id: str,
    *,
    kind: str,
    status: str,
    metrics: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    metrics = metrics or {}
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO pipeline_runs(id,project_id,kind,status,mode,total_ms,stages_json,ship_score,shippable,error,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                _id(),
                project_id,
                kind,
                status,
                metrics.get("mode"),
                metrics.get("total_ms"),
                json.dumps(metrics.get("stages_ms") or {}, ensure_ascii=False),
                metrics.get("ship_score"),
                1 if metrics.get("shippable") else 0,
                error,
                _now(),
            ),
        )
        await db.commit()
    finally:
        await db.close()


async def platform_metrics() -> dict[str, Any]:
    db = await get_db()
    try:
        cur = await db.execute("SELECT COUNT(*) AS c FROM projects")
        project_count = int((await cur.fetchone())[0])
        cur = await db.execute("SELECT COUNT(*) AS c FROM pipeline_runs")
        run_count = int((await cur.fetchone())[0])
        cur = await db.execute(
            "SELECT COUNT(*) AS c FROM pipeline_runs WHERE status='ok'"
        )
        ok_count = int((await cur.fetchone())[0])
        cur = await db.execute(
            "SELECT AVG(total_ms) AS a, AVG(ship_score) AS s FROM pipeline_runs WHERE status='ok' AND total_ms IS NOT NULL"
        )
        row = await cur.fetchone()
        avg_ms = int(row[0]) if row and row[0] is not None else None
        avg_ship = round(float(row[1]), 1) if row and row[1] is not None else None
        cur = await db.execute(
            "SELECT mode, COUNT(*) AS c FROM pipeline_runs GROUP BY mode"
        )
        modes = {r[0] or "unknown": r[1] for r in await cur.fetchall()}
        cur = await db.execute(
            "SELECT id, project_id, kind, status, mode, total_ms, ship_score, shippable, created_at "
            "FROM pipeline_runs ORDER BY created_at DESC LIMIT 12"
        )
        recent = [dict(r) for r in await cur.fetchall()]
        success_rate = round(100 * ok_count / run_count, 1) if run_count else None
        return {
            "projects": project_count,
            "runs": run_count,
            "success_rate": success_rate,
            "avg_total_ms": avg_ms,
            "avg_ship_score": avg_ship,
            "modes": modes,
            "recent": recent,
        }
    finally:
        await db.close()
