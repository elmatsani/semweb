import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, SESSION_EXPIRED, type AuthStatus } from './api/client'
import type { Analysis, AnalysisSettings, Dataset, ModelSpec, ReportInfo, ProjectState } from './api/types'
import { emptyReportInfo, reportInfoFrom } from './features/report/reportInfo'
import { AnalysisStep } from './features/analysis/AnalysisStep'
import { DataStep } from './features/data/DataStep'
import { ModelStep } from './features/model/ModelStep'
import type { Layout } from './features/model/diagram/layout'
import { emptySpec } from './features/model/syntax'
import { AuthScreens } from './features/auth/AuthScreens'
import { ProfileView } from './features/account/ProfileView'
import { AdminView } from './features/admin/AdminView'
import { UserMenu, type MenuAction } from './features/account/UserMenu'
import { ProjectBar, type SaveStatus } from './features/project/ProjectBar'
import { Messages } from './components/Messages'
import { Logo } from './components/brand/Logo'
import { ResultsView } from './features/results/ResultsView'
import { language, LANGUAGES, setLanguage, t, type Language } from './i18n'

type Health = { status: string; engine_version: string }

const defaultSettings: AnalysisSettings = { weighting: 'path', missing: 'mean', missing_value: null, consistent: false }
// Proyek terakhir disimpan per pengguna agar tidak tertukar saat berganti akun.
let LAST_PROJECT = 'semweb:last-project'
const RESET_PATH = '/reset-password'

function initialResetToken(): string | null {
  return window.location.pathname === RESET_PATH ? new URLSearchParams(window.location.search).get('token') : null
}

