from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from ..config import get_settings
from . import fallback, ship
from .llm import LLMError, chat, extract_html, extract_json, html_is_complete, llm_available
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


def _short_fail(prefix: str, exc: Exception) -> str:
    text = str(exc)
    if any(k in text for k in ("Unterminated", "JSON", "incomplete", "too short")):
        return prefix
    return f"{prefix}（{text[:80]}）"


_COMPACT_RETRY = (
    "上次输出在样式写完前被截断，浏览器里只有一块背景，看不到正文。"
    "请重写一份更短的完整 HTML：CSS 不超过 80 行，正文里要有标题、列表和可点的按钮，"
    "以 </html> 结束。不要解释。"
)


async def _ensure_page(system: str, user_content: str, *, temperature: float, prompt: str, analysis: dict[str, Any]) -> tuple[str, str]:
    """Return a page that actually has a body. Truncated CSS-only output is retried, then replaced."""
    raw = await chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user_content}],
        temperature=temperature,
    )
    html = extract_html(raw)
    note = ""
    if not html_is_complete(html):
        raw = await chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user_content + "\n\n" + _COMPACT_RETRY},
            ],
            temperature=0.2,
        )
        html = extract_html(raw)
        note = "上一版只写出了背景样式，正文被截断。已按更短的结构重写，预览里现在能看到内容。"
    if not html_is_complete(html):
        html = fallback.generate_html(prompt, analysis)
        note = "模型这次仍没写出完整页面，已换成可直接预览的紧凑版本。"
    return html, note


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

    yield _event("stage", stage="analyze", message="我先把你的想法拆成页面、数据和一条能走通的路径。")
    await asyncio.sleep(0.15)
    t0 = time.perf_counter()

    try:
        if offline:
            analysis = fallback.build_analysis(prompt)
            yield _event(
                "log",
                stage="analyze",
                message="模型暂时不可用，我按规则先把页面结构定下来。",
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
        yield _event("stage", stage="analyze", message="需求清楚了。", done=True)
    except Exception as exc:  # noqa: BLE001
        analysis = fallback.build_analysis(prompt)
        yield _event("log", stage="analyze", message=_short_fail("分析没有一次写完，我改用更稳的拆法。", exc))
        yield _event("analysis", stage="analyze", data=analysis)
        yield _event("stage", stage="analyze", message="需求清楚了。", done=True)
    stage_timings["analyze"] = _ms(t0)

    yield _event("stage", stage="architect", message="结构定了：一个文件里分几块视图，数据记在浏览器本地。")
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
        yield _event("stage", stage="architect", message="结构定好了。", done=True)
    except Exception as exc:  # noqa: BLE001
        architecture = fallback.build_architecture(analysis)
        yield _event("log", stage="architect", message=_short_fail("结构方案不完整，我改用默认的单页结构。", exc))
        yield _event("architecture", stage="architect", data=architecture)
        yield _event("stage", stage="architect", message="结构定好了。", done=True)
    stage_timings["architect"] = _ms(t0)

    yield _event("stage", stage="generate", message="开始写页面。打开就要看见标题和能点的内容，不能只剩一块背景。")
    await asyncio.sleep(0.1)
    t0 = time.perf_counter()
    html = ""
    try:
        if offline:
            html = fallback.generate_html(prompt, analysis)
            yield _event("log", stage="generate", message="模型不可用，我先用一套能直接预览的页面。")
        else:
            user_payload = {
                "prompt": prompt,
                "analysis": analysis,
                "architecture": architecture,
            }
            if existing_html:
                user_payload["existing_html"] = existing_html[:120000]
                user_payload["instruction"] = "基于已有代码迭代增强，不要推倒重来"
            html, note = await _ensure_page(
                GENERATE_SYSTEM,
                json.dumps(user_payload, ensure_ascii=False),
                temperature=0.35,
                prompt=prompt,
                analysis=analysis,
            )
            if note:
                yield _event("log", stage="generate", message=note)
        if len(html) < 200 or not html_is_complete(html):
            raise LLMError("Generated HTML incomplete")
        yield _event("code", stage="generate", html=html)
        yield _event("stage", stage="generate", message="页面写好了。", done=True)
    except Exception as exc:  # noqa: BLE001
        html = fallback.generate_html(prompt, analysis)
        yield _event("log", stage="generate", message=_short_fail("这一版没写完整，我换成能直接打开的页面。", exc))
        yield _event("code", stage="generate", html=html)
        yield _event("stage", stage="generate", message="页面写好了。", done=True)
    stage_timings["generate"] = _ms(t0)

    yield _event("stage", stage="review", message="我检查能不能点、刷新之后数据还在不在。")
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
                candidate = extract_html(str(review["html"]))
                if html_is_complete(candidate):
                    html = candidate
                else:
                    yield _event("log", stage="review", message="检查时返回的页面不完整，我留着刚才那一版。")
        yield _event("review", stage="review", data={k: v for k, v in review.items() if k != "html"})
        yield _event("code", stage="review", html=html)
        yield _event("stage", stage="review", message="检查过了。", done=True)
    except Exception as exc:  # noqa: BLE001
        review = fallback.review_offline(html)
        yield _event("log", stage="review", message=_short_fail("检查没有改页面，我沿用刚才那一版。", exc))
        yield _event("review", stage="review", data={k: v for k, v in review.items() if k != "html"})
        yield _event("code", stage="review", html=html)
        yield _event("stage", stage="review", message="检查过了。", done=True)
    stage_timings["review"] = _ms(t0)

    # ---- Ship / 上线就绪 Agent ----
    yield _event("stage", stage="ship", message="我再核对标题、空状态和主要按钮，并打一个就绪分。")
    await asyncio.sleep(0.1)
    t0 = time.perf_counter()
    readiness: dict[str, Any]
    try:
        base = ship.ship_offline(html, analysis)
        if offline:
            readiness = base
            html = base["html"]
            yield _event("log", stage="ship", message="按固定规则补了标题和空状态，并打了分。")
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
                candidate = extract_html(str(readiness["html"]))
                if html_is_complete(candidate):
                    html = candidate
                else:
                    yield _event("log", stage="ship", message="这一步返回的页面不完整，我留着刚才那一版。")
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
            message=f"就绪 {readiness.get('score')} 分。{readiness.get('verdict') or '可以预览了。'}",
            done=True,
        )
    except Exception as exc:  # noqa: BLE001
        readiness = ship.ship_offline(html, analysis)
        html = readiness["html"]
        yield _event("log", stage="ship", message=_short_fail("打分那步的输出不完整，我按规则补完并打了分。", exc))
        yield _event(
            "ship",
            stage="ship",
            data={k: v for k, v in readiness.items() if k != "html"},
        )
        yield _event("code", stage="ship", html=html)
        yield _event("stage", stage="ship", message=f"就绪 {readiness.get('score')} 分。可以预览了。", done=True)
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
        message="可以预览了。先在右侧走一遍主路径，再在下面告诉我要改哪里。",
        analysis=analysis,
        architecture=architecture,
        html=html,
        review={k: v for k, v in review.items() if k != "html"},
        readiness={k: v for k, v in readiness.items() if k != "html"},
        metrics=metrics,
    )


