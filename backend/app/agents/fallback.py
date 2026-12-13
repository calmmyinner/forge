from __future__ import annotations

import json
import re
from typing import Any


def _title_from_prompt(prompt: str) -> str:
    cleaned = re.sub(r"\s+", " ", prompt.strip())
    return (cleaned[:16] + "…") if len(cleaned) > 16 else cleaned or "未命名应用"


def detect_kind(prompt: str) -> str:
    p = prompt.lower()
    rules = [
        ("waitlist", ["候补", "waitlist", "waiting list", "内测报名", "邮件名单"]),
        ("pricing", ["定价", "订阅", "pricing", "checkout", "套餐", "结账"]),
        ("store", ["商店", "小店", "小铺", "购物车", "商品", "store", "cart", "咖啡", "点单", "菜单", "店铺", "奶茶"]),
        ("kanban", ["看板", "kanban", "卡片列"]),
        ("habit", ["习惯", "打卡", "habit"]),
        ("notes", ["笔记", "闪念", "note"]),
        ("budget", ["记账", "预算", "收支", "budget"]),
        ("landing", ["落地页", "landing", "营销页", "官网"]),
        ("todo", ["待办", "todo", "任务", "清单"]),
    ]
    for kind, keys in rules:
        if any(k in p for k in keys):
            return kind
    return "todo"


def build_analysis(prompt: str, kind: str | None = None) -> dict[str, Any]:
    kind = kind or detect_kind(prompt)
    catalogs = {
        "todo": {
            "title": "Focus List",
            "summary": "精致待办清单，支持筛选与本地持久化",
            "features": ["新增任务", "完成/删除", "状态筛选", "本地保存"],
            "data_model": ["tasks"],
            "ui_style": "深色墨黑 + 琥珀强调，卡片式列表",
        },
        "kanban": {
            "title": "Idea Board",
            "summary": "三列灵感看板，状态流转清晰",
            "features": ["三列看板", "卡片增删改", "状态切换", "本地保存"],
            "data_model": ["cards"],
            "ui_style": "深色工作台，列卡片布局",
        },
        "habit": {
            "title": "Streak Lab",
            "summary": "习惯打卡与连续天数追踪",
            "features": ["创建习惯", "每日打卡", "连续天数", "周热力"],
            "data_model": ["habits", "checks"],
            "ui_style": "柔和对比 + 进度条",
        },
        "notes": {
            "title": "Spark Notes",
            "summary": "闪念笔记与标签搜索",
            "features": ["新建笔记", "标签", "搜索", "置顶"],
            "data_model": ["notes"],
            "ui_style": "写作工具气质，左右分栏",
        },
        "budget": {
            "title": "Pocket Ledger",
            "summary": "轻量收支记账与分类占比",
            "features": ["记一笔", "分类", "月汇总", "占比条"],
            "data_model": ["entries"],
            "ui_style": "清爽财务面板",
        },
        "landing": {
            "title": "Launch Pad",
            "summary": "可编辑营销落地页",
            "features": ["英雄区", "特性区", "价格区", "页内编辑保存"],
            "data_model": ["pageCopy"],
            "ui_style": "高对比营销页",
        },
        "waitlist": {
            "title": "Early Access",
            "summary": "产品候补增长页，本地转化漏斗",
            "features": ["英雄文案", "卖点", "候补表单", "报名计数", "漏斗"],
            "data_model": ["waitlist"],
            "ui_style": "冷色增长落地页",
            "business_loop": "邮件候补 → 本地名单与漏斗计数",
        },
        "pricing": {
            "title": "Plan Desk",
            "summary": "三档订阅定价与结账示意",
            "features": ["月/年切换", "三档套餐", "Checkout 抽屉", "本地订单"],
            "data_model": ["orders", "billingCycle"],
            "ui_style": "紫色 SaaS 定价页",
            "business_loop": "选套餐 → Checkout 示意 → 本地订单",
        },
        "store": {
            "title": "Signal Shop",
            "summary": "轻量数字商品店与购物车",
            "features": ["商品卡", "购物车", "下单示意", "订单号"],
            "data_model": ["cart", "orders"],
            "ui_style": "墨绿商店陈列",
            "business_loop": "加购 → 结算示意 → 本地订单",
        },
    }
    base = catalogs[kind]
    return {
        **base,
        # Prefer curated product name; keep prompt in summary/source
        "title": base["title"],
        "summary": base["summary"] if len(prompt) < 40 else f"{base['summary']}（来自需求：{prompt[:36]}…）",
        "users": ["个人用户", "演示评审"],
        "success_criteria": ["可添加数据", "刷新后仍在", "空状态友好", "主 CTA 可点通"],
        "business_loop": base.get("business_loop", "工具自用无变现"),
        "kind": kind,
        "source_prompt": prompt,
    }


def build_architecture(analysis: dict[str, Any]) -> dict[str, Any]:
    kind = analysis.get("kind", "app")
    return {
        "stack": "纯 HTML/CSS/JS 单文件应用",
        "layout": "顶栏 + 主操作区 + 列表/看板/经营模块",
        "components": ["Header", "Composer", "List/Board", "EmptyState", "Toast", "CTA"],
        "interactions": analysis.get("features", []),
        "persistence": "localStorage key = forge_" + str(kind),
        "seo": ["title", "meta description", "og:title/description", "viewport"],
        "ops_hooks": ["forgeTrack(app_boot)", "forgeTrack(ui_click)", "转化事件"],
        "color_system": {
            "bg": "#0B0F14",
            "surface": "#151B24",
            "accent": "#E8A838",
            "text": "#E8EEF7",
        },
        "risks": ["iframe 沙箱限制第三方 cookie（本应用不需要）", "结账仅为示意、无真实收款"],
    }


