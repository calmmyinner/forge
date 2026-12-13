from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from ..config import get_settings
from . import fallback, ship
from .llm import LLMError, chat, extract_html, extract_json, llm_available
from .prompts import (
    ANALYZE_SYSTEM,
    ARCHITECT_SYSTEM,
    GENERATE_SYSTEM,
    ITERATE_SYSTEM,
    REVIEW_SYSTEM,
    SHIP_SYSTEM,
)


def _event(type_: str, **payload: Any) -> dict[str, Any]:
    return {"type": type_, **payload}


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


async def run_pipeline(
    prompt: str,
    *,
    existing_html: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    settings = get_settings()
    offline = not llm_available()
    pipeline_t0 = time.perf_counter()
    stage_timings: dict[str, int] = {}
    mode = "offline" if offline else "llm"

    yield _event("stage", stage="analyze", message="需求分析 Agent 启动…")
    await asyncio.sleep(0.15)
    t0 = time.perf_counter()

    try:
        if offline:
            analysis = fallback.build_analysis(prompt)
            yield _event(
                "log",
                stage="analyze",
                message="离线/回退模式：使用规则化需求分析（LLM 未就绪或熔断中）",
            )
        else:
            raw = await chat(
                [
                    {"role": "system", "content": ANALYZE_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                model=settings.plan_model,
                response_json=True,
            )
            analysis = extract_json(raw)
            analysis.setdefault("kind", fallback.detect_kind(prompt))
        yield _event("analysis", stage="analyze", data=analysis)
        yield _event("stage", stage="analyze", message="需求分析完成", done=True)
    except Exception as exc:  # noqa: BLE001
        analysis = fallback.build_analysis(prompt)
        yield _event("log", stage="analyze", message=f"分析回退：{exc}")
        yield _event("analysis", stage="analyze", data=analysis)
        yield _event("stage", stage="analyze", message="需求分析完成（回退）", done=True)
    stage_timings["analyze"] = _ms(t0)

    yield _event("stage", stage="architect", message="架构设计 Agent 启动…")
    await asyncio.sleep(0.1)
    t0 = time.perf_counter()
    try:
        if offline:
            architecture = fallback.build_architecture(analysis)
        else:
            raw = await chat(
                [
                    {"role": "system", "content": ARCHITECT_SYSTEM},
                    {
                        "role": "user",
                        "content": json.dumps(analysis, ensure_ascii=False),
                    },
                ],
                model=settings.plan_model,
                response_json=True,
            )
            architecture = extract_json(raw)
        yield _event("architecture", stage="architect", data=architecture)
        yield _event("stage", stage="architect", message="架构设计完成", done=True)
    except Exception as exc:  # noqa: BLE001
        architecture = fallback.build_architecture(analysis)
        yield _event("log", stage="architect", message=f"架构回退：{exc}")
        yield _event("architecture", stage="architect", data=architecture)
        yield _event("stage", stage="architect", message="架构设计完成（回退）", done=True)
    stage_timings["architect"] = _ms(t0)

    yield _event("stage", stage="generate", message="代码生成 Agent 正在编写应用…")
    await asyncio.sleep(0.1)
    t0 = time.perf_counter()
    html = ""
    try:
        if offline:
            html = fallback.generate_html(prompt, analysis)
            yield _event("log", stage="generate", message="离线模式：使用精致模板生成器")
        else:
            user_payload = {
                "prompt": prompt,
                "analysis": analysis,
                "architecture": architecture,
            }
            if existing_html:
                user_payload["existing_html"] = existing_html[:120000]
                user_payload["instruction"] = "基于已有代码迭代增强，不要推倒重来"
            raw = await chat(
                [
                    {"role": "system", "content": GENERATE_SYSTEM},
                    {
                        "role": "user",
                        "content": json.dumps(user_payload, ensure_ascii=False),
                    },
                ],
                temperature=0.35,
            )
            html = extract_html(raw)
        if len(html) < 200:
            raise LLMError("Generated HTML too short")
        yield _event("code", stage="generate", html=html)
        yield _event("stage", stage="generate", message="代码生成完成", done=True)
    except Exception as exc:  # noqa: BLE001
        html = fallback.generate_html(prompt, analysis)
        yield _event("log", stage="generate", message=f"生成回退：{exc}")
        yield _event("code", stage="generate", html=html)
        yield _event("stage", stage="generate", message="代码生成完成（回退）", done=True)
    stage_timings["generate"] = _ms(t0)

    yield _event("stage", stage="review", message="审查 Agent 检查可运行性与体验…")
    await asyncio.sleep(0.1)
    t0 = time.perf_counter()
    try:
        if offline:
            review = fallback.review_offline(html)
        else:
            raw = await chat(
                [
                    {"role": "system", "content": REVIEW_SYSTEM},
                    {
                        "role": "user",
                        "content": json.dumps(
                            {"prompt": prompt, "html": html[:100000]},
                            ensure_ascii=False,
                        ),
                    },
                ],
                temperature=0.2,
                response_json=True,
            )
            review = extract_json(raw)
            if review.get("html"):
                review["html"] = extract_html(review["html"])
                html = review["html"]
        yield _event("review", stage="review", data={k: v for k, v in review.items() if k != "html"})
        yield _event("code", stage="review", html=html)
        yield _event("stage", stage="review", message="审查完成", done=True)
    except Exception as exc:  # noqa: BLE001
        review = fallback.review_offline(html)
        yield _event("log", stage="review", message=f"审查回退：{exc}")
        yield _event("review", stage="review", data={k: v for k, v in review.items() if k != "html"})
        yield _event("code", stage="review", html=html)
        yield _event("stage", stage="review", message="审查完成（回退）", done=True)
    stage_timings["review"] = _ms(t0)

    # ---- Ship / 上线就绪 Agent ----
    yield _event("stage", stage="ship", message="上线就绪 Agent：SEO / 经营钩子 / 埋点 / 就绪分…")
    await asyncio.sleep(0.1)
    t0 = time.perf_counter()
    readiness: dict[str, Any]
    try:
        base = ship.ship_offline(html, analysis)
        if offline:
            readiness = base
            html = base["html"]
            yield _event("log", stage="ship", message="离线 Ship：确定性补丁 + 就绪评分")
        else:
            raw = await chat(
                [
                    {"role": "system", "content": SHIP_SYSTEM},
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "prompt": prompt,
                                "analysis": analysis,
                                "baseline": {k: v for k, v in base.items() if k != "html"},
                                "html": html[:90000],
                            },
                            ensure_ascii=False,
                        ),
                    },
                ],
                temperature=0.2,
                response_json=True,
            )
            readiness = extract_json(raw)
            if readiness.get("html"):
                html = extract_html(str(readiness["html"]))
            # 再跑一遍确定性补丁，保证 SEO/埋点底线
            html, extra_fixes = ship.apply_ship_patches(html, analysis)
            merged = ship.evaluate_readiness(html, analysis)
            merged["fixes_applied"] = list(
                dict.fromkeys(
                    list(base.get("fixes_applied") or [])
                    + list(readiness.get("fixes_applied") or [])
                    + extra_fixes
                )
            )
            if readiness.get("recommendations"):
                merged["recommendations"] = readiness["recommendations"]
            if readiness.get("verdict"):
                merged["verdict"] = readiness["verdict"]
            readiness = merged
            readiness["html"] = html
        yield _event(
            "ship",
            stage="ship",
            data={k: v for k, v in readiness.items() if k != "html"},
        )
        yield _event("code", stage="ship", html=html)
        yield _event(
            "stage",
            stage="ship",
            message=f"上线就绪完成 · 评分 {readiness.get('score')} · {readiness.get('verdict')}",
            done=True,
        )
    except Exception as exc:  # noqa: BLE001
        readiness = ship.ship_offline(html, analysis)
        html = readiness["html"]
        yield _event("log", stage="ship", message=f"Ship 回退：{exc}")
        yield _event(
            "ship",
            stage="ship",
            data={k: v for k, v in readiness.items() if k != "html"},
        )
        yield _event("code", stage="ship", html=html)
        yield _event("stage", stage="ship", message="上线就绪完成（回退）", done=True)
    stage_timings["ship"] = _ms(t0)

    metrics = {
        "mode": mode,
        "total_ms": _ms(pipeline_t0),
        "stages_ms": stage_timings,
        "ship_score": readiness.get("score"),
        "shippable": readiness.get("shippable"),
    }
    yield _event(
        "done",
        stage="done",
        message="应用已就绪：可预览、导出，并查看上线就绪分与平台耗时",
        analysis=analysis,
        architecture=architecture,
        html=html,
        review={k: v for k, v in review.items() if k != "html"},
        readiness={k: v for k, v in readiness.items() if k != "html"},
        metrics=metrics,
    )