async def run_iterate(prompt: str, html: str) -> AsyncIterator[dict[str, Any]]:
    yield _event("stage", stage="iterate", message="我按你的意见改这一版，改完就刷新预览。")
    await asyncio.sleep(0.1)
    t0 = time.perf_counter()
    mode = "offline" if not llm_available() else "llm"

    try:
        note = ""
        if not llm_available():
            analysis = fallback.build_analysis(prompt)
            new_html = fallback.generate_html(prompt, analysis)
            note = "当前未接通模型，已按你的需求换成可预览的紧凑页面。"
            yield _event("log", stage="iterate", message=note)
        else:
            new_html, note = await _ensure_page(
                ITERATE_SYSTEM,
                json.dumps({"instruction": prompt, "html": html[:80000]}, ensure_ascii=False),
                temperature=0.3,
                prompt=prompt,
                analysis=fallback.build_analysis(prompt),
            )
            if note:
                yield _event("log", stage="iterate", message=note)
        if not html_is_complete(new_html):
            raise LLMError("Iterate HTML incomplete")
        new_html, _ = ship.apply_ship_patches(new_html, {"title": "Forge App", "summary": prompt[:120]})
        readiness = ship.evaluate_readiness(new_html, {"summary": prompt[:120]})
        reply = note if note else "已按你的意见更新预览。"
        yield _event("code", stage="iterate", html=new_html)
        yield _event(
            "ship",
            stage="iterate",
            data=readiness,
        )
        yield _event(
            "done",
            stage="done",
            message=reply,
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
