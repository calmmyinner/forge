from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from ..agents.prompts import TEMPLATES
from ..agents.workflow import run_iterate, run_pipeline
from ..config import get_settings
from ..services import projects as project_service

router = APIRouter()
_running_jobs: set[str] = set()


class CreateProjectBody(BaseModel):
    prompt: str = Field(min_length=2, max_length=4000)
    title: str | None = None
    template_id: str | None = None


class IterateBody(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


@router.get("/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    llm_ready = settings.llm_ready
    probe: str | None = None
    if llm_ready:
        try:
            import httpx

            url = settings.openai_base_url.rstrip("/") + "/models"
            headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(url, headers=headers)
            if resp.status_code >= 400:
                llm_ready = False
                probe = f"probe_http_{resp.status_code}"
            else:
                probe = "ok"
        except Exception as exc:  # noqa: BLE001
            llm_ready = False
            probe = f"probe_error:{type(exc).__name__}"
    return {
        "ok": True,
        "llm_ready": llm_ready,
        "model": settings.openai_model if settings.openai_api_key else None,
        "mode": "llm" if llm_ready else "offline",
        "probe": probe,
        "configured": bool(settings.openai_api_key) and not settings.force_offline,
    }


@router.get("/templates")
async def templates() -> list[dict[str, Any]]:
    return TEMPLATES


@router.get("/metrics")
async def metrics() -> dict[str, Any]:
    """平台流水线可观测摘要（对齐 SRE：延迟 / 成功率 / 模式分布）。"""
    return await project_service.platform_metrics()


@router.get("/projects")
async def list_projects() -> list[dict[str, Any]]:
    return await project_service.list_projects()


@router.post("/projects")
async def create_project(body: CreateProjectBody) -> dict[str, Any]:
    prompt = body.prompt.strip()
    template_id = body.template_id
    if template_id:
        matched = next((t for t in TEMPLATES if t["id"] == template_id), None)
        if matched and len(prompt) < 8:
            prompt = matched["prompt"]
    project = await project_service.create_project(prompt, body.title, template_id)
    return project


@router.get("/projects/{project_id}")
async def get_project(project_id: str) -> dict[str, Any]:
    project = await project_service.get_project(project_id)
    if not project:
        raise HTTPException(404, "project not found")
    return project


@router.delete("/projects/{project_id}")
async def delete_project(project_id: str) -> dict[str, bool]:
    ok = await project_service.delete_project(project_id)
    if not ok:
        raise HTTPException(404, "project not found")
    return {"ok": True}


@router.get("/projects/{project_id}/preview", response_class=HTMLResponse)
async def preview(project_id: str) -> HTMLResponse:
    project = await project_service.get_project(project_id)
    if not project:
        raise HTTPException(404, "project not found")
    html = project.get("html_code") or _empty_preview()
    return HTMLResponse(html)


@router.get("/projects/{project_id}/export")
async def export_html(project_id: str) -> Response:
    project = await project_service.get_project(project_id)
    if not project or not project.get("html_code"):
        raise HTTPException(404, "no html to export")
    filename = f"{project['title'] or 'forge-app'}.html".replace("/", "-")
    return Response(
        content=project["html_code"],
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/projects/{project_id}/versions/{version_id}/restore")
async def restore_version(project_id: str, version_id: str) -> dict[str, Any]:
    version = await project_service.get_version(project_id, version_id)
    if not version:
        raise HTTPException(404, "version not found")
    await project_service.update_project(
        project_id,
        html_code=version["html_code"],
        analysis=version.get("analysis"),
        architecture=version.get("architecture"),
        status="ready",
        stage="done",
    )
    await project_service.add_message(
        project_id,
        "system",
        f"已回滚到版本：{version['label']}",
        {"kind": "restore", "version_id": version_id},
    )
    project = await project_service.get_project(project_id)
    return project  # type: ignore[return-value]


def _sse(data: dict[str, Any]) -> dict[str, str]:
    return {"event": data.get("type", "message"), "data": json.dumps(data, ensure_ascii=False)}


@router.get("/projects/{project_id}/generate")
async def generate_stream(project_id: str) -> EventSourceResponse:
    project = await project_service.get_project(project_id)
    if not project:
        raise HTTPException(404, "project not found")

    async def event_gen():
        if project_id in _running_jobs:
            yield _sse({"type": "log", "message": "生成任务已在进行中，请稍候…"})
            return
        if project.get("status") == "ready" and project.get("html_code"):
            yield _sse(
                {
                    "type": "done",
                    "stage": "done",
                    "message": "应用已就绪",
                    "html": project.get("html_code"),
                    "analysis": project.get("analysis"),
                    "architecture": project.get("architecture"),
                }
            )
            return

        _running_jobs.add(project_id)
        await project_service.update_project(project_id, status="generating", stage="analyze", error=None)
        final_html = None
        analysis = None
        architecture = None
        review = None
        readiness = None
        run_metrics = None
        try:
            async for evt in run_pipeline(project["prompt"], existing_html=project.get("html_code")):
                if evt["type"] == "stage":
                    await project_service.update_project(project_id, stage=evt.get("stage", "analyze"))
                if evt["type"] == "analysis":
                    analysis = evt.get("data")
                    if analysis and analysis.get("title"):
                        await project_service.update_project(project_id, title=analysis["title"], analysis=analysis)
                if evt["type"] == "architecture":
                    architecture = evt.get("data")
                    await project_service.update_project(project_id, architecture=architecture)
                if evt["type"] == "code":
                    final_html = evt.get("html")
                    await project_service.update_project(project_id, html_code=final_html)
                if evt["type"] == "review":
                    review = evt.get("data")
                    await project_service.update_project(project_id, review_notes=review)
                if evt["type"] == "ship":
                    readiness = evt.get("data")
                    await project_service.update_project(project_id, readiness=readiness)
                if evt["type"] == "done":
                    final_html = evt.get("html") or final_html
                    analysis = evt.get("analysis") or analysis
                    architecture = evt.get("architecture") or architecture
                    review = evt.get("review") or review
                    readiness = evt.get("readiness") or readiness
                    run_metrics = evt.get("metrics") or run_metrics
                    await project_service.update_project(
                        project_id,
                        status="ready",
                        stage="done",
                        html_code=final_html,
                        analysis=analysis,
                        architecture=architecture,
                        review_notes=review,
                        readiness=readiness,
                        metrics=run_metrics,
                        title=(analysis or {}).get("title") or project["title"],
                    )
                    if final_html:
                        await project_service.save_version(
                            project_id,
                            "初次生成",
                            final_html,
                            analysis,
                            architecture,
                        )
                    ship_score = (readiness or {}).get("score")
                    await project_service.add_message(
                        project_id,
                        "assistant",
                        f"应用已生成（上线就绪分 {ship_score if ship_score is not None else '—'}）。可预览、导出并继续迭代。",
                        {"kind": "generated", "review": review, "readiness": readiness, "metrics": run_metrics},
                    )
                    await project_service.record_run(
                        project_id,
                        kind="generate",
                        status="ok",
                        metrics=run_metrics,
                    )
                yield _sse(evt)
        except Exception as exc:  # noqa: BLE001
            await project_service.update_project(project_id, status="failed", error=str(exc))
            await project_service.record_run(
                project_id,
                kind="generate",
                status="error",
                metrics=run_metrics,
                error=str(exc),
            )
            yield _sse({"type": "error", "message": str(exc)})
        finally:
            _running_jobs.discard(project_id)

    return EventSourceResponse(event_gen())


@router.post("/projects/{project_id}/iterate")
async def iterate_stream(project_id: str, body: IterateBody) -> EventSourceResponse:
    project = await project_service.get_project(project_id)
    if not project:
        raise HTTPException(404, "project not found")
    if not project.get("html_code"):
        raise HTTPException(400, "project has no generated app yet")

    prompt = body.prompt.strip()

    async def event_gen():
        job_key = f"iter:{project_id}"
        if job_key in _running_jobs:
            yield _sse({"type": "error", "message": "已有迭代任务在执行"})
            return
        _running_jobs.add(job_key)
        await project_service.add_message(project_id, "user", prompt, {"kind": "iterate"})
        await project_service.update_project(project_id, status="generating", stage="iterate")
        try:
            async for evt in run_iterate(prompt, project["html_code"]):
                if evt["type"] == "code":
                    await project_service.update_project(project_id, html_code=evt.get("html"))
                if evt["type"] == "ship":
                    await project_service.update_project(project_id, readiness=evt.get("data"))
                if evt["type"] == "done":
                    html = evt.get("html") or project["html_code"]
                    readiness = evt.get("readiness")
                    run_metrics = evt.get("metrics")
                    await project_service.update_project(
                        project_id,
                        status="ready",
                        stage="done",
                        html_code=html,
                        readiness=readiness,
                        metrics=run_metrics,
                    )
                    await project_service.save_version(
                        project_id,
                        f"迭代：{prompt[:18]}",
                        html,
                        project.get("analysis"),
                        project.get("architecture"),
                    )
                    await project_service.add_message(
                        project_id,
                        "assistant",
                        str(evt.get("message") or "已按你的意见更新预览。"),
                        {"kind": "iterated", "readiness": readiness, "metrics": run_metrics},
                    )
                    await project_service.record_run(
                        project_id,
                        kind="iterate",
                        status="ok",
                        metrics=run_metrics,
                    )
                if evt["type"] == "error":
                    await project_service.update_project(project_id, status="failed", error=evt.get("message"))
                    await project_service.record_run(
                        project_id,
                        kind="iterate",
                        status="error",
                        error=str(evt.get("message")),
                    )
                yield _sse(evt)
        except Exception as exc:  # noqa: BLE001
            await project_service.update_project(project_id, status="failed", error=str(exc))
            await project_service.record_run(
                project_id,
                kind="iterate",
                status="error",
                error=str(exc),
            )
            yield _sse({"type": "error", "message": str(exc)})
        finally:
            _running_jobs.discard(job_key)

    return EventSourceResponse(event_gen())


def _empty_preview() -> str:
    return """<!DOCTYPE html><html><body style="font-family:sans-serif;background:#0B0F14;color:#93A0B4;display:grid;place-items:center;height:100vh;margin:0">
    <div>应用尚未生成</div></body></html>"""
