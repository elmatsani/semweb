import type { Analysis, AnalysisSettings, Dataset, Matrix, ModelSpec, Validation } from './types'

export class ApiError extends Error {
  messages: string[]
  status: number
  constructor(status: number, messages: string[]) {
    super(messages.join('; '))
    this.status = status
    this.messages = messages
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new ApiError(0, ['Tidak bisa terhubung ke server.'])
  }
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => null)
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
  exportUrl(analysisId: string): string {
    return `/api/analyses/${analysisId}/export.xlsx`
  },
}
