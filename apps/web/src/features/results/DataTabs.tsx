import type { Descriptive, ModelFit, Scores } from '../../api/types'
import { fmt } from '../../components/format'
import { t } from '../../i18n'

const PREVIEW_ROWS = 20

/** Statistik deskriptif indikator (data asli, sebelum penanganan nilai hilang). */
export function DescriptivesTab({ rows }: { rows: Descriptive[] }) {
  const off = (v: number | null) => v !== null && Math.abs(v) > 1
  return (
    <>
      <p className="hint">{t('res.desc.hint')}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t('res.desc.indicator')}</th>
              <th>N</th>
              <th>{t('res.desc.missing')}</th>
              <th>{t('res.desc.mean')}</th>
              <th>{t('res.desc.median')}</th>
              <th>Min</th>
              <th>{t('res.desc.max')}</th>
              <th>SD</th>
              <th>{t('res.desc.skew')}</th>
              <th>{t('res.desc.kurt')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.indicator}>
                <th scope="row">{d.indicator}</th>
                <td>{d.n}</td>
                <td>{d.missing}</td>
                <td>{fmt(d.mean)}</td>
                <td>{fmt(d.median)}</td>
                <td>{fmt(d.min)}</td>
                <td>{fmt(d.max)}</td>
                <td>{fmt(d.sd)}</td>
                <td className={off(d.skewness) ? 'bad' : undefined}>{fmt(d.skewness)}</td>
                <td className={off(d.kurtosis) ? 'bad' : undefined}>{fmt(d.kurtosis)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

function downloadCsv(scores: Scores) {
  const lines = [['Obs', ...scores.cols].join(',')]
  scores.values.forEach((row, i) => {
    lines.push([String(i + 1), ...row.map((v) => (v === null ? '' : String(v)))].join(','))
  })
  const blob = new Blob([lines.join('\n') + '\n'], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'skor-variabel-laten.csv'
  a.click()
  URL.revokeObjectURL(url)
}

/** Skor variabel laten per observasi: pratinjau dan unduhan CSV. */
export function ScoresTab({ scores }: { scores: Scores }) {
  const shown = scores.values.slice(0, PREVIEW_ROWS)
  return (
    <>
      <p className="hint">
        {t('res.scores.hint', { shown: shown.length, n: scores.values.length })}
      </p>
      <div className="row">
        <button onClick={() => downloadCsv(scores)}>{t('res.scores.csv')}</button>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t('res.scores.obs')}</th>
              {scores.cols.map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((row, i) => (
              <tr key={i}>
                <th scope="row">{i + 1}</th>
                {row.map((v, j) => (
                  <td key={j}>{v === null ? '' : fmt(v)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

const FIT_LABELS = { srmr: 'SRMR', d_uls: 'd_ULS', d_g: 'd_G', chi2: 'Chi²', nfi: 'NFI' } as const

/** SRMR, d_ULS, d_G, Chi², NFI untuk model jenuh dan model estimasi. */
export function ModelFitTab({ fit }: { fit: ModelFit }) {
  const bad = (m: keyof typeof FIT_LABELS, v: number | null) =>
    v !== null && ((m === 'srmr' && v >= 0.08) || (m === 'nfi' && v < 0.9))
  return (
    <>
      <p className="hint">{t('res.fit.hint')}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t('res.fit.measure')}</th>
              <th>{t('res.fit.saturated')}</th>
              <th>{t('res.fit.estimated')}</th>
            </tr>
          </thead>
          <tbody>
            {fit.measures.map((m) => (
              <tr key={m.measure}>
                <th scope="row">{FIT_LABELS[m.measure]}</th>
                <td className={bad(m.measure, m.saturated) ? 'bad' : undefined}>{fmt(m.saturated)}</td>
                <td className={bad(m.measure, m.estimated) ? 'bad' : undefined}>{fmt(m.estimated)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="hint">{t('res.fit.note')}</p>
    </>
  )
}
