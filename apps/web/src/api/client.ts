import { hasKey, t } from '../i18n'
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
  ReportInfo,
  ReportTemplate,
  SectionDraft,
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

export type User = {
  id: string
  email: string
  name: string
  institution: string | null
  role: 'admin' | 'user'
  active: boolean
  created_at: string
  last_login_at: string | null
}

export type AuthStatus = {
  authenticated: boolean
  user: User | null
  /** Belum ada pengguna sama sekali: pendaftar pertama menjadi admin. */
  setup_required: boolean
  registration: 'open' | 'approval' | 'closed'
  email_enabled: boolean
  pending_approval?: boolean
}

export type AdminUser = User & { projects: number }
export type AdminSummary = {
  users: number
  active: number
  inactive: number
  admins: number
  projects: number
  registration: AuthStatus['registration']
  email_enabled: boolean
}

export type Registration = { name: string; email: string; password: string; institution?: string }

/** Pesan galat dari server diterjemahkan lewat kodenya bila ada di katalog (err.<kode>). */
function translate(code: string | undefined, messages: string[]): string[] {
  return code && hasKey(`err.${code}`) ? [t(`err.${code}`)] : messages
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new ApiError(0, [t('status.network')])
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
    throw new ApiError(res.status, translate(body?.error?.code, messages))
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
  login(email: string, password: string): Promise<AuthStatus> {
    return request('/api/auth/login', json({ email, password }))
  },
  register(body: Registration): Promise<AuthStatus> {
    return request('/api/auth/register', json(body))
  },
  logout(): Promise<AuthStatus> {
    return request('/api/auth/logout', { method: 'POST' })
  },
  forgotPassword(email: string): Promise<{ ok: boolean; email_enabled: boolean }> {
    return request('/api/auth/forgot', json({ email }))
  },
  resetPassword(token: string, password: string): Promise<AuthStatus> {
    return request('/api/auth/reset', json({ token, password }))
  },
  updateProfile(body: { name?: string; institution?: string }): Promise<User> {
    return request('/api/auth/me', { ...json(body), method: 'PUT' })
  },
  changePassword(current_password: string, new_password: string): Promise<User> {
    return request('/api/auth/password', json({ current_password, new_password }))
  },
  adminSummary(): Promise<AdminSummary> {
    return request('/api/admin/summary')
  },
  adminUsers(): Promise<AdminUser[]> {
    return request('/api/admin/users')
  },
  adminCreateUser(body: Registration & { role: User['role'] }): Promise<AdminUser> {
    return request('/api/admin/users', json(body))
  },
  adminUpdateUser(
    id: string,
    body: Partial<Pick<User, 'name' | 'institution' | 'role' | 'active'>>,
  ): Promise<AdminUser> {
    return request(`/api/admin/users/${id}`, { ...json(body), method: 'PATCH' })
  },
  adminResetLink(id: string): Promise<{ link: string; emailed: boolean; expires_minutes: number }> {
    return request(`/api/admin/users/${id}/reset-link`, { method: 'POST' })
  },
  adminDeleteUser(id: string): Promise<void> {
    return request(`/api/admin/users/${id}`, { method: 'DELETE' })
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
  downloadReport(analysisId: string, format: 'docx' | 'pdf', layout: unknown): Promise<void> {
    return download(`/api/analyses/${analysisId}/report.${format}`, { layout }, `laporan-semweb.${format}`)
  },
  /** Unduh Laporan Lengkap (tabel otomatis + teks analisis AI/pengguna). */
  downloadFullReport(analysisId: string, format: 'docx' | 'pdf', layout: unknown, info: ReportInfo): Promise<void> {
    return download(`/api/analyses/${analysisId}/full-report.${format}`, { layout, info }, `laporan-lengkap.${format}`)
  },
  draftSection(analysisId: string, section: string, instruction: string, info: ReportInfo): Promise<SectionDraft> {
    return request(`/api/analyses/${analysisId}/full-report/draft`, json({ section, instruction, info }))
  },
  /** Bagian laporan yang berlaku untuk analisis ini, dan apakah AI aktif di server. */
  reportSections(analysisId: string): Promise<ReportTemplate> {
    return request(`/api/analyses/${analysisId}/full-report/sections`)
  },
  reportTemplate(): Promise<ReportTemplate> {
    return request('/api/models/report-template')
  },
}

async function download(url: string, payload: unknown, fallback: string): Promise<void> {
  let res: Response
  try {
    res = await fetch(url, json(payload))
  } catch {
    throw new ApiError(0, [t('status.network')])
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    if (res.status === 401 && body?.error?.code === 'perlu_login') {
      window.dispatchEvent(new Event(SESSION_EXPIRED))
    }
    throw new ApiError(res.status, body?.error?.messages ?? [`Permintaan gagal (kode ${res.status}).`])
  }
  const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? fallback
  const href = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = href
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(href), 10_000)
}
