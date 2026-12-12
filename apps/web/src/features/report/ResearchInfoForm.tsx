import type { Dataset, ReportInfo } from '../../api/types'
import { t } from '../../i18n'
import { guessConstructs } from './reportInfo'

type Props = { dataset: Dataset; info: ReportInfo; onInfo: (i: ReportInfo) => void }

type TextKey = 'background' | 'objectives' | 'data_description' | 'indicator_labels' | 'references' | 'ai_notes'

/**
 * Informasi penelitian untuk Laporan Lengkap, diisi bersama unggahan CSV. Dipakai AI untuk
 * menafsirkan hasil SEM-PLS dan untuk sampul serta tabel konstruk laporan.
 */
export function ResearchInfoForm({ dataset, info, onInfo }: Props) {
  const set = (patch: Partial<ReportInfo>) => onInfo({ ...info, ...patch })
  // Awalnya diisi tebakan dari nama kolom; setelah disunting, isian pengguna yang dipakai.
  const rows = info.constructs.length
    ? info.constructs
    : guessConstructs(dataset.profile).map((code) => ({ code, name: '', definition: '' }))
  const setConstruct = (k: number, patch: Partial<ReportInfo['constructs'][number]>) =>
    set({ constructs: rows.map((c, i) => (i === k ? { ...c, ...patch } : c)) })

  const area = (key: TextKey, rowsN = 4) => (
    <label key={key} className="field">
      {t(`ri.f.${key}`)}
      <textarea rows={rowsN} placeholder={t(`ri.p.${key}`)} value={info[key]} onChange={(e) => set({ [key]: e.target.value })} />
    </label>
  )

  return (
    <details className="research-info" open>
      <summary>
        <strong>{t('ri.title')}</strong> <span className="hint">{t('ri.optional')}</span>
      </summary>
      <p className="hint">{t('ri.hint')}</p>
      <div className="form-grid">
        {(['title', 'authors', 'institution', 'year'] as const).map((k) => (
          <label key={k}>
            {t(`ri.f.${k}`)}
            <input value={info[k]} placeholder={t(`ri.p.${k}`)} onChange={(e) => set({ [k]: e.target.value })} />
          </label>
        ))}
      </div>
      <div className="stack">
        {area('background', 5)}
        {area('objectives')}
        {area('data_description')}
      </div>

      <h4>{t('ri.constructs')}</h4>
      <p className="hint">{t('ri.constructsHint')}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th className="text">{t('ri.code')}</th>
              <th className="text">{t('ri.name')}</th>
              <th className="text">{t('ri.definition')}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((c, k) => (
              <tr key={k}>
                <td className="text">
                  <input value={c.code} size={8} onChange={(e) => setConstruct(k, { code: e.target.value.trim() })} />
                </td>
                <td className="text">
                  <input value={c.name} onChange={(e) => setConstruct(k, { name: e.target.value })} />
                </td>
                <td className="text">
                  <input value={c.definition} onChange={(e) => setConstruct(k, { definition: e.target.value })} />
                </td>
                <td>
                  <button className="small" onClick={() => set({ constructs: rows.filter((_, i) => i !== k) })}>
                    {t('ri.remove')}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button className="small" onClick={() => set({ constructs: [...rows, { code: '', name: '', definition: '' }] })}>
        {t('ri.addConstruct')}
      </button>

      <div className="stack">
        {area('indicator_labels', 5)}
        {area('references')}
        {area('ai_notes', 2)}
      </div>
    </details>
  )
}
