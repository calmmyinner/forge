import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  Code2,
  Download,
  Eye,
  Gauge,
  History,
  Layers3,
  RefreshCw,
  Rocket,
  Send,
  Trash2,
} from 'lucide-react'
import { api, listenSSE, type Project, type Readiness, type RunMetrics } from '../lib/api'

type FeedItem = {
  id: string
  role: string
  content: string
}

const STAGE_ORDER = ['analyze', 'architect', 'generate', 'review', 'ship'] as const
const STAGE_LABEL: Record<string, string> = {
  analyze: '分析',
  architect: '架构',
  generate: '生成',
  review: '审查',
  ship: '上线就绪',
  iterate: '迭代',
  done: '完成',
  idle: '待命',
}

export default function Workspace() {
  const { id = '' } = useParams()
  const [project, setProject] = useState<Project | null>(null)
  const [feed, setFeed] = useState<FeedItem[]>([])
  const [stage, setStage] = useState('idle')
  const [doneStages, setDoneStages] = useState<string[]>([])
  const [tab, setTab] = useState<'preview' | 'code' | 'ship' | 'meta' | 'versions'>('preview')
  const [html, setHtml] = useState('')
  const [readiness, setReadiness] = useState<Readiness | null>(null)
  const [metrics, setMetrics] = useState<RunMetrics | null>(null)
  const [iterateText, setIterateText] = useState('')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const previewKey = useRef(0)
  const started = useRef(false)
  const feedEnd = useRef<HTMLDivElement>(null)

  const previewUrl = useMemo(() => {
    if (!id || !html) return ''
    return `/api/projects/${id}/preview?v=${previewKey.current}`
  }, [id, html])

  useEffect(() => {
    feedEnd.current?.scrollIntoView({ behavior: 'smooth' })
  }, [feed])

  useEffect(() => {
    if (!id) return
    let stop: (() => void) | undefined
    ;(async () => {
      try {
        const p = await api.project(id)
        setProject(p)
        setHtml(p.html_code || '')
        setReadiness(p.readiness || null)
        setMetrics(p.metrics || null)
        setFeed(
          p.messages.map((m) => ({
            id: m.id,
            role: m.role,
            content: m.content,
          })),
        )
        if ((p.status === 'pending' || p.status === 'failed') && !p.html_code && !started.current) {
          started.current = true
          stop = startGenerate(id)
        } else if (p.status === 'ready') {
          setStage('done')
          setDoneStages([...STAGE_ORDER])
        }
      } catch (e) {
        setError(String((e as Error).message || e))
      }
    })()
    return () => stop?.()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  function pushFeed(role: string, content: string) {
    setFeed((prev) => [...prev, { id: `${Date.now()}-${Math.random()}`, role, content }])
  }

  function startGenerate(projectId: string) {
    setRunning(true)
    setError('')
    setDoneStages([])
    setStage('analyze')
    pushFeed('system', '开始构建。我会先拆需求，再写一个打开就能看见内容的页面。')
    return listenSSE(`/api/projects/${projectId}/generate`, {
      onEvent: (event, data) => {
        if (event === 'stage') {
          const s = String(data.stage || '')
          setStage(s)
          if (data.done) {
            setDoneStages((prev) => (prev.includes(s) ? prev : [...prev, s]))
          }
          if (data.message) pushFeed('log', String(data.message))
        }
        if (event === 'log' && data.message) pushFeed('log', String(data.message))
        if (event === 'analysis') {
          setProject((prev) => (prev ? { ...prev, analysis: data.data as Record<string, unknown> } : prev))
          pushFeed('assistant', `我会做成「${(data.data as { title?: string })?.title || '这个应用'}」。`)
        }
        if (event === 'architecture') {
          setProject((prev) =>
            prev ? { ...prev, architecture: data.data as Record<string, unknown> } : prev,
          )
        }
        if (event === 'code' && data.html) {
          setHtml(String(data.html))
          previewKey.current += 1
        }
        if (event === 'review') {
          setProject((prev) =>
            prev ? { ...prev, review_notes: data.data as Record<string, unknown> } : prev,
          )
          const score = (data.data as { score?: number })?.score
          pushFeed('assistant', score != null ? `我看过一遍，大概 ${score} 分。` : '我看过一遍。')
        }
        if (event === 'ship') {
          const r = data.data as Readiness
          setReadiness(r)
          setProject((prev) => (prev ? { ...prev, readiness: r } : prev))
          pushFeed(
            'assistant',
            `就绪 ${r.score ?? '—'} 分。${r.verdict || (r.shippable ? '可以预览了。' : '还有几处要补。')}`,
          )
        }
        if (event === 'done') {
          setStage('done')
          setDoneStages([...STAGE_ORDER])
          if (data.html) {
            setHtml(String(data.html))
            previewKey.current += 1
          }
          if (data.readiness) setReadiness(data.readiness as Readiness)
          if (data.metrics) setMetrics(data.metrics as RunMetrics)
          pushFeed('assistant', String(data.message || '完成'))
          api.project(projectId).then(setProject).catch(() => undefined)
        }
        if (event === 'error') {
          setError(String(data.message || '生成失败'))
          pushFeed('system', `错误：${data.message}`)
        }
      },
      onDone: () => setRunning(false),
      onError: (err) => {
        setError(err.message)
        setRunning(false)
      },
    })
  }

  function startIterate() {
    if (!id || !iterateText.trim() || running) return
    const text = iterateText.trim()
    setIterateText('')
    setRunning(true)
    setStage('iterate')
    pushFeed('user', text)
    void iterateWithFetch(id, text)
  }

  async function iterateWithFetch(projectId: string, prompt: string) {
    const pendingId = `pending-${Date.now()}`
    setFeed((prev) => [...prev, { id: pendingId, role: 'assistant', content: '正在按你的意见改预览…' }])
    const replacePending = (content: string, role = 'assistant') => {
      setFeed((prev) => prev.map((m) => (m.id === pendingId ? { ...m, role, content } : m)))
    }
    let sawDone = false
    const applyFrame = (chunk: string) => {
      const lines = chunk.split('\n')
      let event = 'message'
      const dataLines: string[] = []
      for (const line of lines) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
      }
      const data = dataLines.join('\n')
      if (!data) return
      const payload = JSON.parse(data) as Record<string, unknown>
      if (event === 'log' || event === 'stage') {
        if (payload.message) pushFeed('log', String(payload.message))
        if (payload.stage) setStage(String(payload.stage))
      }
      if (event === 'code' && payload.html) {
        setHtml(String(payload.html))
        previewKey.current += 1
      }
      if (event === 'ship' && payload.data) {
        setReadiness(payload.data as Readiness)
      }
      if (event === 'done') {
        sawDone = true
        if (payload.html) {
          setHtml(String(payload.html))
          previewKey.current += 1
        }
        if (payload.readiness) setReadiness(payload.readiness as Readiness)
        if (payload.metrics) setMetrics(payload.metrics as RunMetrics)
        setStage('done')
        replacePending(String(payload.message || '已按你的意见更新预览。'))
      }
      if (event === 'error') {
        sawDone = true
        const message = String(payload.message || '迭代失败')
        setError(message)
        replacePending(`这次没改成：${message}`, 'system')
      }
    }
    const drain = (buffer: string, flush: boolean) => {
      const text = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
      const parts = text.split('\n\n')
      const rest = flush ? '' : parts.pop() || ''
      for (const chunk of parts) {
        if (!chunk.trim()) continue
        try {
          applyFrame(chunk)
        } catch (err) {
          setError(String((err as Error).message || err))
        }
      }
      return rest
    }
    try {
      const res = await fetch(`/api/projects/${projectId}/iterate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify({ prompt }),
      })
      if (!res.ok || !res.body) throw new Error(await res.text())
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        buffer = drain(buffer, false)
      }
      drain(buffer, true)
      const fresh = await api.project(projectId)
      setProject(fresh)
      if (fresh.html_code) {
        setHtml(fresh.html_code)
        previewKey.current += 1
      }
      if (fresh.readiness) setReadiness(fresh.readiness)
      if (fresh.metrics) setMetrics(fresh.metrics)
      if (!sawDone) {
        const last = [...fresh.messages].reverse().find((m) => m.role === 'assistant')
        replacePending(last?.content || '改完了，但浏览器没跟上。已按服务器结果刷新预览。')
        setStage('done')
      }
    } catch (e) {
      const message = String((e as Error).message || e)
      setError(message)
      replacePending(`这次没改成：${message}`, 'system')
    } finally {
      setRunning(false)
    }
  }

  async function onDelete() {
    if (!id || !confirm('确定删除这个项目？')) return
    await api.deleteProject(id)
    window.location.href = '/'
  }

  async function onRestore(versionId: string) {
    if (!id) return
    const p = await api.restoreVersion(id, versionId)
    setProject(p)
    setHtml(p.html_code || '')
    setReadiness(p.readiness || null)
    previewKey.current += 1
    pushFeed('system', '已回滚到历史版本')
    setTab('preview')
  }

  if (error && !project) {
    return (
      <div className="container" style={{ paddingTop: 40 }}>
        <p style={{ color: 'var(--danger)' }}>{error}</p>
        <Link to="/">返回首页</Link>
      </div>
    )
  }

  const shipScore = readiness?.score
  const stageMs = metrics?.stages_ms || {}

  return (
    <div className="workspace">
      <div className="workspace-nav">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <Link to="/" className="brand">
            <span className="brand-mark" />
            Forge
          </Link>
          <span style={{ color: 'var(--muted)' }}>/</span>
          <strong>{project?.title || '加载中…'}</strong>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {shipScore != null ? (
            <span className={`pill ${readiness?.shippable ? '' : 'warn'}`}>
              <Rocket size={12} /> 就绪 {shipScore}
            </span>
          ) : null}
          {metrics?.total_ms != null ? (
            <span className="pill">
              <Gauge size={12} /> {(metrics.total_ms / 1000).toFixed(1)}s · {metrics.mode || '—'}
            </span>
          ) : null}
          <span className={`pill ${running ? 'warn' : ''}`}>
            <span className="dot" />
            {running ? `执行中 · ${STAGE_LABEL[stage] || stage}` : STAGE_LABEL[stage] || stage}
          </span>
          <a className="btn btn-ghost" href={`/api/projects/${id}/export`}>
            <Download size={14} /> 导出
          </a>
          <button className="btn btn-danger" onClick={onDelete}>
            <Trash2 size={14} />
          </button>
        </div>
      </div>

      <div className="workspace-body">
        <aside className="panel">
          <div className="panel-head">
            <strong>构建过程</strong>
            {!running && project?.status !== 'ready' ? (
              <button className="btn btn-ghost" onClick={() => id && startGenerate(id)}>
                <RefreshCw size={14} /> 重跑
              </button>
            ) : null}
          </div>
          <div className="stages">
            {STAGE_ORDER.map((s) => (
              <div
                key={s}
                className={`stage ${stage === s ? 'active' : ''} ${doneStages.includes(s) ? 'done' : ''}`}
                title={stageMs[s] != null ? `${stageMs[s]} ms` : undefined}
              >
                {STAGE_LABEL[s]}
                {stageMs[s] != null ? <span className="stage-ms">{Math.round(stageMs[s] / 100) / 10}s</span> : null}
              </div>
            ))}
          </div>
          <div className="feed">
            {feed.map((m) => (
              <div key={m.id} className={`msg ${m.role}`}>
                <div>{m.content}</div>
              </div>
            ))}
            {running ? <div className="msg log">正在继续…</div> : null}
            <div ref={feedEnd} />
          </div>
          {!running && html ? (
            <div className="suggest-row">
              {['首页第一屏就要看到内容，不要只有背景', '加上可以加减的购物袋', '加一个提交后给出编号的表单'].map((tip) => (
                <button key={tip} className="chip" type="button" onClick={() => setIterateText(tip)}>
                  {tip}
                </button>
              ))}
            </div>
          ) : null}
          <div className="composer-mini">
            <input
              value={iterateText}
              onChange={(e) => setIterateText(e.target.value)}
              placeholder={html ? '输入修改意见，例如：加一个候补名单…' : '等待首次生成完成…'}
              disabled={!html || running}
              onKeyDown={(e) => {
                if (e.key === 'Enter') startIterate()
              }}
            />
            <button className="btn btn-primary" disabled={!html || running || !iterateText.trim()} onClick={startIterate}>
              <Send size={14} />
            </button>
          </div>
        </aside>

        <section className="panel panel-right">
          <div className="panel-head">
            <div className="tabs">
              <button className={`tab ${tab === 'preview' ? 'active' : ''}`} onClick={() => setTab('preview')}>
                <Eye size={14} /> 预览
              </button>
              <button className={`tab ${tab === 'code' ? 'active' : ''}`} onClick={() => setTab('code')}>
                <Code2 size={14} /> 代码
              </button>
              <button className={`tab ${tab === 'ship' ? 'active' : ''}`} onClick={() => setTab('ship')}>
                <Rocket size={14} /> 就绪
              </button>
              <button className={`tab ${tab === 'meta' ? 'active' : ''}`} onClick={() => setTab('meta')}>
                <Layers3 size={14} /> 方案
              </button>
              <button className={`tab ${tab === 'versions' ? 'active' : ''}`} onClick={() => setTab('versions')}>
                <History size={14} /> 版本
              </button>
            </div>
            {error ? <span style={{ color: 'var(--danger)', fontSize: 12 }}>{error}</span> : null}
          </div>

          {tab === 'preview' ? (
            html && /<body[\s>]/i.test(html) ? (
              <iframe className="preview-frame" title="preview" src={previewUrl} sandbox="allow-scripts allow-forms allow-modals allow-same-origin" />
            ) : html ? (
              <div className="empty preview-wait">
                <strong>这版页面不完整</strong>
                <p>样式写到一半就断了，所以只剩一块背景。在左侧再发一次修改意见，会按更短的结构重做。</p>
              </div>
            ) : (
              <div className="empty preview-wait">
                {running ? (
                  <>
                    <strong>正在写页面</strong>
                    <p>现在是{STAGE_LABEL[stage] || stage}。写完后这里会出现能点的预览，大约一分钟。</p>
                  </>
                ) : (
                  '生成完成后将在这里即时预览'
                )}
              </div>
            )
          ) : null}

          {tab === 'code' ? <pre className="code-view mono">{html || '// 等待生成…'}</pre> : null}

          {tab === 'ship' ? (
            <div className="meta-box ship-box">
              {!readiness ? (
                <div className="empty">流水线完成后将显示上线就绪分与缺口清单</div>
              ) : (
                <>
                  <div className="ship-hero">
                    <div>
                      <div className="ship-score">{readiness.score ?? '—'}</div>
                      <div className="meta">{readiness.verdict || (readiness.shippable ? '可演示上线切片' : '待补齐')}</div>
                    </div>
                    <div className="ship-cats">
                      {Object.entries(readiness.category_scores || {}).map(([k, v]) => (
                        <div key={k} className="ship-cat">
                          <span>{k}</span>
                          <strong>{v}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                  {metrics ? (
                    <div className="ship-metrics">
                      <span>模式 {metrics.mode || '—'}</span>
                      <span>总耗时 {metrics.total_ms != null ? `${(metrics.total_ms / 1000).toFixed(2)}s` : '—'}</span>
                      {Object.entries(metrics.stages_ms || {}).map(([k, v]) => (
                        <span key={k}>
                          {STAGE_LABEL[k] || k} {(v / 1000).toFixed(2)}s
                        </span>
                      ))}
                    </div>
                  ) : null}
                  <h3>检查项</h3>
                  <div className="check-list">
                    {(readiness.checks || []).map((c) => (
                      <div key={c.id} className={`check-row ${c.pass ? 'ok' : 'bad'}`}>
                        <strong>{c.pass ? 'PASS' : 'GAP'}</strong>
                        <div>
                          <div>{c.label}</div>
                          {!c.pass && c.fix ? <div className="meta">{c.fix}</div> : null}
                        </div>
                      </div>
                    ))}
                  </div>
                  {(readiness.recommendations || []).length ? (
                    <>
                      <h3>优先建议</h3>
                      <ul>
                        {readiness.recommendations!.map((r) => (
                          <li key={r}>{r}</li>
                        ))}
                      </ul>
                    </>
                  ) : null}
                  {(readiness.fixes_applied || []).length ? (
                    <>
                      <h3>本轮自动修补</h3>
                      <ul>
                        {readiness.fixes_applied!.map((r) => (
                          <li key={r}>{r}</li>
                        ))}
                      </ul>
                    </>
                  ) : null}
                </>
              )}
            </div>
          ) : null}

          {tab === 'meta' ? (
            <div className="meta-box">
              <h3>需求分析</h3>
              <pre className="mono">{JSON.stringify(project?.analysis || {}, null, 2)}</pre>
              <h3>架构设计</h3>
              <pre className="mono">{JSON.stringify(project?.architecture || {}, null, 2)}</pre>
              <h3>审查备注</h3>
              <pre className="mono">
                {typeof project?.review_notes === 'string'
                  ? project.review_notes
                  : JSON.stringify(project?.review_notes || {}, null, 2)}
              </pre>
            </div>
          ) : null}

          {tab === 'versions' ? (
            <div className="meta-box">
              {(project?.versions || []).length === 0 ? (
                <div className="empty">暂无版本快照</div>
              ) : (
                <div className="project-list">
                  {project?.versions.map((v) => (
                    <div key={v.id} className="project-row">
                      <div>
                        <strong>{v.label}</strong>
                        <div style={{ color: 'var(--muted)', fontSize: 12 }}>{v.created_at}</div>
                      </div>
                      <button className="btn btn-ghost" onClick={() => onRestore(v.id)}>
                        回滚
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : null}
        </section>
      </div>
    </div>
  )
}
