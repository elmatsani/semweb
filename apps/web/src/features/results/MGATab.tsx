import { useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Analysis, GroupColumn, Job, MGAOptions, ModelSpec } from '../../api/types'
import { fmt, fmtP } from '../../components/format'
import { Messages } from '../../components/Messages'
import { t } from '../../i18n'
import { ModelDiagram, type DiagramValues } from '../model/diagram/ModelDiagram'
import { pathKey, type Layout } from '../model/diagram/layout'

type Props = {
  analysis: Analysis
  onAnalysis: (a: Analysis) => void
  spec: ModelSpec
  layout: Layout
  onLayout: (l: Layout) => void
}

const sig = (p: number | null) => p !== null && p < 0.05

/** Analisis multigrup (MGA) dan MICOM, dijalankan lewat antrean dan disimpan bersama hasil. */
export function MGATab({ analysis, onAnalysis, spec, layout, onLayout }: Props) {
  const m = analysis.mga ?? null
  const used = useMemo(() => new Set(analysis.result.outer.map((o) => o.indicator)), [analysis])
  const [columns, setColumns] = useState<GroupColumn[]>([])
  const [opts, setOpts] = useState<MGAOptions>({
    group_column: m?.group_column ?? '',
    groups: m?.groups ?? ['', ''],
    n_boot: m?.n_boot ?? 500,
    n_perm: m?.n_perm ?? 500,
    seed: m?.seed ?? 1,
  })
  const [job, setJob] = useState<Job | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [view, setView] = useState<0 | 1>(0)
  const alive = useRef(true)

  useEffect(() => {
    alive.current = true
    let stop = false
    api
      .groupColumns(analysis.dataset_id)
      .then((cols) => {
        if (stop) return
        const usable = cols.filter((c) => !used.has(c.column))
        setColumns(usable)
        setOpts((o) => {
          if (o.group_column) return o
          const first = usable[0]
          if (!first) return o
          return { ...o, group_column: first.column, groups: [first.values[0].value, first.values[1].value] }
        })
      })
      .catch((e) => setErrors(e instanceof ApiError ? e.messages : [String(e)]))
    return () => {
      stop = true
      alive.current = false
    }
  }, [analysis.dataset_id, used])

  const col = columns.find((c) => c.column === opts.group_column)

  function pickColumn(name: string) {
    const c = columns.find((x) => x.column === name)
    setOpts({ ...opts, group_column: name, groups: c ? [c.values[0].value, c.values[1].value] : ['', ''] })
  }

  async function run() {
    setErrors([])
    try {
      let j = await api.startMGA(analysis.id, opts)
      while (alive.current && (j.status === 'queued' || j.status === 'running')) {
        setJob(j)
        await new Promise((r) => setTimeout(r, 1000))
        j = await api.getJob(j.id)
      }
      if (j.status === 'done') onAnalysis(await api.getAnalysis(analysis.id))
      if (j.status === 'failed') setErrors([j.error ?? t('run.failed')])
      if (j.status === 'cancelled') setErrors([t('run.cancelled')])
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setJob(null)
    }
  }

  async function cancel() {
    if (job) setJob(await api.cancelJob(job.id).catch(() => job))
  }

  // Diagram untuk kelompok yang dipilih: angka kelompok itu, p dari bootstrap kelompok itu.
  const values = useMemo((): DiagramValues | null => {
    if (!m) return null
    const g = view === 0 ? 'a' : 'b'
    return {
      r2: Object.fromEntries(m.r_squared.map((x) => [x.construct, x[`r2_${g}`] ?? 0])),
      loadings: Object.fromEntries(m.outer.map((o) => [o.indicator, o[`loading_${g}`] ?? 0])),
      weights: Object.fromEntries(m.outer.map((o) => [o.indicator, o[`weight_${g}`] ?? 0])),
      paths: Object.fromEntries(
        m.paths.map((p) => [pathKey(p.from, p.to), { coef: p[`beta_${g}`] ?? 0, p: p[`p_${g}`] }]),
      ),
    }
  }, [m, view])

  const num = (key: 'n_boot' | 'n_perm' | 'seed', min: number, max?: number) => (
    <input
      type="number"
      min={min}
      max={max}
      value={opts[key]}
      onChange={(e) => setOpts({ ...opts, [key]: Number(e.target.value) })}
    />
  )
  const pct = job && job.total ? Math.round((100 * job.done) / job.total) : 0
  const valueLabel = (v: { value: string; count: number }) => `${v.value} (n = ${v.count})`

  return (
    <>
      <p className="hint">{t('res.mga.intro')}</p>
      {columns.length === 0 ? (
        <p className="hint">{t('res.mga.noColumns')}</p>
      ) : (
        <>
          <div className="form-grid">
            <label>
              {t('res.mga.column')}
              <select value={opts.group_column} onChange={(e) => pickColumn(e.target.value)}>
                {columns.map((c) => (
                  <option key={c.column} value={c.column}>
                    {c.column}
                  </option>
                ))}
              </select>
            </label>
            {[0, 1].map((i) => (
              <label key={i}>
                {t(i === 0 ? 'res.mga.groupA' : 'res.mga.groupB')}
                <select
                  value={opts.groups[i]}
                  onChange={(e) => {
                    const g: [string, string] = [...opts.groups]
                    g[i] = e.target.value
                    setOpts({ ...opts, groups: g })
                  }}
                >
                  {col?.values.map((v) => (
                    <option key={v.value} value={v.value}>
                      {valueLabel(v)}
                    </option>
                  ))}
                </select>
              </label>
            ))}
            <label>
              {t('res.mga.nBoot')}
              {num('n_boot', 10, 2000)}
            </label>
            <label>
              {t('res.mga.nPerm')}
              {num('n_perm', 10, 2000)}
            </label>
            <label>
              {t('run.seed')}
              {num('seed', 0)}
            </label>
          </div>
          <div className="row">
            <button
              className={m ? undefined : 'primary'}
              disabled={job !== null || !opts.group_column || opts.groups[0] === opts.groups[1]}
              onClick={() => void run()}
            >
              {job ? t('res.pred.running') : m ? t('res.pred.rerun') : t('res.mga.run')}
            </button>
            {opts.groups[0] === opts.groups[1] && <span className="hint">{t('res.mga.sameGroup')}</span>}
          </div>
        </>
      )}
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
      <Messages kind="error" items={errors} />

      {m && (
        <>
          <Messages kind="warning" items={m.warnings} />
          <h3>{t('res.mga.micomTitle')}</h3>
          <p className="hint">{t('res.mga.micomHint', { perm: m.n_perm })}</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th className="text">{t('res.construct')}</th>
                  <th>c</th>
                  <th>{t('res.mga.q05')}</th>
                  <th className="text">{t('res.mga.compositional')}</th>
                  <th>{t('res.mga.meanDiff')}</th>
                  <th className="text">{t('res.mga.equalMean')}</th>
                  <th>{t('res.mga.varDiff')}</th>
                  <th className="text">{t('res.mga.equalVar')}</th>
                  <th className="text">{t('res.mga.invariance')}</th>
                </tr>
              </thead>
              <tbody>
                {m.micom.map((r) => (
                  <tr key={r.construct}>
                    <td className="text">{r.construct}</td>
                    <td>{fmt(r.c)}</td>
                    <td>{fmt(r.c_q05)}</td>
                    <td className={r.compositional ? 'text' : 'text bad'}>{t(r.compositional ? 'res.yes' : 'res.no')}</td>
                    <td title={`[${fmt(r.mean_lo)}; ${fmt(r.mean_hi)}]`}>{fmt(r.mean_diff)}</td>
                    <td className="text">{t(r.equal_mean ? 'res.yes' : 'res.no')}</td>
                    <td title={`[${fmt(r.var_lo)}; ${fmt(r.var_hi)}]`}>{fmt(r.var_diff)}</td>
                    <td className="text">{t(r.equal_var ? 'res.yes' : 'res.no')}</td>
                    <td className="text">{t(`res.mga.inv.${r.invariance}`)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h3>{t('res.mga.pathsTitle')}</h3>
          <p className="hint">
            {t('res.mga.pathsHint', {
              col: m.group_column,
              a: m.groups[0],
              b: m.groups[1],
              na: m.n[0],
              nb: m.n[1],
              boot: m.n_boot,
            })}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t('res.path')}</th>
                  <th>
                    {t('res.coefficient')} {m.groups[0]}
                  </th>
                  <th>p {m.groups[0]}</th>
                  <th>
                    {t('res.coefficient')} {m.groups[1]}
                  </th>
                  <th>p {m.groups[1]}</th>
                  <th>{t('res.mga.diff')}</th>
                  <th>p Henseler</th>
                  <th>{t('res.mga.pPerm')}</th>
                  <th>p Welch</th>
                  <th>{t('res.mga.pParam')}</th>
                </tr>
              </thead>
              <tbody>
                {m.paths.map((p) => (
                  <tr key={`${p.from}->${p.to}`} className={sig(p.p_henseler) ? 'sig' : undefined}>
                    <td>
                      {p.from} → {p.to}
                    </td>
                    <td>{fmt(p.beta_a)}</td>
                    <td>{fmtP(p.p_a)}</td>
                    <td>{fmt(p.beta_b)}</td>
                    <td>{fmtP(p.p_b)}</td>
                    <td>{fmt(p.diff)}</td>
                    <td>{fmtP(p.p_henseler)}</td>
                    <td>{fmtP(p.p_perm)}</td>
                    <td>{fmtP(p.p_welch)}</td>
                    <td>{fmtP(p.p_param)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h3>{t('res.mga.diagramTitle')}</h3>
          <div className="row">
            {[0, 1].map((i) => (
              <button
                key={i}
                className={view === i ? 'primary small' : 'small'}
                onClick={() => setView(i as 0 | 1)}
              >
                {m.group_column} = {m.groups[i]}
              </button>
            ))}
          </div>
          {values && <ModelDiagram spec={spec} layout={layout} onLayout={onLayout} values={values} height={440} />}
        </>
      )}
    </>
  )
}
