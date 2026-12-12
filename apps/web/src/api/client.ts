import type {
  Analysis,
  AnalysisSettings,
  Dataset,
  GroupColumn,
  IPMAOptions,
  Job,
  MGAOptions,
  Matrix,
  ModelSpec,
  PredictOptions,
  Project,
  ProjectState,
  ProjectSummary,
  Validation,
} from './types'

export class ApiError extends Error {
  messages: string[]
  status: number
  constructor(status: number, messages: string[]) {
    super(messages.join('; '))
    this.status = status
    this.messages = messages
  }
}

/** Dikirim saat sesi login habis, agar aplikasi menampilkan halaman masuk. */
export const SESSION_EXPIRED = 'semweb:session-expired'

export type AuthStatus = { required: boolean; authenticated: boolean }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new ApiError(0, ['Tidak bisa terhubung ke server.'])
  }
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => null)
  if (res.status === 401 && body?.error?.code === 'perlu_login') {
    window.dispatchEvent(new Event(SESSION_EXPIRED))
  }
  if (!res.ok) {
    const messages: string[] =
      body?.error?.messages ??
      (Array.isArray(body?.detail)
        ? body.detail.map((d: { msg: string }) => d.msg)
        : [`Permintaan gagal (kode ${res.status}).`])
    throw new ApiError(res.status, messages)
  }
  return body as T
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  authStatus(): Promise<AuthStatus> {
    return request('/api/auth/status')
  },
  login(password: string): Promise<AuthStatus> {
    return request('/api/auth/login', json({ password }))
  },
  logout(): Promise<AuthStatus> {
    return request('/api/auth/logout', { method: 'POST' })
  },
  uploadDataset(file: File): Promise<Dataset> {
    const form = new FormData()
    form.append('file', file)
    return request('/api/datasets', { method: 'POST', body: form })
  },
  deleteDataset(id: string): Promise<void> {
    return request(`/api/datasets/${id}`, { method: 'DELETE' })
  },
  describe(id: string): Promise<Matrix> {
    return request(`/api/datasets/${id}/describe`)
  },
  parseSyntax(syntax: string): Promise<{ spec: ModelSpec; syntax: string }> {
    return request('/api/models/parse', json({ syntax }))
  },
  validate(spec: ModelSpec, datasetId?: string): Promise<Validation> {
    return request('/api/models/validate', json({ model: { spec }, dataset_id: datasetId }))
  },
  runPLS(datasetId: string, spec: ModelSpec, settings: AnalysisSettings): Promise<Analysis> {
    return request('/api/analyses/pls', json({ dataset_id: datasetId, model: { spec }, settings }))
  },
  runBootstrap(
    datasetId: string,
    spec: ModelSpec,
    settings: AnalysisSettings,
    nBoot: number,
    seed: number,
  ): Promise<Analysis> {
    return request(
      '/api/analyses/bootstrap',
      json({ dataset_id: datasetId, model: { spec }, settings, n_boot: nBoot, seed }),
    )
  },
  startBootstrap(
    datasetId: string,
    spec: ModelSpec,
    settings: AnalysisSettings,
    nBoot: number,
    seed: number,
  ): Promise<Job> {
    return request('/api/jobs/bootstrap', json({ dataset_id: datasetId, model: { spec }, settings, n_boot: nBoot, seed }))
  },
  getJob(id: string): Promise<Job> {
    return request(`/api/jobs/${id}`)
  },
  cancelJob(id: string): Promise<Job> {
    return request(`/api/jobs/${id}/cancel`, { method: 'POST' })
  },
  getDataset(id: string): Promise<Dataset> {
    return request(`/api/datasets/${id}`)
  },
  runPredict(id: string, opts: PredictOptions): Promise<Analysis> {
    return request(`/api/analyses/${id}/predict`, json(opts))
  },
  runIPMA(id: string, opts: IPMAOptions): Promise<Analysis> {
    return request(`/api/analyses/${id}/ipma`, json(opts))
  },
  groupColumns(datasetId: string): Promise<GroupColumn[]> {
    return request(`/api/datasets/${datasetId}/groups`)
  },
  startMGA(analysisId: string, opts: MGAOptions): Promise<Job> {
    return request('/api/jobs/mga', json({ analysis_id: analysisId, ...opts }))
  },
  getAnalysis(id: string): Promise<Analysis> {
    return request(`/api/analyses/${id}`)
  },
  listProjects(): Promise<ProjectSummary[]> {
    return request('/api/projects')
  },
  getProject(id: string): Promise<Project> {
    return request(`/api/projects/${id}`)
  },
  createProject(name: string, state: ProjectState): Promise<Project> {
    return request('/api/projects', json({ name, state }))
  },
  updateProject(id: string, body: { name?: string; state?: ProjectState }): Promise<Project> {
    return request(`/api/projects/${id}`, { ...json(body), method: 'PUT' })
  },
  deleteProject(id: string): Promise<void> {
    return request(`/api/projects/${id}`, { method: 'DELETE' })
  },
  exportUrl(analysisId: string): string {
    return `/api/analyses/${analysisId}/export.xlsx`
  },
  /** Unduh laporan; tata letak diagram dari layar ikut dikirim agar gambarnya sama. */
  async downloadReport(analysisId: string, format: 'docx' | 'pdf', layout: unknown): Promise<void> {
    let res: Response
    try {
      res = await fetch(`/api/analyses/${analysisId}/report.${format}`, json({ layout }))
    } catch {
      throw new ApiError(0, ['Tidak bisa terhubung ke server.'])
    }
    if (!res.ok) {
      const body = await res.json().catch(() => null)
      if (res.status === 401 && body?.error?.code === 'perlu_login') {
        window.dispatchEvent(new Event(SESSION_EXPIRED))
      }
      throw new ApiError(res.status, body?.error?.messages ?? [`Permintaan gagal (kode ${res.status}).`])
    }
    const name =
      /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ??
      `laporan-semweb.${format}`
    const url = URL.createObjectURL(await res.blob())
    const a = document.createElement('a')
    a.href = url
    a.download = name
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 10_000)
  },
}
