# Forge · ROOT AI Native 全栈笔试 Demo

> 登录 Atoms 做过一个咖啡店之后，按同样的标准做的笔试 Demo：一句话进来，左边说明正在做什么，右边打开能点的页面。  
> **不用注册** · **刷新还在** · **可以继续改** · 在线：https://forge.nymora.cn

## 需求对齐

| 笔试要求 | Forge 实现 |
|---|---|
| 真实交互 | 创建项目、SSE 看 Agent 过程、iframe 预览可操作、对话迭代 |
| 数据持久化 | SQLite 存项目/消息/版本/流水线；生成应用内用 localStorage |
| 基本主流程 | 分析 → 架构 → 生成 → 审查 → **上线就绪** → 预览 |
| 至少一个延展能力 | 经营模板、就绪门禁、平台 Metrics、多轮迭代、版本回滚、HTML 导出 |
| 无需注册 | 打开即用；结账仅为本地示意 |
| 在线链接 | https://forge.nymora.cn |

## 技术栈

- **前端**：React + Vite + TypeScript
- **后端**：FastAPI + SSE + SQLite（aiosqlite）
- **Agent**：五阶段流水线（默认 DeepSeek `deepseek-chat`；无 Key / `FORCE_OFFLINE=1` 时离线精致模板）

## 本地启动

### 1. 后端

```bash
cd backend
# 已有上级 .venv 可直接用
source ../.venv/bin/activate
cp .env.example .env   # 填 OPENAI_API_KEY（DeepSeek）；不填则离线模板
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

健康检查：<http://127.0.0.1:8000/api/health>  
平台指标：<http://127.0.0.1:8000/api/metrics>

### 2. 前端

```bash
cd frontend
npm install
npm run dev
```

打开：<http://127.0.0.1:5173>

或根目录 `./start.sh`（若已配置）。

## 使用路径

1. 首页输入需求，或点候补、定价、商店、小工具、小游戏等卡片 →「开始构建」
2. 进入工作台，左侧看构建步骤，右侧打开预览
3. 打开「就绪」查看评分和检查项
4. 底部输入修改意见；可回看版本、回滚，也可导出 HTML

## 目录

```
root_forge/
├── backend/app/          # FastAPI + agents + services
│   └── agents/ship.py    # 上线就绪评分与补丁
├── frontend/src/         # React 工作台
├── data/                 # SQLite
├── README.md
└── WRITEUP.md            # 实现思路与完成度
```

## 环境变量

见 `backend/.env.example`。现网默认 DeepSeek：`OPENAI_BASE_URL=https://api.deepseek.com/v1`，`OPENAI_MODEL=deepseek-chat`。Key 只放 `.env`，不要提交。亦兼容其它 OpenAI Compatible 网关。
