import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Sparkles } from 'lucide-react'
import { api, type Health, type PlatformMetrics, type ProjectSummary, type Template } from '../lib/api'

const EXAMPLES = [
  '做一个可经营的候补增长页：卖点 + 邮箱候补 + 本地转化漏斗',
  '做一个 SaaS 三档定价页，带 Checkout 示意抽屉与本地订单',
  '做一个轻量数字商品小店：购物车与下单示意',
  '做一个深色风格待办清单，支持筛选和本地保存',
]

export default function Home() {
  const navigate = useNavigate()
  const [prompt, setPrompt] = useState('')
  const [busy, setBusy] = useState(false)
  const [health, setHealth] = useState<Health | null>(null)
  const [metrics, setMetrics] = useState<PlatformMetrics | null>(null)
  const [templates, setTemplates] = useState<Template[]>([])
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([api.health(), api.templates(), api.projects(), api.metrics().catch(() => null)])
      .then(([h, t, p, m]) => {
        setHealth(h)
        setTemplates(t)
        setProjects(p)
        setMetrics(m)
      })
      .catch((e) => setError(String(e.message || e)))
  }, [])

  async function create(fromPrompt?: string, templateId?: string) {
    const text = (fromPrompt ?? prompt).trim()
    if (!text) return
    setBusy(true)
    setError('')
    try {
      const project = await api.createProject({ prompt: text, template_id: templateId })
      navigate(`/p/${project.id}`)
    } catch (e) {
      setError(String((e as Error).message || e))
      setBusy(false)
    }
  }

  return (
    <div className="app-shell">
      <div className="container">
        <nav className="nav">
          <div className="brand">
            <span className="brand-mark" />
            Forge
          </div>
          <div className={`pill ${health?.llm_ready ? '' : 'warn'}`}>
            <span className="dot" />
            {health
              ? health.llm_ready
                ? `LLM · ${health.model}`
                : health.configured
                  ? 'LLM 暂不可用 · 离线回退'
                  : '离线模板模式'
              : '检测中…'}
          </div>
        </nav>

        <header className="hero">
          <h1>从一句话到可上线切片</h1>
          <p>
            ROOT AI Native 笔试 Demo。多智能体完成分析 → 架构 → 生成 → 审查 → 上线就绪；
            即时预览与对话迭代。偏「可经营」最小闭环，而非玩具预览。数据持久化在本地。
          </p>

          <div className="composer-card">
            <textarea
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="描述你想构建的应用，例如：做一个带候补名单与转化漏斗的产品页…"
              onKeyDown={(e) => {
                if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') create()
              }}
            />
            <div className="composer-actions">
              <span className="mono" style={{ color: 'var(--muted)', fontSize: 12 }}>
                ⌘/Ctrl + Enter
              </span>
              <button className="btn btn-primary" disabled={busy || !prompt.trim()} onClick={() => create()}>
                <Sparkles size={16} />
                {busy ? '正在创建…' : '开始锻造'}
                <ArrowRight size={16} />
              </button>
            </div>
          </div>

          <div className="examples">
            {EXAMPLES.map((ex) => (
              <button key={ex} className="chip" onClick={() => setPrompt(ex)}>
                {ex}
              </button>
            ))}
          </div>
          {busy ? (
            <p style={{ color: 'var(--muted)', marginTop: 12 }}>已创建项目，正在进入工作台。首次生成大约 40–70 秒，请看五阶段进度。</p>
          ) : null}
          {error ? <p style={{ color: 'var(--danger)', marginTop: 12 }}>{error}</p> : null}
        </header>

        {metrics ? (
          <section className="section">
            <div className="section-head">
              <div>
                <h2>平台观测</h2>
                <p>流水线延迟 · 成功率 · LLM/离线模式 · 平均就绪分</p>
              </div>
            </div>
            <div className="metrics-strip">
              <div className="metric">
                <span>项目</span>
                <strong>{metrics.projects}</strong>
              </div>
              <div className="metric">
                <span>流水线次数</span>
                <strong>{metrics.runs}</strong>
              </div>
              <div className="metric">
                <span>成功率</span>
                <strong>{metrics.success_rate != null ? `${metrics.success_rate}%` : '—'}</strong>
              </div>
              <div className="metric">
                <span>平均耗时</span>
                <strong>
                  {metrics.avg_total_ms != null ? `${(metrics.avg_total_ms / 1000).toFixed(1)}s` : '—'}
                </strong>
              </div>
              <div className="metric">
                <span>平均就绪分</span>
                <strong>{metrics.avg_ship_score != null ? metrics.avg_ship_score : '—'}</strong>
              </div>
              <div className="metric">
                <span>模式</span>
                <strong>
                  {Object.entries(metrics.modes || {})
                    .map(([k, v]) => `${k}:${v}`)
                    .join(' · ') || '—'}
                </strong>
              </div>
            </div>
          </section>
        ) : null}

        <section className="section">
          <div className="section-head">
            <div>
              <h2>模板快速开始</h2>
              <p>经营向模板优先 · 亦可选工具类场景</p>
            </div>
          </div>
          <div className="grid">
            {templates.map((t) => (
              <button
                key={t.id}
                className="card"
                style={{ textAlign: 'left' }}
                onClick={() => create(t.prompt, t.id)}
                disabled={busy}
              >
                <div className="accent-bar" style={{ background: t.accent }} />
                <h3>{t.name}</h3>
                <p>{t.blurb}</p>
              </button>
            ))}
          </div>
        </section>

        <section className="section">
          <div className="section-head">
            <div>
              <h2>最近项目</h2>
              <p>SQLite 持久化 · 刷新不丢</p>
            </div>
          </div>
          <div className="project-list">
            {projects.length === 0 ? (
              <div className="empty">还没有项目，先用上面的输入框创建一个。</div>
            ) : (
              projects.map((p) => (
                <Link key={p.id} className="project-row" to={`/p/${p.id}`}>
                  <div>
                    <strong>{p.title}</strong>
                    <div style={{ color: 'var(--muted)', fontSize: 13, marginTop: 4 }}>{p.prompt}</div>
                  </div>
                  <span className="pill">
                    <span className="dot" />
                    {p.status}
                  </span>
                </Link>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  )
}
