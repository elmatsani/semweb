import { useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Analysis, PredictOptions } from '../../api/types'
import { fmt } from '../../components/format'
import { Messages } from '../../components/Messages'
import { t } from '../../i18n'

const q2Label = (q: number | null) =>
  t(`res.pred.q2.${q === null || q <= 0 ? 'none' : q >= 0.5 ? 'large' : q >= 0.25 ? 'medium' : 'small'}`)

type Props = { analysis: Analysis; onAnalysis: (a: Analysis) => void }

/** Q² blindfolding dan PLSpredict, dihitung atas permintaan dan disimpan bersama hasil. */
export function PredictTab({ analysis, onAnalysis }: Props) {
  const pred = analysis.predict ?? null
  const [opts, setOpts] = useState<PredictOptions>({
    k: pred?.k ?? 10,
    reps: pred?.reps ?? 10,
    technique: pred?.technique ?? 'DA',
    omission_distance: pred?.omission_distance ?? 7,
  })
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<string[]>([])

  async function run() {
    setBusy(true)
    setErrors([])
    try {
      onAnalysis(await api.runPredict(analysis.id, opts))
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setBusy(false)
    }
  }

  const num = (key: 'k' | 'reps' | 'omission_distance', min: number, max: number) => (
    <input
      type="number"
      min={min}
      max={max}
      value={opts[key]}
      onChange={(e) => setOpts({ ...opts, [key]: Number(e.target.value) })}
    />
  )

  return (
    <>
      <p className="hint">{t('res.pred.intro')}</p>
      <div className="form-grid">
        <label>
          {t('res.pred.k')}
          {num('k', 2, 20)}
        </label>
        <label>
          {t('res.pred.reps')}
          {num('reps', 1, 20)}
        </label>
        <label>
          {t('res.pred.technique')}
          <select
            value={opts.technique}
            onChange={(e) => setOpts({ ...opts, technique: e.target.value as PredictOptions['technique'] })}
          >
            <option value="DA">{t('res.pred.technique.DA')}</option>
            <option value="EA">{t('res.pred.technique.EA')}</option>
          </select>
        </label>
        <label>
          {t('res.pred.distance')}
          {num('omission_distance', 5, 25)}
        </label>
      </div>
      <div className="row">
        <button className={pred ? undefined : 'primary'} disabled={busy} onClick={() => void run()}>
          {busy ? t('res.pred.running') : pred ? t('res.pred.rerun') : t('res.pred.run')}
        </button>
      </div>
      <Messages kind="error" items={errors} />

      {pred && (
        <>
          <Messages kind="warning" items={pred.warnings} />
          <h3>{t('res.pred.q2Title')}</h3>
          <p className="hint">{t('res.pred.q2Hint')}</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th className="text">{t('res.construct')}</th>
                  <th>SSO</th>
                  <th>SSE</th>
                  <th>Q²</th>
                  <th className="text">{t('res.pred.relevance')}</th>
                </tr>
              </thead>
              <tbody>
                {pred.q2.map((q) => (
                  <tr key={q.construct}>
                    <td className="text">{q.construct}</td>
                    <td>{fmt(q.sso)}</td>
                    <td>{fmt(q.sse)}</td>
                    <td className={q.q2 === null || q.q2 <= 0 ? 'bad' : undefined}>{fmt(q.q2)}</td>
                    <td className="text">{q2Label(q.q2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h3>{t('res.pred.plsTitle')}</h3>
          <p className="hint">{t('res.pred.plsHint', { k: pred.k, reps: pred.reps, technique: pred.technique })}</p>
          <p>
            <strong>
              {t(`res.pred.level.${pred.summary.level}`, {
                better: pred.summary.better_than_lm,
                items: pred.summary.items,
              })}
            </strong>
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th className="text">{t('res.construct')}</th>
                  <th className="text">{t('res.indicator')}</th>
                  <th>Q²predict</th>
                  <th>RMSE PLS</th>
                  <th>RMSE LM</th>
                  <th>MAE PLS</th>
                  <th>MAE LM</th>
                </tr>
              </thead>
              <tbody>
                {pred.items.map((it) => (
                  <tr key={it.indicator}>
                    <td className="text">{it.construct}</td>
                    <td className="text">{it.indicator}</td>
                    <td className={it.q2_predict === null || it.q2_predict <= 0 ? 'bad' : undefined}>
                      {fmt(it.q2_predict)}
                    </td>
                    <td className={(it.pls_rmse ?? 0) >= (it.lm_rmse ?? 0) ? 'bad' : undefined}>{fmt(it.pls_rmse)}</td>
                    <td>{fmt(it.lm_rmse)}</td>
                    <td>{fmt(it.pls_mae)}</td>
                    <td>{fmt(it.lm_mae)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  )
}
