import { useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Analysis, AnalysisSettings, ModelSpec } from '../../api/types'
import { Messages } from '../../components/Messages'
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

  async function run(kind: 'pls' | 'boot') {
    if (!datasetId) return
    setBusy(kind)
    setErrors([])
    try {
      const a =
        kind === 'pls'
          ? await api.runPLS(datasetId, spec, settings)
          : await api.runBootstrap(datasetId, spec, settings, nBoot, seed)
      onResult(a)
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setBusy(null)
    }
  }

  return (
    <section className="card">
      <h2>3. {t('run.title')}</h2>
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
        <span className="hint">{t('run.bootstrapHint')}</span>
      </div>
      {!ready && <p className="hint">{t('run.notReady')}</p>}
      <Messages kind="error" items={errors} />
    </section>
  )
}
