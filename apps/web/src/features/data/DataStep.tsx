import { useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Dataset, Matrix, ReportInfo } from '../../api/types'
import { MatrixTable } from '../../components/MatrixTable'
import { Messages } from '../../components/Messages'
import { StepHeading } from '../../components/StepHeading'
import { t } from '../../i18n'
import { ResearchInfoForm } from '../report/ResearchInfoForm'

type Props = {
  dataset: Dataset | null
  onChange: (d: Dataset | null) => void
  info: ReportInfo
  onInfo: (i: ReportInfo) => void
}

export function DataStep({ dataset, onChange, info, onInfo }: Props) {
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const [desc, setDesc] = useState<Matrix | null>(null)

  async function upload(file: File) {
    setBusy(true)
    setErrors([])
    setDesc(null)
    try {
      onChange(await api.uploadDataset(file))
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    if (!dataset) return
    await api.deleteDataset(dataset.id).catch(() => undefined)
    setDesc(null)
    onChange(null)
  }

  async function describe() {
    if (!dataset) return
    try {
      setDesc(await api.describe(dataset.id))
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    }
  }

  return (
    <section className="card step" id="step-data">
      <StepHeading n={1} title={t('data.title')} hint={t('data.hint')} done={Boolean(dataset)} />
      <label className="file">
        <input
          type="file"
          accept=".csv,text/csv"
          disabled={busy}
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) void upload(f)
            e.target.value = ''
          }}
        />
        <span>{busy ? t('data.uploading') : t('data.choose')}</span>
      </label>
      <Messages kind="error" items={errors} />
      {dataset && (
        <>
          <p>
            <strong>{dataset.filename}</strong> · {t('data.summary', { rows: dataset.n_rows, cols: dataset.columns.length })}{' '}
            <button className="link" onClick={() => void remove()}>
              {t('data.delete')}
            </button>
          </p>
          <Messages kind="warning" items={dataset.warnings ?? []} />
          <details>
            <summary>{t('data.columns')}</summary>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t('data.col.name')}</th>
                    <th>{t('data.col.type')}</th>
                    <th>{t('data.col.missing')}</th>
                    <th>{t('data.col.unique')}</th>
                  </tr>
                </thead>
                <tbody>
                  {dataset.profile.map((c) => (
                    <tr key={c.name}>
                      <td>
                        {c.name}
                        {c.possible_identity && <span className="tag">{t('data.identity')}</span>}
                      </td>
                      <td>{t(`data.type.${c.type}`)}</td>
                      <td>{c.missing}</td>
                      <td>{c.unique}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
          <details>
            <summary>{t('data.preview')}</summary>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    {dataset.preview.columns.map((c) => (
                      <th key={c}>{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {dataset.preview.rows.map((r, i) => (
                    <tr key={i}>
                      {r.map((v, j) => (
                        <td key={j}>{v ?? ''}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
          <details onToggle={(e) => (e.currentTarget.open && !desc ? void describe() : undefined)}>
            <summary>{t('data.describe')}</summary>
            {desc ? <MatrixTable matrix={desc} /> : <p className="hint">{t('common.loading')}</p>}
          </details>
          <ResearchInfoForm dataset={dataset} info={info} onInfo={onInfo} />
        </>
      )}
    </section>
  )
}