type View = 'work' | 'profile' | 'admin'

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  // Mengganti bahasa cukup memicu render ulang; teks dibaca lewat t() saat render.
  const [lang, setLang] = useState<Language>(language())
  const [offline, setOffline] = useState(false)
  const [dataset, setDataset] = useState<Dataset | null>(null)
  const [spec, setSpec] = useState<ModelSpec>(emptySpec)
  const [valid, setValid] = useState(false)
  const [layout, setLayout] = useState<Layout>({})
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [auth, setAuth] = useState<AuthStatus | null>(null)
  const [resetToken, setResetToken] = useState<string | null>(initialResetToken)
  const [view, setView] = useState<View>('work')
  const [settings, setSettings] = useState<AnalysisSettings>(defaultSettings)
  const [boot, setBoot] = useState({ nBoot: 500, seed: 1 })
  const [reportInfo, setReportInfo] = useState<ReportInfo>(emptyReportInfo)
  const [project, setProject] = useState<{ id: string; name: string } | null>(null)
  const [saveStatus, setSaveStatus] = useState<SaveStatus>('idle')
  const [projectWarnings, setProjectWarnings] = useState<string[]>([])
  // Isi terakhir yang tersimpan di server, agar simpan otomatis hanya berjalan bila ada perubahan.
  const lastSaved = useRef('')

  const snapshot = useMemo(
    (): ProjectState => ({
      dataset_id: dataset?.id ?? null,
      analysis_id: analysis?.id ?? null,
      spec,
      layout,
      settings,
      n_boot: boot.nBoot,
      seed: boot.seed,
      report_info: reportInfo,
    }),
    [dataset, analysis, spec, layout, settings, boot, reportInfo],
  )

  // Simpan otomatis (jeda 1 detik setelah perubahan terakhir).
  useEffect(() => {
    if (!project) return
    const body = JSON.stringify(snapshot)
    if (body === lastSaved.current) return
    const timer = setTimeout(() => {
      setSaveStatus('saving')
      api
        .updateProject(project.id, { state: snapshot })
        .then(() => {
          lastSaved.current = body
          setSaveStatus('saved')
        })
        .catch(() => setSaveStatus('error'))
    }, 1000)
    return () => clearTimeout(timer)
  }, [project, snapshot])

  const openProject = useCallback(async (id: string) => {
    const p = await api.getProject(id)
    const st = p.state
    const warnings: string[] = []
    let ds: Dataset | null = null
    if (st.dataset_id) ds = await api.getDataset(st.dataset_id).catch(() => null)
    if (!ds && p.dataset === null && (st.spec?.constructs.length ?? 0) > 0) warnings.push(t('project.datasetMissing'))
    const an = ds && st.analysis_id ? await api.getAnalysis(st.analysis_id).catch(() => null) : null
    const next: ProjectState = {
      dataset_id: ds?.id ?? null,
      analysis_id: an?.id ?? null,
      spec: st.spec ?? emptySpec,
      layout: (st.layout as Layout | undefined) ?? {},
      settings: { ...defaultSettings, ...st.settings },
      n_boot: st.n_boot ?? 500,
      seed: st.seed ?? 1,
      report_info: reportInfoFrom(st),
    }
    lastSaved.current = JSON.stringify(next)
    setDataset(ds)
    setAnalysis(an)
    setSpec(next.spec)
    setValid(false)
    setLayout(next.layout as Layout)
    setSettings(next.settings)
    setBoot({ nBoot: next.n_boot, seed: next.seed })
    setReportInfo(next.report_info ?? emptyReportInfo)
    setProject({ id: p.id, name: p.name })
    setSaveStatus('idle')
    setProjectWarnings(warnings)
    localStorage.setItem(LAST_PROJECT, p.id)
  }, [])

  async function createProject(name: string) {
    const p = await api.createProject(name, snapshot)
    lastSaved.current = JSON.stringify(snapshot)
    setProject({ id: p.id, name: p.name })
    setSaveStatus('saved')
    localStorage.setItem(LAST_PROJECT, p.id)
  }

  async function renameProject(name: string) {
    if (!project) return
    const p = await api.updateProject(project.id, { name })
    setProject({ id: p.id, name: p.name })
  }

  function newProject() {
    setProject(null)
    setDataset(null)
    setAnalysis(null)
    setSpec(emptySpec)
    setValid(false)
    setLayout({})
    setSettings(defaultSettings)
    setBoot({ nBoot: 500, seed: 1 })
    setReportInfo(emptyReportInfo)
    setSaveStatus('idle')
    setProjectWarnings([])
    localStorage.removeItem(LAST_PROJECT)
  }

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? (r.json() as Promise<Health>) : Promise.reject(r.status)))
      .then(setHealth)
      .catch(() => setOffline(true))
    api
      .authStatus()
      .then(setAuth)
      .catch(() => undefined)
    const expired = () => setAuth((a) => (a ? { ...a, authenticated: false, user: null } : a))
    window.addEventListener(SESSION_EXPIRED, expired)
    return () => window.removeEventListener(SESSION_EXPIRED, expired)
  }, [])

  // Buka lagi proyek terakhir (mis. setelah halaman dimuat ulang), sekali setelah boleh masuk.
  const restored = useRef(false)
  useEffect(() => {
    if (!auth?.user || restored.current) return
    restored.current = true
    LAST_PROJECT = `semweb:last-project:${auth.user.id}`
    const last = localStorage.getItem(LAST_PROJECT)
    if (last) openProject(last).catch(() => localStorage.removeItem(LAST_PROJECT))
  }, [auth, openProject])

  const onValidity = useCallback((v: boolean) => setValid(v), [])

  function changeDataset(d: Dataset | null) {
    setDataset(d)
    setAnalysis(null)
  }

  async function logout() {
    setAuth(await api.logout())
    newProject()
    restored.current = false
    setView('work')
  }

  function signedIn(next: AuthStatus) {
    // Pengguna lain bisa masuk di browser yang sama: mulai dari ruang kerja kosong.
    if (next.user?.id !== auth?.user?.id) {
      newProject()
      restored.current = false
    }
    setView('work')
    setAuth(next)
  }

  function menuAction(a: MenuAction) {
    if (a === 'logout') void logout()
    else setView(a)
  }

  if (!auth) {
    return (
      <div className="splash" aria-busy="true">
        <Logo height={48} />
        {offline && <p className="msg msg-error">{t('status.error')}</p>}
      </div>
    )
  }

  if (!auth.user || resetToken) {
    return (
      <AuthScreens
        status={auth}
        onAuth={signedIn}
        resetToken={resetToken}
        onResetDone={() => {
          window.history.replaceState(null, '', '/')
          setResetToken(null)
        }}
      />
    )
  }
  const user = auth.user

  const columns =
    dataset?.profile.filter((c) => c.type === 'numerik' && c.valid_name).map((c) => c.name) ?? []

  const steps = [
    { id: 'step-data', label: t('nav.step.data'), done: Boolean(dataset) },
    { id: 'step-model', label: t('nav.step.model'), done: valid },
    { id: 'step-run', label: t('nav.step.run'), done: Boolean(analysis) },
    { id: 'step-results', label: t('nav.step.results'), done: Boolean(analysis), disabled: !analysis },
  ]

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-inner">
          <a className="brand" href="/" aria-label="SEMWEB">
            <Logo height={40} />
          </a>
          <nav className={view === 'work' ? 'stepper' : 'stepper invisible'} aria-label={t('nav.workflow')}>
            {steps.map((s, i) => (
              <a
                key={s.id}
                href={`#${s.id}`}
                className={`stepper-item${s.done ? ' done' : ''}${s.disabled ? ' disabled' : ''}`}
                aria-disabled={s.disabled}
                onClick={(e) => {
                  e.preventDefault()
                  if (!s.disabled) document.getElementById(s.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                }}
              >
                <span className="stepper-dot">{s.done ? '✓' : i + 1}</span>
                <span className="stepper-label">{s.label}</span>
              </a>
            ))}
          </nav>
          <div className="topbar-tools">
            <label className="lang-switch">
              <span className="sr-only">{t('lang.label')}</span>
              <select
                value={lang}
                onChange={(e) => {
                  const next = e.target.value as Language
                  setLanguage(next)
                  setLang(next)
                }}
              >
                {LANGUAGES.map((l) => (
                  <option key={l} value={l}>
                    {l === 'id' ? 'ID · Bahasa Indonesia' : 'EN · English'}
                  </option>
                ))}
              </select>
            </label>
            <UserMenu user={user} onAction={menuAction} />
          </div>
        </div>
      </header>
      <main className="app">
        {offline && <p className="msg msg-error">{t('status.error')}</p>}
        {view === 'profile' && (
          <ProfileView
            user={user}
            onUser={(u) => setAuth({ ...auth, user: u })}
            onBack={() => setView('work')}
          />
        )}
        {view === 'admin' && user.role === 'admin' && <AdminView me={user} onBack={() => setView('work')} />}
        {/* Ruang kerja tetap terpasang saat membuka profil agar isian tidak hilang. */}
        <div hidden={view !== 'work'}>
          <ProjectBar
            project={project}
            status={saveStatus}
            onCreate={createProject}
            onRename={renameProject}
            onOpen={openProject}
            onNew={newProject}
            onDeleted={(id) => {
              if (project?.id === id) newProject()
            }}
          />
          <Messages kind="warning" items={projectWarnings} />
          <DataStep dataset={dataset} onChange={changeDataset} info={reportInfo} onInfo={setReportInfo} />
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
            settings={settings}
            onSettings={setSettings}
            nBoot={boot.nBoot}
            seed={boot.seed}
            onBoot={(nBoot, seed) => setBoot({ nBoot, seed })}
          />
          {analysis && (
            <ResultsView
              analysis={analysis}
              layout={layout}
              onLayout={setLayout}
              onAnalysis={setAnalysis}
              reportInfo={reportInfo}
              onReportInfo={setReportInfo}
            />
          )}
        </div>
      </main>
      <footer className="site-footer">
        <span>© SEMWEB · {t('app.tagline')}</span>
        <span>
          {t('footer.note')}
          {health && ` · ${t('status.engine', { version: health.engine_version })}`}
          {` · ${t('status.build', { date: __BUILD_DATE__ })}`}
        </span>
      </footer>
    </div>
  )
}
