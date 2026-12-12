import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Analysis, AnalysisSettings, Job, ModelSpec } from '../../api/types'
import { Messages } from '../../components/Messages'
import { StepHeading } from '../../components/StepHeading'
import { t } from '../../i18n'

type Props = {
  datasetId: string | null
  spec: ModelSpec
  ready: boolean
  onResult: (a: Analysis) => void
  settings: AnalysisSettings
  onSettings: (s: AnalysisSettings) => void
  nBoot: number
  seed: number
  onBoot: (nBoot: number, seed: number) => void
}

export function AnalysisStep({ datasetId, spec, ready, onResult, settings, onSettings: setSettings, nBoot, seed, onBoot }: Props) {
  const [busy, setBusy] = useState<null | 'pls' | 'boot'>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [notice, setNotice] = useState<string[]>([])
  const [job, setJob] = useState<Job | null>(null)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  /** Pantau pekerjaan antrean sampai selesai, lalu ambil hasilnya. */
  async function follow(first: Job): Promise<Analysis | null> {
    let j = first
    while (alive.current && (j.status === 'queued' || j.status === 'running')) {
      setJob(j)
      await new Promise((r) => setTimeout(r, 1000))
      j = await api.getJob(j.id)
    }
    setJob(null)
    if (j.status === 'done' && j.analysis_id) return api.getAnalysis(j.analysis_id)
    if (j.status === 'cancelled') setNotice([t('run.cancelled')])
    if (j.status === 'failed') setErrors([j.error ?? t('run.failed')])
    return null
  }

  async function run(kind: 'pls' | 'boot') {
    if (!datasetId) return
    setBusy(kind)
    setErrors([])
    setNotice([])
    try {
      const a =
        kind === 'pls'
          ? await api.runPLS(datasetId, spec, settings)
          : await follow(await api.startBootstrap(datasetId, spec, settings, nBoot, seed))
      if (a) onResult(a)
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setJob(null)
      setBusy(null)
    }
  }

  async function cancel() {
    if (!job) return
    setJob(await api.cancelJob(job.id).catch(() => job))
  }

  const pct = job && job.total ? Math.round((100 * job.done) / job.total) : 0

  return (
    <section className="card step" id="step-run">
      <StepHeading n={3} title={t('run.title')} hint={t('run.stepHint')} />
      <div className="form-grid">
        <label>
          {t('run.weighting')}
          <select
            value={settings.weighting}
            onChange={(e) => setSettings({ ...settings, weighting: e.target.value as AnalysisSettings['weighting'] })}
          >
            <option value="path">{t('run.weighting.path')}</option>
            <option value="factor">{t('run.weighting.factor')}</option>
            <option value="centroid">{t('run.weighting.centroid')}</option>
          </select>
        </label>
        <label>
          {t('run.missing')}
          <select
            value={settings.missing}
            onChange={(e) => setSettings({ ...settings, missing: e.target.value as AnalysisSettings['missing'] })}
          >
            <option value="mean">{t('run.missing.mean')}</option>
            <option value="casewise">{t('run.missing.casewise')}</option>
          </select>
        </label>
        <label>
          {t('run.missingCode')}
          <input
            type="number"
            placeholder={t('run.missingCode.placeholder')}
            value={settings.missing_value ?? ''}
            onChange={(e) =>
              setSettings({ ...settings, missing_value: e.target.value === '' ? null : Number(e.target.value) })
            }
          />
        </label>
      </div>
      <label className="check">
        <input
          type="checkbox"
          checked={settings.consistent ?? false}
          onChange={(e) => setSettings({ ...settings, consistent: e.target.checked })}
        />
        <span>
          <strong>{t('run.consistent')}</strong> <span className="hint">{t('run.consistentHint')}</span>
        </span>
      </label>
      <div className="row">
        <button className="primary" disabled={!ready || busy !== null} onClick={() => void run('pls')}>
          {busy === 'pls' ? t('run.running') : t('run.pls')}
        </button>
      </div>

      <h3>{t('run.bootstrap')}</h3>
      <div className="form-grid">
        <label>
          {t('run.nBoot')}
          <input type="number" min={10} max={2000} value={nBoot} onChange={(e) => onBoot(Number(e.target.value), seed)} />
        </label>
        <label>
          {t('run.seed')}
          <input type="number" min={0} value={seed} onChange={(e) => onBoot(nBoot, Number(e.target.value))} />
        </label>
      </div>
      <div className="row">
        <button disabled={!ready || busy !== null} onClick={() => void run('boot')}>
          {busy === 'boot' ? t('run.running') : t('run.runBootstrap')}
        </button>
        {!job && <span className="hint">{t('run.bootstrapHint')}</span>}
      </div>
      {job && (
        <div className="job-progress" role="status">
          {job.status === 'queued' ? (
            <span>{t('run.queued', { n: (job.queue_position ?? 0) + 1 })}</span>
          ) : (
            <>
              <progress max={job.total} value={job.done} />
              <span>{t('run.progress', { done: job.done, total: job.total, pct })}</span>
            </>
          )}
          <button className="small" onClick={() => void cancel()} disabled={job.cancel_requested}>
            {job.cancel_requested ? t('run.cancelling') : t('run.cancel')}
          </button>
        </div>
      )}
      {!ready && <p className="hint">{t('run.notReady')}</p>}
      <Messages kind="warning" items={notice} />
      <Messages kind="error" items={errors} />
    </section>
  )
}
