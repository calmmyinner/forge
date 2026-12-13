"""Ship / 上线就绪 Agent：对齐「可经营」最小切片 + SRE 就绪视角。

不接真实支付/云账号；用可验证的 HTML 信号打分，并自动补齐 SEO/埋点等低成本补丁。
"""

from __future__ import annotations

import html as html_lib
import re
from typing import Any


Check = dict[str, Any]


def _has(html: str, *needles: str) -> bool:
    low = html.lower()
    return all(n.lower() in low for n in needles)


def _any(html: str, *needles: str) -> bool:
    low = html.lower()
    return any(n.lower() in low for n in needles)


def evaluate_readiness(html: str, analysis: dict[str, Any] | None = None) -> dict[str, Any]:
    """确定性就绪评估（LLM 可选增强，离线也可完整运行）。"""
    analysis = analysis or {}
    title = str(analysis.get("title") or "Forge App")
    summary = str(analysis.get("summary") or analysis.get("source_prompt") or title)

    checks: list[Check] = [
        {
            "id": "doctype",
            "label": "完整 HTML 文档",
            "weight": 10,
            "pass": "<!doctype" in html.lower(),
            "fix": "缺少 DOCTYPE，导出后浏览器行为不稳定",
            "category": "runtime",
        },
        {
            "id": "viewport",
            "label": "移动端 viewport",
            "weight": 8,
            "pass": "viewport" in html.lower(),
            "fix": "缺 viewport，移动端预览易错位",
            "category": "seo",
        },
        {
            "id": "title",
            "label": "页面 title",
            "weight": 8,
            "pass": bool(re.search(r"<title>[^<]{2,}</title>", html, re.I)),
            "fix": "缺 title，SEO / 分享卡片弱",
            "category": "seo",
        },
        {
            "id": "meta_desc",
            "label": "meta description",
            "weight": 8,
            "pass": _has(html, 'name="description"') or _has(html, "name='description'"),
            "fix": "补 description，利于索引与分享摘要",
            "category": "seo",
        },
        {
            "id": "lang",
            "label": "html lang",
            "weight": 4,
            "pass": _any(html, 'lang="zh', "lang='zh", 'lang="en', "lang='en"),
            "fix": "缺 lang，可访问性与本地化信号弱",
            "category": "a11y",
        },
        {
            "id": "persistence",
            "label": "本地持久化",
            "weight": 14,
            "pass": "localstorage" in html.lower(),
            "fix": "无持久化：刷新即丢，难称「可用产品」",
            "category": "product",
        },
        {
            "id": "empty_state",
            "label": "空状态引导",
            "weight": 8,
            "pass": _any(html, "empty", "还没有", "暂无", "开始", "placeholder"),
            "fix": "缺空状态，首访体验像半成品",
            "category": "product",
        },
        {
            "id": "responsive",
            "label": "响应式断点",
            "weight": 8,
            "pass": "@media" in html.lower(),
            "fix": "无 @media，宽屏/窄屏观感差",
            "category": "product",
        },
        {
            "id": "monetization",
            "label": "变现/经营钩子",
            "weight": 12,
            "pass": _any(
                html,
                "checkout",
                "pricing",
                "subscribe",
                "waitlist",
                "候补",
                "定价",
                "订阅",
                "购买",
                "下单",
                "payment",
                "收款",
                "计划",
                "plan-",
                "cta",
            ),
            "fix": "无可感知经营闭环（候补/定价/结账示意）",
            "category": "business",
        },
        {
            "id": "observability",
            "label": "客户端事件埋点",
            "weight": 10,
            "pass": _any(html, "forge_events", "dataLayer", "analytics", "track(", "telemetry"),
            "fix": "无事件记录，难做转化/故障归因",
            "category": "ops",
        },
        {
            "id": "error_ux",
            "label": "错误/校验反馈",
            "weight": 5,
            "pass": _any(html, "alert(", "toast", "error", "校验", "请填写", "invalid"),
            "fix": "缺输入校验或错误反馈",
            "category": "product",
        },
        {
            "id": "exportable",
            "label": "无外链构建依赖",
            "weight": 5,
            "pass": not _any(html, "require(", "webpack", "vite", "create-react-app"),
            "fix": "依赖构建链，难以一键导出运行",
            "category": "runtime",
        },
    ]

    earned = sum(c["weight"] for c in checks if c["pass"])
    total = sum(c["weight"] for c in checks) or 1
    score = round(100 * earned / total)

    by_cat: dict[str, dict[str, int]] = {}
    for c in checks:
        cat = c["category"]
        bucket = by_cat.setdefault(cat, {"earned": 0, "total": 0})
        bucket["total"] += c["weight"]
        if c["pass"]:
            bucket["earned"] += c["weight"]

    category_scores = {
        k: round(100 * v["earned"] / v["total"]) if v["total"] else 0 for k, v in by_cat.items()
    }

    gaps = [c for c in checks if not c["pass"]]
    shippable = score >= 72 and all(
        c["pass"] for c in checks if c["id"] in {"doctype", "viewport", "persistence"}
    )

    return {
        "score": score,
        "shippable": shippable,
        "verdict": "可演示上线切片" if shippable else "需补齐关键就绪项",
        "checks": [
            {
                "id": c["id"],
                "label": c["label"],
                "pass": c["pass"],
                "weight": c["weight"],
                "category": c["category"],
                "fix": c.get("fix"),
            }
            for c in checks
        ],
        "gaps": [{"id": g["id"], "label": g["label"], "fix": g.get("fix")} for g in gaps],
        "category_scores": category_scores,
        "product": {"title": title, "summary": summary},
        "recommendations": _recommendations(gaps),
    }


