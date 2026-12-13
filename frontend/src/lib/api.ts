export type Template = {
  id: string
  name: string
  blurb: string
  prompt: string
  accent: string
}

export type ProjectSummary = {
  id: string
  title: string
  prompt: string
  status: string
  stage: string
  template_id?: string | null
  created_at: string
  updated_at: string
  has_preview: number
}

export type Readiness = {
  score?: number
  shippable?: boolean
  verdict?: string
  checks?: Array<{
    id: string
    label: string
    pass: boolean
    weight?: number
    category?: string
    fix?: string
  }>
  gaps?: Array<{ id: string; label: string; fix?: string }>
  category_scores?: Record<string, number>
  recommendations?: string[]
  fixes_applied?: string[]
}

export type RunMetrics = {
  mode?: string
  total_ms?: number
  stages_ms?: Record<string, number>
  ship_score?: number
  shippable?: boolean
}

export type Project = ProjectSummary & {
  analysis?: Record<string, unknown> | null
  architecture?: Record<string, unknown> | null
  html_code?: string | null
  review_notes?: string | Record<string, unknown> | null
  readiness?: Readiness | null
  metrics?: RunMetrics | null
  error?: string | null
  messages: Array<{
    id: string
    role: string
    content: string
    meta?: Record<string, unknown> | null
    created_at: string
  }>
  versions: Array<{ id: string; label: string; created_at: string }>
}

export type Health = {
  ok: boolean
  llm_ready: boolean
  model?: string | null
  mode: string
  probe?: string | null
  configured?: boolean
}

export type PlatformMetrics = {
  projects: number
  runs: number
  success_rate: number | null
  avg_total_ms: number | null
  avg_ship_score: number | null
  modes: Record<string, number>
  recent: Array<{
    id: string
    project_id: string
    kind: string
    status: string
    mode?: string | null
    total_ms?: number | null
    ship_score?: number | null
    shippable?: number | null
    created_at: string
  }>
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/api/health'),
  metrics: () => request<PlatformMetrics>('/api/metrics'),
  templates: () => request<Template[]>('/api/templates'),
  projects: () => request<ProjectSummary[]>('/api/projects'),
  project: (id: string) => request<Project>(`/api/projects/${id}`),
  createProject: (body: { prompt: string; title?: string; template_id?: string }) =>
    request<Project>('/api/projects', { method: 'POST', body: JSON.stringify(body) }),
  deleteProject: (id: string) => request<{ ok: boolean }>(`/api/projects/${id}`, { method: 'DELETE' }),
  restoreVersion: (projectId: string, versionId: string) =>
    request<Project>(`/api/projects/${projectId}/versions/${versionId}/restore`, { method: 'POST' }),
}

export function listenSSE(
  url: string,
  handlers: {
    onEvent: (event: string, data: Record<string, unknown>) => void
    onError?: (err: Error) => void
    onDone?: () => void
  },
) {
  const es = new EventSource(url)
  const bind = (name: string) => {
    es.addEventListener(name, (ev) => {
      try {
        const data = JSON.parse((ev as MessageEvent).data)
        handlers.onEvent(name, data)
        if (name === 'done' || name === 'error') {
          es.close()
          handlers.onDone?.()
        }
      } catch (err) {
        handlers.onError?.(err as Error)
      }
    })
  }
  ;['stage', 'log', 'analysis', 'architecture', 'code', 'review', 'ship', 'done', 'error', 'message'].forEach(
    bind,
  )
  es.onerror = () => {
    // EventSource retries; close when backend finished or failed hard
  }
  return () => es.close()
}
