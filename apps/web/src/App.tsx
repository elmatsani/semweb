import { useCallback, useEffect, useState } from 'react'
import { api, SESSION_EXPIRED, type AuthStatus } from './api/client'
import type { Analysis, Dataset, ModelSpec } from './api/types'
import { AnalysisStep } from './features/analysis/AnalysisStep'
import { DataStep } from './features/data/DataStep'
import { ModelStep } from './features/model/ModelStep'
import type { Layout } from './features/model/diagram/layout'
import { emptySpec } from './features/model/syntax'
import { LoginView } from './features/auth/LoginView'
import { ResultsView } from './features/results/ResultsView'
import { t } from './i18n'

type Health = { status: string; engine_version: string }

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [offline, setOffline] = useState(false)
  const [dataset, setDataset] = useState<Dataset | null>(null)
  const [spec, setSpec] = useState<ModelSpec>(emptySpec)
  const [valid, setValid] = useState(false)
  const [layout, setLayout] = useState<Layout>({})
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [auth, setAuth] = useState<AuthStatus | null>(null)

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? (r.json() as Promise<Health>) : Promise.reject(r.status)))
      .then(setHealth)
      .catch(() => setOffline(true))
    api
      .authStatus()
      .then(setAuth)
      .catch(() => undefined)
    const expired = () => setAuth({ required: true, authenticated: false })
    window.addEventListener(SESSION_EXPIRED, expired)
    return () => window.removeEventListener(SESSION_EXPIRED, expired)
  }, [])

  const onValidity = useCallback((v: boolean) => setValid(v), [])

  function changeDataset(d: Dataset | null) {
    setDataset(d)
    setAnalysis(null)
  }

  async function logout() {
    setAuth(await api.logout())
    setDataset(null)
    setAnalysis(null)
  }

  if (auth?.required && !auth.authenticated) {
    return <LoginView onLogin={setAuth} />
  }

  const columns =
    dataset?.profile.filter((c) => c.type === 'numerik' && c.valid_name).map((c) => c.name) ?? []

  return (
    <main className="app">
      <header>
        <h1>{t('app.title')}</h1>
        <p className="tagline">{t('app.tagline')}</p>
        {auth?.required && (
          <button className="link logout" onClick={() => void logout()}>
            {t('auth.logout')}
          </button>
        )}
        {offline && <p className="msg msg-error">{t('status.error')}</p>}
      </header>
      <DataStep dataset={dataset} onChange={changeDataset} />
      <ModelStep
        columns={columns}
        datasetId={dataset?.id ?? null}
        spec={spec}
        onChange={(s) => {
          setSpec(s)
          setValid(false)
        }}
        onValidity={onValidity}
        layout={layout}
        onLayout={setLayout}
      />
      <AnalysisStep
        datasetId={dataset?.id ?? null}
        spec={spec}
        ready={Boolean(dataset) && valid}
        onResult={setAnalysis}
      />
      {analysis && <ResultsView analysis={analysis} layout={layout} onLayout={setLayout} />}
      <footer>
        {t('footer.note')}
        {health && ` · ${t('status.engine', { version: health.engine_version })}`}
        {` · ${t('status.build', { date: __BUILD_DATE__ })}`}
      </footer>
    </main>
  )
}