def _recommendations(gaps: list[Check]) -> list[str]:
    order = ["monetization", "meta_desc", "observability", "empty_state", "responsive", "persistence"]
    by_id = {g["id"]: g for g in gaps}
    out: list[str] = []
    for oid in order:
        if oid in by_id:
            out.append(str(by_id[oid].get("fix") or by_id[oid]["label"]))
    for g in gaps:
        tip = str(g.get("fix") or g["label"])
        if tip not in out:
            out.append(tip)
    return out[:6]


def apply_ship_patches(html: str, analysis: dict[str, Any] | None = None) -> tuple[str, list[str]]:
    """低成本确定性补丁：SEO meta、lang、客户端事件缓冲。"""
    analysis = analysis or {}
    title = html_lib.escape(str(analysis.get("title") or "Forge App")[:80])
    summary = html_lib.escape(
        str(analysis.get("summary") or analysis.get("source_prompt") or title)[:160]
    )
    applied: list[str] = []
    out = html

    if not re.search(r"<html[^>]*\slang=", out, re.I):
        out = re.sub(r"<html\b", '<html lang="zh-CN"', out, count=1, flags=re.I)
        applied.append("补齐 html lang=zh-CN")

    if "viewport" not in out.lower():
        out = re.sub(
            r"<head([^>]*)>",
            r'<head\1>\n<meta name="viewport" content="width=device-width, initial-scale=1.0"/>',
            out,
            count=1,
            flags=re.I,
        )
        applied.append("补齐 viewport")

    if not (_has(out, 'name="description"') or _has(out, "name='description'")):
        meta = f'<meta name="description" content="{summary}"/>'
        out = re.sub(r"<head([^>]*)>", rf"<head\1>\n{meta}", out, count=1, flags=re.I)
        applied.append("补齐 meta description")

    if not re.search(r"<title>[^<]{2,}</title>", out, re.I):
        if re.search(r"<title>\s*</title>", out, re.I):
            out = re.sub(r"<title>\s*</title>", f"<title>{title}</title>", out, count=1, flags=re.I)
        else:
            out = re.sub(
                r"<head([^>]*)>",
                rf"<head\1>\n<title>{title}</title>",
                out,
                count=1,
                flags=re.I,
            )
        applied.append("补齐 title")

    if "og:title" not in out.lower():
        og = (
            f'<meta property="og:title" content="{title}"/>\n'
            f'<meta property="og:description" content="{summary}"/>'
        )
        out = re.sub(r"<head([^>]*)>", rf"<head\1>\n{og}", out, count=1, flags=re.I)
        applied.append("补齐 Open Graph 基础字段")

    if "forge_events" not in out.lower():
        snippet = """
<script>
window.forge_events = window.forge_events || [];
window.forgeTrack = function(name, payload){
  try {
    window.forge_events.push({ t: Date.now(), name: name, payload: payload || {} });
    if (window.forge_events.length > 200) window.forge_events.shift();
  } catch (e) {}
};
document.addEventListener('click', function(e){
  var t = e.target && e.target.closest ? e.target.closest('button,a,[data-track]') : null;
  if (!t) return;
  window.forgeTrack('ui_click', { tag: (t.tagName||'').toLowerCase(), text: (t.innerText||'').slice(0,40) });
}, true);
window.forgeTrack('app_boot', { path: location.pathname });
</script>
"""
        if re.search(r"</body>", out, re.I):
            out = re.sub(r"</body>", snippet + "\n</body>", out, count=1, flags=re.I)
        else:
            out += snippet
        applied.append("注入客户端事件缓冲 forge_events / forgeTrack")

    return out, applied


def ship_offline(html: str, analysis: dict[str, Any] | None = None) -> dict[str, Any]:
    patched, fixes = apply_ship_patches(html, analysis)
    report = evaluate_readiness(patched, analysis)
    report["html"] = patched
    report["fixes_applied"] = fixes
    return report