async def run_iterate(prompt: str, html: str) -> AsyncIterator[dict[str, Any]]:
    yield _event("stage", stage="iterate", message="迭代 Agent 理解修改意图…")
    await asyncio.sleep(0.1)
    t0 = time.perf_counter()
    mode = "offline" if not llm_available() else "llm"

    try:
        if not llm_available():
            analysis = fallback.build_analysis(prompt)
            new_html = fallback.generate_html(prompt, analysis)
            yield _event("log", stage="iterate", message="离线模式：按新需求重生模板（建议配置 LLM 做真迭代）")
        else:
            raw = await chat(
                [
                    {"role": "system", "content": ITERATE_SYSTEM},
                    {
                        "role": "user",
                        "content": json.dumps(
                            {"instruction": prompt, "html": html[:120000]},
                            ensure_ascii=False,
                        ),
                    },
                ],
                temperature=0.3,
            )
            new_html = extract_html(raw)
            if len(new_html) < 200:
                raise LLMError("Iterate HTML too short")
        new_html, _ = ship.apply_ship_patches(new_html, {"title": "Forge App", "summary": prompt[:120]})
        readiness = ship.evaluate_readiness(new_html, {"summary": prompt[:120]})
        yield _event("code", stage="iterate", html=new_html)
        yield _event(
            "ship",
            stage="iterate",
            data=readiness,
        )
        yield _event(
            "done",
            stage="done",
            message="迭代完成",
            html=new_html,
            readiness=readiness,
            metrics={
                "mode": mode,
                "total_ms": _ms(t0),
                "stages_ms": {"iterate": _ms(t0)},
                "ship_score": readiness.get("score"),
                "shippable": readiness.get("shippable"),
            },
        )
    except Exception as exc:  # noqa: BLE001
        yield _event("error", message=str(exc))