def generate_html(prompt: str, analysis: dict[str, Any] | None = None) -> str:
    analysis = analysis or build_analysis(prompt)
    kind = analysis.get("kind") or detect_kind(prompt)
    title = analysis.get("title") or _title_from_prompt(prompt)
    generators = {
        "todo": _todo_html,
        "kanban": _kanban_html,
        "habit": _habit_html,
        "notes": _notes_html,
        "budget": _budget_html,
        "landing": _landing_html,
        "waitlist": _waitlist_html,
        "pricing": _pricing_html,
        "store": _store_html,
    }
    return generators.get(kind, _todo_html)(title, prompt)


def _todo_html(title: str, prompt: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{title}</title>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#0B0F14;--surface:#151B24;--line:#2A3444;--text:#E8EEF7;--muted:#93A0B4;--accent:#E8A838;--ok:#34D399}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"IBM Plex Sans",system-ui,sans-serif;color:var(--text);background:radial-gradient(1000px 500px at 0% 0%,rgba(232,168,56,.15),transparent),var(--bg)}}
.app{{max-width:820px;margin:0 auto;padding:28px 18px 60px}}.brand{{font-family:Sora,sans-serif;font-size:30px;margin:0}}
.sub{{color:var(--muted);margin:8px 0 20px}}.card{{background:var(--surface);border:1px solid var(--line);border-radius:16px}}
.composer{{display:flex;gap:10px;padding:14px;margin-bottom:14px}}input{{flex:1;border-radius:12px;border:1px solid var(--line);background:#1C2430;color:var(--text);padding:12px}}
.btn{{border:0;border-radius:12px;padding:12px 16px;background:var(--accent);color:#1A1205;font-weight:700;cursor:pointer}}
.toolbar{{display:flex;gap:8px;margin-bottom:12px}}.chip{{border:1px solid var(--line);background:#1C2430;color:var(--muted);border-radius:999px;padding:8px 12px;cursor:pointer}}
.chip.on{{background:var(--accent);color:#1A1205;border-color:transparent}}
li{{list-style:none;display:flex;gap:12px;align-items:center;padding:14px 16px;border-top:1px solid var(--line)}}
li.done .txt{{text-decoration:line-through;color:var(--muted)}}li button{{margin-left:auto;border:0;background:transparent;color:#FB7185;cursor:pointer}}
.empty{{padding:42px;text-align:center;color:var(--muted)}}.box{{width:18px;height:18px;border-radius:6px;border:1px solid var(--line);display:inline-block;cursor:pointer;flex:0 0 auto}}
li.done .box{{background:var(--ok);border-color:var(--ok)}}
</style></head><body>
<div class="app">
  <h1 class="brand">{title}</h1>
  <p class="sub">需求：{prompt[:80]} · 数据保存在本地</p>
  <div class="card composer"><input id="input" placeholder="添加一件事…"/><button class="btn" id="add">添加</button></div>
  <div class="toolbar">
    <button class="chip on" data-f="all">全部</button>
    <button class="chip" data-f="active">未完成</button>
    <button class="chip" data-f="done">已完成</button>
  </div>
  <ul class="card" id="list"></ul>
</div>
<script>
const KEY='forge_todo_v1';
let filter='all';
let tasks=JSON.parse(localStorage.getItem(KEY)||'[]');
const save=()=>localStorage.setItem(KEY,JSON.stringify(tasks));
const uid=()=>Math.random().toString(36).slice(2,9);
function render(){{
  const list=document.getElementById('list');
  const view=tasks.filter(t=>filter==='all'||(filter==='done'?t.done:!t.done));
  if(!view.length){{list.innerHTML='<div class="empty">还没有任务，先添加一条吧</div>';return;}}
  list.innerHTML=view.map(t=>`<li class="${{t.done?'done':''}}" data-id="${{t.id}}"><span class="box"></span><span class="txt">${{t.text}}</span><button>删除</button></li>`).join('');
}}
document.getElementById('add').onclick=()=>{{
  const input=document.getElementById('input'); const text=input.value.trim(); if(!text) return;
  tasks.unshift({{id:uid(),text,done:false}}); input.value=''; save(); render();
}};
document.getElementById('input').addEventListener('keydown',e=>{{if(e.key==='Enter')document.getElementById('add').click();}});
document.getElementById('list').onclick=e=>{{
  const li=e.target.closest('li'); if(!li) return; const t=tasks.find(x=>x.id===li.dataset.id); if(!t) return;
  if(e.target.classList.contains('box')||e.target.classList.contains('txt')){{t.done=!t.done; save(); render();}}
  if(e.target.tagName==='BUTTON'){{tasks=tasks.filter(x=>x.id!==t.id); save(); render();}}
}};
document.querySelectorAll('.chip').forEach(c=>c.onclick=()=>{{
  document.querySelectorAll('.chip').forEach(x=>x.classList.remove('on')); c.classList.add('on'); filter=c.dataset.f; render();
}});
render();
</script></body></html>"""


def _kanban_html(title: str, prompt: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{title}</title>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#0B0F14;--surface:#151B24;--line:#2A3444;--text:#E8EEF7;--muted:#93A0B4;--accent:#5EEAD4}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"IBM Plex Sans",system-ui;color:var(--text);background:radial-gradient(900px 500px at 100% 0,rgba(94,234,212,.12),transparent),var(--bg)}}
.app{{max-width:1100px;margin:0 auto;padding:24px}}.brand{{font-family:Sora,sans-serif;margin:0 0 6px}}
.sub{{color:var(--muted);margin:0 0 18px}}.board{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}
.col{{background:var(--surface);border:1px solid var(--line);border-radius:16px;min-height:420px;padding:12px}}
.col h3{{margin:4px 8px 12px;font-size:14px;color:var(--muted);letter-spacing:.08em;text-transform:uppercase}}
.card{{background:#1C2430;border:1px solid var(--line);border-radius:12px;padding:12px;margin-bottom:10px}}
.card .actions{{display:flex;gap:6px;margin-top:10px}}
button,input{{font:inherit}}button{{border:0;border-radius:8px;padding:8px 10px;cursor:pointer;background:var(--accent);color:#042f2e;font-weight:700}}
button.ghost{{background:transparent;color:var(--text);border:1px solid var(--line)}}.composer{{display:flex;gap:8px;margin-bottom:16px}}
input{{flex:1;padding:12px;border-radius:12px;border:1px solid var(--line);background:#1C2430;color:var(--text)}}
@media(max-width:860px){{.board{{grid-template-columns:1fr}}}}
</style></head><body>
<div class="app">
  <h1 class="brand">{title}</h1>
  <p class="sub">{prompt[:90]}</p>
  <div class="composer"><input id="title" placeholder="新卡片标题…"/><button id="add">添加卡片</button></div>
  <div class="board" id="board"></div>
</div>
<script>
const KEY='forge_kanban_v1'; const cols=['todo','doing','done'];
const labels={{todo:'待开始',doing:'进行中',done:'已完成'}};
let cards=JSON.parse(localStorage.getItem(KEY)||'[]');
const save=()=>localStorage.setItem(KEY,JSON.stringify(cards));
const uid=()=>Math.random().toString(36).slice(2,9);
function move(id,dir){{
  const c=cards.find(x=>x.id===id); if(!c) return;
  const i=cols.indexOf(c.status); const n=Math.max(0,Math.min(2,i+dir)); c.status=cols[n]; save(); render();
}}
function render(){{
  const board=document.getElementById('board');
  board.innerHTML=cols.map(st=>`<div class="col"><h3>${{labels[st]}}</h3>${{
    cards.filter(c=>c.status===st).map(c=>`<div class="card"><div>${{c.title}}</div><div class="actions">
      <button class="ghost" onclick="move('${{c.id}}',-1)">←</button>
      <button class="ghost" onclick="move('${{c.id}}',1)">→</button>
      <button class="ghost" onclick="(cards=cards.filter(x=>x.id!=='${{c.id}}'),save(),render())">删除</button>
    </div></div>`).join('')||'<div style="color:#93A0B4;padding:8px">空列</div>'
  }}</div>`).join('');
}}
document.getElementById('add').onclick=()=>{{
  const input=document.getElementById('title'); const t=input.value.trim(); if(!t) return;
  cards.unshift({{id:uid(),title:t,status:'todo'}}); input.value=''; save(); render();
}};
render();
</script></body></html>"""


def _habit_html(title: str, prompt: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{title}</title>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#0B0F14;--surface:#151B24;--line:#2A3444;--text:#E8EEF7;--muted:#93A0B4;--accent:#F472B6}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"IBM Plex Sans",system-ui;color:var(--text);background:radial-gradient(800px 400px at 20% 0,rgba(244,114,182,.15),transparent),var(--bg)}}
.app{{max-width:880px;margin:0 auto;padding:24px}}.brand{{font-family:Sora,sans-serif}}
.item{{display:flex;justify-content:space-between;gap:12px;align-items:center;padding:14px 16px;border:1px solid var(--line);border-radius:14px;background:var(--surface);margin-bottom:10px}}
.meta{{color:var(--muted);font-size:13px}}.btn{{border:0;border-radius:10px;padding:10px 14px;background:var(--accent);color:#2a0b1a;font-weight:700;cursor:pointer}}
.composer{{display:flex;gap:8px;margin:16px 0}}input{{flex:1;padding:12px;border-radius:12px;border:1px solid var(--line);background:#1C2430;color:var(--text)}}
.heat{{display:flex;gap:4px;margin-top:8px}}.dot{{width:12px;height:12px;border-radius:3px;background:#1C2430;border:1px solid var(--line)}}.dot.on{{background:var(--accent);border-color:transparent}}
</style></head><body>
<div class="app">
  <h1 class="brand">{title}</h1>
  <p class="meta">{prompt[:90]}</p>
  <div class="composer"><input id="name" placeholder="新习惯，例如：晨跑 20 分钟"/><button class="btn" id="add">添加</button></div>
  <div id="list"></div>
</div>
<script>
const KEY='forge_habit_v1';
let habits=JSON.parse(localStorage.getItem(KEY)||'[]');
const save=()=>localStorage.setItem(KEY,JSON.stringify(habits));
const today=()=>new Date().toISOString().slice(0,10);
const uid=()=>Math.random().toString(36).slice(2,9);
function streak(h){{
  let s=0; const d=new Date();
  for(;;){{ const k=d.toISOString().slice(0,10); if((h.checks||[]).includes(k)){{s++; d.setDate(d.getDate()-1);}} else break; }}
  return s;
}}
function week(h){{
  const arr=[]; const d=new Date();
  for(let i=6;i>=0;i--){{ const x=new Date(d); x.setDate(d.getDate()-i); const k=x.toISOString().slice(0,10); arr.push((h.checks||[]).includes(k)); }}
  return arr;
}}
function render(){{
  const list=document.getElementById('list');
  if(!habits.length){{list.innerHTML='<p class="meta">还没有习惯，创建一个开始连续打卡。</p>';return;}}
  list.innerHTML=habits.map(h=>`<div class="item"><div><strong>${{h.name}}</strong><div class="meta">连续 ${{streak(h)}} 天</div>
    <div class="heat">${{week(h).map(on=>`<span class="dot ${{on?'on':''}}"></span>`).join('')}}</div></div>
    <button class="btn" onclick="toggle('${{h.id}}')">${{(h.checks||[]).includes(today())?'已打卡':'打卡'}}</button></div>`).join('');
}}
function toggle(id){{
  const h=habits.find(x=>x.id===id); if(!h) return; h.checks=h.checks||[]; const t=today();
  if(h.checks.includes(t)) h.checks=h.checks.filter(x=>x!==t); else h.checks.push(t);
  save(); render();
}}
document.getElementById('add').onclick=()=>{{
  const input=document.getElementById('name'); const n=input.value.trim(); if(!n) return;
  habits.unshift({{id:uid(),name:n,checks:[]}}); input.value=''; save(); render();
}};
render();
</script></body></html>"""


def _notes_html(title: str, prompt: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{title}</title>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#0B0F14;--surface:#151B24;--line:#2A3444;--text:#E8EEF7;--muted:#93A0B4;--accent:#A78BFA}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"IBM Plex Sans",system-ui;color:var(--text);background:var(--bg)}}
.app{{display:grid;grid-template-columns:280px 1fr;min-height:100vh}}
.side{{border-right:1px solid var(--line);padding:18px;background:#10161f}}.main{{padding:22px}}
.brand{{font-family:Sora,sans-serif;margin:0 0 14px}}input,textarea,button{{font:inherit}}
input,textarea{{width:100%;background:#1C2430;border:1px solid var(--line);border-radius:12px;color:var(--text);padding:10px 12px;margin-bottom:10px}}
textarea{{min-height:280px;resize:vertical}}button{{border:0;border-radius:10px;padding:10px 12px;background:var(--accent);color:#1b1033;font-weight:700;cursor:pointer}}
.note{{padding:10px 12px;border-radius:10px;border:1px solid transparent;cursor:pointer;margin-bottom:6px}}
.note.active,.note:hover{{background:#1C2430;border-color:var(--line)}}.meta{{color:var(--muted);font-size:12px}}
@media(max-width:800px){{.app{{grid-template-columns:1fr}}}}
</style></head><body>
<div class="app">
  <aside class="side">
    <h1 class="brand">{title}</h1>
    <input id="q" placeholder="搜索…"/>
    <button id="new">新建笔记</button>
    <div id="list" style="margin-top:14px"></div>
  </aside>
  <main class="main">
    <input id="title" placeholder="标题"/>
    <input id="tags" placeholder="标签，逗号分隔"/>
    <textarea id="body" placeholder="写点什么…"></textarea>
    <button id="save">保存</button>
  </main>
</div>
<script>
const PROMPT = {json.dumps(prompt, ensure_ascii=False)};
const KEY='forge_notes_v1';
let notes=JSON.parse(localStorage.getItem(KEY)||'[]');
let current=notes[0]?.id||null;
const saveAll=()=>localStorage.setItem(KEY,JSON.stringify(notes));
const uid=()=>Math.random().toString(36).slice(2,9);
function renderList(){{
  const q=document.getElementById('q').value.trim().toLowerCase();
  const list=document.getElementById('list');
  const view=notes.filter(n=>!q||n.title.toLowerCase().includes(q)||n.body.toLowerCase().includes(q)||(n.tags||'').toLowerCase().includes(q));
  list.innerHTML=view.map(n=>`<div class="note ${{n.id===current?'active':''}}" data-id="${{n.id}}"><strong>${{n.title||'无标题'}}</strong><div class="meta">${{n.tags||'无标签'}}</div></div>`).join('')||'<div class="meta">没有笔记</div>';
}}
function loadCurrent(){{
  const n=notes.find(x=>x.id===current);
  document.getElementById('title').value=n?.title||'';
  document.getElementById('tags').value=n?.tags||'';
  document.getElementById('body').value=n?.body||'';
}}
document.getElementById('list').onclick=e=>{{
  const el=e.target.closest('.note'); if(!el) return; current=el.dataset.id; renderList(); loadCurrent();
}};
document.getElementById('new').onclick=()=>{{
  const n={{id:uid(),title:'新闪念',tags:'',body:''}}; notes.unshift(n); current=n.id; saveAll(); renderList(); loadCurrent();
}};
document.getElementById('save').onclick=()=>{{
  let n=notes.find(x=>x.id===current); if(!n){{n={{id:uid()}}; notes.unshift(n); current=n.id;}}
  n.title=document.getElementById('title').value.trim()||'无标题';
  n.tags=document.getElementById('tags').value.trim();
  n.body=document.getElementById('body').value; saveAll(); renderList();
}};
document.getElementById('q').oninput=renderList;
if(!notes.length){{notes=[{{id:uid(),title:'欢迎',tags:'forge',body:PROMPT}}] ; current=notes[0].id; saveAll();}}
renderList(); loadCurrent();
</script></body></html>"""


def _budget_html(title: str, prompt: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{title}</title>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#0B0F14;--surface:#151B24;--line:#2A3444;--text:#E8EEF7;--muted:#93A0B4;--accent:#34D399;--danger:#FB7185}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"IBM Plex Sans",system-ui;color:var(--text);background:radial-gradient(900px 400px at 80% 0,rgba(52,211,153,.12),transparent),var(--bg)}}
.app{{max-width:920px;margin:0 auto;padding:24px}}.brand{{font-family:Sora,sans-serif}}
.grid{{display:grid;grid-template-columns:1.2fr .8fr;gap:14px}} .card{{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:14px}}
.row{{display:flex;gap:8px;margin-bottom:8px}} input,select{{flex:1;padding:10px;border-radius:10px;border:1px solid var(--line);background:#1C2430;color:var(--text)}}
button{{border:0;border-radius:10px;padding:10px 14px;background:var(--accent);color:#052e1d;font-weight:700;cursor:pointer}}
.item{{display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--line)}}
.bar{{height:10px;border-radius:999px;background:#1C2430;overflow:hidden;margin:6px 0 12px}}
.bar>i{{display:block;height:100%;background:var(--accent)}} .in{{color:var(--accent)}} .out{{color:var(--danger)}}
@media(max-width:800px){{.grid{{grid-template-columns:1fr}}}}
</style></head><body>
<div class="app">
  <h1 class="brand">{title}</h1>
  <p style="color:var(--muted)">{prompt[:90]}</p>
  <div class="grid">
    <div class="card">
      <div class="row">
        <select id="type"><option value="out">支出</option><option value="in">收入</option></select>
        <select id="cat"><option>餐饮</option><option>交通</option><option>住房</option><option>娱乐</option><option>工资</option><option>其他</option></select>
      </div>
      <div class="row"><input id="amount" type="number" placeholder="金额"/><input id="note" placeholder="备注"/><button id="add">记一笔</button></div>
      <div id="list"></div>
    </div>
    <div class="card" id="stats"></div>
  </div>
</div>
<script>
const KEY='forge_budget_v1';
let entries=JSON.parse(localStorage.getItem(KEY)||'[]');
const save=()=>localStorage.setItem(KEY,JSON.stringify(entries));
const uid=()=>Math.random().toString(36).slice(2,9);
function render(){{
  const list=document.getElementById('list');
  list.innerHTML=entries.slice(0,40).map(e=>`<div class="item"><div><strong class="${{e.type}}">${{e.type==='in'?'+':'-'}}${{Number(e.amount).toFixed(2)}}</strong> · ${{e.cat}}<div style="color:#93A0B4;font-size:12px">${{e.note||''}}</div></div><button style="background:transparent;color:#FB7185" onclick="(entries=entries.filter(x=>x.id!=='${{e.id}}'),save(),render())">删</button></div>`).join('')||'<div style="color:#93A0B4">暂无记录</div>';
  const income=entries.filter(e=>e.type==='in').reduce((s,e)=>s+Number(e.amount),0);
  const outcome=entries.filter(e=>e.type==='out').reduce((s,e)=>s+Number(e.amount),0);
  const cats={{}}; entries.filter(e=>e.type==='out').forEach(e=>cats[e.cat]=(cats[e.cat]||0)+Number(e.amount));
  const max=Math.max(1,...Object.values(cats));
  document.getElementById('stats').innerHTML=`<h3>本月概览</h3><p>收入 <span class="in">${{income.toFixed(2)}}</span></p><p>支出 <span class="out">${{outcome.toFixed(2)}}</span></p><p>结余 <strong>${{(income-outcome).toFixed(2)}}</strong></p>
    <h4>分类占比</h4>${{Object.entries(cats).map(([k,v])=>`<div>${{k}} ${{v.toFixed(2)}}<div class="bar"><i style="width:${{v/max*100}}%"></i></div></div>`).join('')||'<div style="color:#93A0B4">暂无支出</div>'}}`;
}}
document.getElementById('add').onclick=()=>{{
  const amount=Number(document.getElementById('amount').value); if(!amount) return;
  entries.unshift({{id:uid(),type:document.getElementById('type').value,cat:document.getElementById('cat').value,amount,note:document.getElementById('note').value.trim(),ts:Date.now()}});
  document.getElementById('amount').value=''; document.getElementById('note').value=''; save(); render();
}};
render();
</script></body></html>"""


def _landing_html(title: str, prompt: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{title}</title>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#070A0F;--text:#F3F6FB;--muted:#9AA6BA;--accent:#60A5FA}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"IBM Plex Sans",system-ui;color:var(--text);background:radial-gradient(1000px 500px at 50% -10%,rgba(96,165,250,.2),transparent),var(--bg)}}
.wrap{{max-width:980px;margin:0 auto;padding:40px 20px 80px}} .hero{{text-align:center;padding:48px 0 30px}}
h1,h2{{font-family:Sora,sans-serif}} .editable{{outline:1px dashed transparent;border-radius:8px;padding:4px 6px}}
.editable:hover,.editable:focus{{outline-color:rgba(96,165,250,.5)}} .btn{{display:inline-block;margin-top:18px;background:var(--accent);color:#04101f;padding:12px 18px;border-radius:12px;font-weight:700;border:0;cursor:pointer}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:28px 0}} .card{{background:#121826;border:1px solid #243044;border-radius:16px;padding:16px}}
.toolbar{{position:sticky;top:0;background:rgba(7,10,15,.85);backdrop-filter:blur(8px);padding:10px 0;display:flex;justify-content:flex-end;gap:8px}}
@media(max-width:800px){{.grid{{grid-template-columns:1fr}}}}
</style></head><body>
<div class="wrap">
  <div class="toolbar"><button class="btn" id="save">保存文案</button><button class="btn" id="reset" style="background:transparent;color:var(--text);border:1px solid #243044">重置</button></div>
  <section class="hero">
    <h1 class="editable" data-k="headline" contenteditable="true">{title}</h1>
    <p class="editable" data-k="sub" contenteditable="true" style="color:var(--muted);max-width:640px;margin:12px auto">{prompt[:120]}</p>
    <button class="btn editable" data-k="cta" contenteditable="true">立即开始</button>
  </section>
  <section class="grid">
    <div class="card"><h3 class="editable" data-k="f1t" contenteditable="true">多智能体协作</h3><p class="editable" data-k="f1d" contenteditable="true" style="color:var(--muted)">把需求拆成分析、架构、编码、审查。</p></div>
    <div class="card"><h3 class="editable" data-k="f2t" contenteditable="true">即时预览</h3><p class="editable" data-k="f2d" contenteditable="true" style="color:var(--muted)">生成即可在沙箱中交互验证。</p></div>
    <div class="card"><h3 class="editable" data-k="f3t" contenteditable="true">可持续迭代</h3><p class="editable" data-k="f3d" contenteditable="true" style="color:var(--muted)">对话式修改，保留数据兼容。</p></div>
  </section>
</div>
<script>
const KEY='forge_landing_v1';
const nodes=[...document.querySelectorAll('[data-k]')];
const defaults=Object.fromEntries(nodes.map(n=>[n.dataset.k,n.innerText]));
const saved=JSON.parse(localStorage.getItem(KEY)||'{{}}');
nodes.forEach(n=>{{ if(saved[n.dataset.k]) n.innerText=saved[n.dataset.k]; }});
document.getElementById('save').onclick=()=>{{
  const data=Object.fromEntries(nodes.map(n=>[n.dataset.k,n.innerText.trim()]));
  localStorage.setItem(KEY,JSON.stringify(data)); alert('已保存到本地');
}};
document.getElementById('reset').onclick=()=>{{
  localStorage.removeItem(KEY); nodes.forEach(n=>n.innerText=defaults[n.dataset.k]);
}};
</script></body></html>"""


def _waitlist_html(title: str, prompt: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{title}</title>
<meta name="description" content="{prompt[:120]}"/>
<meta property="og:title" content="{title}"/><meta property="og:description" content="{prompt[:120]}"/>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#061018;--text:#E8F4FF;--muted:#8BA4B8;--accent:#38BDF8;--line:#1E3344;--surface:#0C1A24}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"IBM Plex Sans",system-ui;color:var(--text);background:radial-gradient(900px 480px at 50% -10%,rgba(56,189,248,.22),transparent),var(--bg)}}
.wrap{{max-width:880px;margin:0 auto;padding:48px 20px 80px}}h1,h2{{font-family:Sora,sans-serif}}
.hero{{text-align:center;padding:28px 0 8px}}.sub{{color:var(--muted);max-width:560px;margin:12px auto 22px;line-height:1.6}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:28px 0}}
.card{{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:16px}}
.panel{{background:var(--surface);border:1px solid var(--line);border-radius:18px;padding:18px;margin-top:18px}}
.row{{display:flex;gap:10px;flex-wrap:wrap}}input{{flex:1;min-width:180px;padding:12px 14px;border-radius:12px;border:1px solid var(--line);background:#102230;color:var(--text)}}
button{{border:0;border-radius:12px;padding:12px 16px;background:var(--accent);color:#042033;font-weight:700;cursor:pointer}}
.meta{{color:var(--muted);font-size:13px}}.bar{{height:10px;border-radius:999px;background:#102230;overflow:hidden;margin-top:8px}}.bar>i{{display:block;height:100%;background:var(--accent)}}
.list{{margin-top:14px;max-height:220px;overflow:auto}}.item{{display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--line);font-size:14px}}
.empty{{color:var(--muted);padding:18px;text-align:center}}@media(max-width:800px){{.grid{{grid-template-columns:1fr}}.row{{flex-direction:column}}button{{width:100%}}}}
</style></head><body>
<div class="wrap">
  <section class="hero">
    <h1>{title}</h1>
    <p class="sub">{prompt[:140]}</p>
    <p class="meta" id="count">已有 0 人加入候补</p>
  </section>
  <section class="grid">
    <div class="card"><h3>更快交付</h3><p class="meta">从一句话到可运行切片</p></div>
    <div class="card"><h3>可经营</h3><p class="meta">候补与转化路径可演示</p></div>
    <div class="card"><h3>可观测</h3><p class="meta">关键 CTA 写入本地事件</p></div>
  </section>
  <section class="panel">
    <h2>加入候补名单</h2>
    <p class="meta">演示环境：邮箱只存本机，不会真实发信。</p>
    <div class="row" style="margin-top:12px">
      <input id="email" type="email" placeholder="you@company.com"/>
      <button id="join" data-track="waitlist_join">预约名额</button>
    </div>
    <p class="meta" id="err" style="color:#FB7185;min-height:18px"></p>
    <h3 style="margin-top:18px">转化漏斗（本地）</h3>
    <div class="meta">访问 → 提交 → 有效邮箱</div>
    <div class="bar"><i id="funnel" style="width:8%"></i></div>
    <div class="list" id="list"></div>
  </section>
</div>
<script>
const KEY='forge_waitlist_v1';
let rows=JSON.parse(localStorage.getItem(KEY)||'[]');
const save=()=>localStorage.setItem(KEY,JSON.stringify(rows));
const track=(n,p)=>window.forgeTrack&&window.forgeTrack(n,p);
track('waitlist_view',{{}});
function render(){{
  document.getElementById('count').textContent='已有 '+rows.length+' 人加入候补';
  const list=document.getElementById('list');
  if(!rows.length){{list.innerHTML='<div class="empty">还没有报名，成为第一个。</div>';document.getElementById('funnel').style.width='8%';return;}}
  list.innerHTML=rows.slice(0,30).map(r=>`<div class="item"><span>${{r.email}}</span><span class="meta">${{new Date(r.ts).toLocaleString()}}</span></div>`).join('');
  document.getElementById('funnel').style.width=Math.min(100,12+rows.length*8)+'%';
}}
document.getElementById('join').onclick=()=>{{
  const email=document.getElementById('email').value.trim().toLowerCase();
  const err=document.getElementById('err');
  if(!/^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$/.test(email)){{err.textContent='请填写有效邮箱';track('waitlist_invalid',{{}});return;}}
  if(rows.some(r=>r.email===email)){{err.textContent='该邮箱已在名单中';return;}}
  err.textContent=''; rows.unshift({{email,ts:Date.now()}}); save(); document.getElementById('email').value='';
  track('waitlist_join',{{email_domain:email.split('@')[1]}}); render();
}};
render();
</script></body></html>"""


def _pricing_html(title: str, prompt: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{title}</title>
<meta name="description" content="{prompt[:120]}"/>
<meta property="og:title" content="{title}"/><meta property="og:description" content="{prompt[:120]}"/>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#0B0714;--text:#F4F0FF;--muted:#A79BC4;--accent:#A78BFA;--line:#2A2140;--surface:#151022}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"IBM Plex Sans",system-ui;color:var(--text);background:radial-gradient(900px 500px at 70% -20%,rgba(167,139,250,.25),transparent),var(--bg)}}
.wrap{{max-width:980px;margin:0 auto;padding:40px 18px 90px}}h1{{font-family:Sora,sans-serif;text-align:center;margin-bottom:8px}}
.sub{{text-align:center;color:var(--muted);max-width:620px;margin:0 auto 22px}}.toggle{{display:flex;justify-content:center;gap:8px;margin-bottom:22px}}
.chip{{border:1px solid var(--line);background:#1A1430;color:var(--muted);border-radius:999px;padding:8px 14px;cursor:pointer}}.chip.on{{background:var(--accent);color:#1b1033;border-color:transparent;font-weight:700}}
.plans{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}.card{{background:var(--surface);border:1px solid var(--line);border-radius:18px;padding:18px;position:relative}}
.card.hot{{border-color:rgba(167,139,250,.7);box-shadow:0 0 0 1px rgba(167,139,250,.25)}} .badge{{position:absolute;top:12px;right:12px;background:var(--accent);color:#1b1033;font-size:12px;font-weight:700;padding:4px 8px;border-radius:999px}}
.price{{font-family:Sora,sans-serif;font-size:34px;margin:10px 0}}button{{width:100%;border:0;border-radius:12px;padding:12px;margin-top:14px;background:var(--accent);color:#1b1033;font-weight:700;cursor:pointer}}
ul{{padding-left:18px;color:var(--muted);line-height:1.7}}.drawer{{position:fixed;inset:0;background:rgba(0,0,0,.55);display:none;align-items:flex-end;justify-content:center}}
.drawer.on{{display:flex}}.sheet{{width:min(440px,100%);background:#151022;border:1px solid var(--line);border-radius:18px 18px 0 0;padding:18px}}
input{{width:100%;margin:8px 0;padding:12px;border-radius:12px;border:1px solid var(--line);background:#1A1430;color:var(--text)}}
.meta{{color:var(--muted);font-size:13px}}.orders{{margin-top:28px}}.item{{display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--line)}}
@media(max-width:860px){{.plans{{grid-template-columns:1fr}}}}
</style></head><body>
<div class="wrap">
  <h1>{title}</h1>
  <p class="sub">{prompt[:140]} · Checkout 仅为示意，订单存本地</p>
  <div class="toggle">
    <button class="chip on" data-c="month" id="m">按月</button>
    <button class="chip" data-c="year" id="y">按年 · 省 20%</button>
  </div>
  <div class="plans" id="plans"></div>
  <section class="orders card" style="margin-top:22px">
    <h3>本地订单</h3>
    <div id="orders" class="meta">暂无订单</div>
  </section>
</div>
<div class="drawer" id="drawer"><div class="sheet">
  <h3 id="dtitle">Checkout 示意</h3>
  <p class="meta">不会产生真实扣款</p>
  <input id="name" placeholder="姓名"/><input id="email" type="email" placeholder="邮箱"/>
  <button id="pay" data-track="checkout_confirm">确认下单（示意）</button>
  <button id="close" style="background:transparent;color:var(--text);border:1px solid var(--line);margin-top:8px">关闭</button>
  <p class="meta" id="err" style="color:#FB7185;min-height:18px"></p>
</div></div>
<script>
const KEY='forge_pricing_orders_v1';
let cycle='month'; let selected=null;
let orders=JSON.parse(localStorage.getItem(KEY)||'[]');
const track=(n,p)=>window.forgeTrack&&window.forgeTrack(n,p);
const plans=[
  {{id:'starter',name:'Starter',m:29,y:278,perks:['基础生成','本地导出']}},
  {{id:'pro',name:'Pro',m:79,y:758,hot:true,perks:['多智能体流水线','上线就绪分','优先支持']}},
  {{id:'team',name:'Team',m:159,y:1526,perks:['协作席位','指标面板','SOP 模板']}},
];
function money(p){{return cycle==='month'?p.m:p.y;}}
function renderPlans(){{
  document.getElementById('plans').innerHTML=plans.map(p=>`<div class="card ${{p.hot?'hot':''}}">${{p.hot?'<span class="badge">推荐</span>':''}}
    <h3>${{p.name}}</h3><div class="price">¥${{money(p)}}<span class="meta">/${{cycle==='month'?'月':'年'}}</span></div>
    <ul>${{p.perks.map(x=>`<li>${{x}}</li>`).join('')}}</ul>
    <button data-track="select_plan" onclick="openCheckout('${{p.id}}')">选择 ${{p.name}}</button></div>`).join('');
}}
function renderOrders(){{
  const el=document.getElementById('orders');
  if(!orders.length){{el.innerHTML='<div class="meta">暂无订单，选择套餐试一次 Checkout 示意。</div>';return;}}
  el.innerHTML=orders.map(o=>`<div class="item"><div><strong>${{o.plan}}</strong> · ${{o.cycle}}<div class="meta">${{o.name}} · ${{o.email}}</div></div><div>¥${{o.amount}}<div class="meta">${{o.id}}</div></div></div>`).join('');
}}
function openCheckout(id){{
  selected=plans.find(p=>p.id===id); if(!selected) return;
  track('select_plan',{{plan:id,cycle}});
  document.getElementById('dtitle').textContent='Checkout · '+selected.name;
  document.getElementById('drawer').classList.add('on');
}}
document.getElementById('close').onclick=()=>document.getElementById('drawer').classList.remove('on');
document.querySelectorAll('.chip').forEach(c=>c.onclick=()=>{{
  document.querySelectorAll('.chip').forEach(x=>x.classList.remove('on')); c.classList.add('on'); cycle=c.dataset.c; renderPlans();
}});
document.getElementById('pay').onclick=()=>{{
  const name=document.getElementById('name').value.trim();
  const email=document.getElementById('email').value.trim();
  const err=document.getElementById('err');
  if(!name||!/^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$/.test(email)){{err.textContent='请填写姓名与有效邮箱';return;}}
  const amount=money(selected);
  const order={{id:'ord_'+Math.random().toString(36).slice(2,8),plan:selected.name,cycle,amount,name,email,ts:Date.now()}};
  orders.unshift(order); localStorage.setItem(KEY,JSON.stringify(orders));
  track('checkout_confirm',{{plan:selected.id,cycle,amount}});
  err.textContent=''; document.getElementById('drawer').classList.remove('on');
  document.getElementById('name').value=''; document.getElementById('email').value=''; renderOrders();
}};
renderPlans(); renderOrders();
</script></body></html>"""


def _store_html(title: str, prompt: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{title}</title>
<meta name="description" content="{prompt[:120]}"/>
<meta property="og:title" content="{title}"/><meta property="og:description" content="{prompt[:120]}"/>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#06140F;--text:#E8FFF6;--muted:#8FB3A6;--accent:#34D399;--line:#1C3A30;--surface:#0C1F18}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"IBM Plex Sans",system-ui;color:var(--text);background:radial-gradient(900px 480px at 10% 0,rgba(52,211,153,.18),transparent),var(--bg)}}
.wrap{{max-width:1000px;margin:0 auto;padding:28px 18px 80px}} .top{{display:flex;justify-content:space-between;align-items:end;gap:12px;flex-wrap:wrap}}
h1{{font-family:Sora,sans-serif;margin:0}} .meta{{color:var(--muted)}} .grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:22px}}
.card{{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:16px}} .price{{font-family:Sora,sans-serif;font-size:26px;margin:10px 0}}
button{{border:0;border-radius:12px;padding:10px 14px;background:var(--accent);color:#052e1d;font-weight:700;cursor:pointer}}
.cart{{margin-top:22px}}.row{{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-bottom:1px solid var(--line)}}
.empty{{padding:28px;text-align:center;color:var(--muted)}}@media(max-width:860px){{.grid{{grid-template-columns:1fr}}}}
</style></head><body>
<div class="wrap">
  <div class="top">
    <div><h1>{title}</h1><p class="meta">{prompt[:120]}</p></div>
    <button id="checkout" data-track="store_checkout">结算示意（<span id="n">0</span>）</button>
  </div>
  <div class="grid" id="grid"></div>
  <section class="card cart">
    <h3>购物车 / 订单</h3>
    <div id="cart"></div>
    <div id="orders" class="meta" style="margin-top:14px"></div>
  </section>
</div>
<script>
const CART_KEY='forge_store_cart_v1'; const ORD_KEY='forge_store_orders_v1';
const products=[
  {{id:'pack-a',name:'灵感包 A',desc:'落地页文案骨架',price:19}},
  {{id:'pack-b',name:'指标面板套件',desc:'就绪分与漏斗组件',price:39}},
  {{id:'pack-c',name:'运维 SOP 模板',desc:'故障复盘清单',price:59}},
];
let cart=JSON.parse(localStorage.getItem(CART_KEY)||'{{}}');
let orders=JSON.parse(localStorage.getItem(ORD_KEY)||'[]');
const save=()=>localStorage.setItem(CART_KEY,JSON.stringify(cart));
const track=(n,p)=>window.forgeTrack&&window.forgeTrack(n,p);
function count(){{return Object.values(cart).reduce((s,n)=>s+n,0);}}
function render(){{
  document.getElementById('n').textContent=count();
  document.getElementById('grid').innerHTML=products.map(p=>`<div class="card"><h3>${{p.name}}</h3><p class="meta">${{p.desc}}</p><div class="price">¥${{p.price}}</div>
    <button data-track="add_cart" onclick="add('${{p.id}}')">加入购物车</button></div>`).join('');
  const lines=Object.entries(cart).map(([id,qty])=>{{const p=products.find(x=>x.id===id); return p?`<div class="row"><div>${{p.name}} × ${{qty}}</div><div>¥${{p.price*qty}} <button style="background:transparent;color:#FB7185;margin-left:8px" onclick="dec('${{id}}')">撤</button></div></div>`:''}}).join('');
  document.getElementById('cart').innerHTML=lines||'<div class="empty">购物车是空的，挑一件数字商品试试。</div>';
  document.getElementById('orders').innerHTML=orders.length?orders.map(o=>`<div class="row"><span>订单 ${{o.id}}</span><span>¥${{o.total}}</span></div>`).join(''):'暂无订单';
}}
function add(id){{cart[id]=(cart[id]||0)+1; save(); track('add_cart',{{id}}); render();}}
function dec(id){{cart[id]=(cart[id]||0)-1; if(cart[id]<=0) delete cart[id]; save(); render();}}
document.getElementById('checkout').onclick=()=>{{
  if(!count()){{alert('购物车为空'); return;}}
  const total=Object.entries(cart).reduce((s,[id,qty])=>{{const p=products.find(x=>x.id===id); return s+(p?p.price*qty:0);}},0);
  const order={{id:'S'+Math.random().toString(36).slice(2,8),total,items:{{...cart}},ts:Date.now()}};
  orders.unshift(order); localStorage.setItem(ORD_KEY,JSON.stringify(orders));
  cart={{}}; save(); track('store_checkout',{{total,items:order.items}}); render();
  alert('已生成示意订单 '+order.id);
}};
render();
</script></body></html>"""


def review_offline(html: str) -> dict[str, Any]:
    issues = []
    if "localStorage" not in html:
        issues.append("缺少 localStorage 持久化")
    if "<!DOCTYPE" not in html.upper():
        issues.append("缺少 DOCTYPE")
    if "viewport" not in html:
        issues.append("缺少 viewport")
    if 'name="description"' not in html and "name='description'" not in html:
        issues.append("缺少 meta description")
    score = 92 - 8 * len(issues)
    return {
        "score": max(60, score),
        "issues": issues or ["未发现阻断性问题"],
        "fixes_applied": ["离线审查通过，保留生成结果"],
        "html": html,
    }
