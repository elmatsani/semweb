import { useMemo, useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Analysis } from '../../api/types'
import { fmt, fmtP } from '../../components/format'
import { MatrixTable } from '../../components/MatrixTable'
import { MediationTab } from './MediationTab'
import { IPMATab } from './IPMATab'
import { MGATab } from './MGATab'
import { ModerationTab } from './ModerationTab'
import { PredictTab } from './PredictTab'
import { ModelReportTab } from './ModelReportTab'
import { BootExtras, DescriptivesTab, ModelFitTab, ScoresTab } from './DataTabs'
import { Messages } from '../../components/Messages'
import { StepHeading } from '../../components/StepHeading'
import { t } from '../../i18n'
import { ModelDiagram, type DiagramValues } from '../model/diagram/ModelDiagram'
import { pathKey, type Layout } from '../model/diagram/layout'
import type { Matrix, ModelReportInfo, ModelSpec } from '../../api/types'

type Tab = 'modelReport' | 'diagram' | 'desc' | 'outer' | 'reliability' | 'htmt' | 'fl' | 'cross' | 'corr' | 'scores' | 'inner' | 'fit' | 'moderation' | 'mediation' | 'predict' | 'ipma' | 'mga' | 'boot'

const cls = (bad: boolean) => (bad ? 'bad' : undefined)
const below = (v: number | null | undefined, min: number) => v !== null && v !== undefined && v < min

/** Ambil sebagian baris/kolom matriks (mis. hanya konstruk reflektif). */
function subMatrix(m: Matrix, keep: string[]): Matrix {
  const idx = keep.map((k) => m.rows.indexOf(k)).filter((i) => i >= 0)
  return {
    rows: idx.map((i) => m.rows[i]),
    cols: idx.map((i) => m.cols[i]),
    values: idx.map((i) => idx.map((j) => m.values[i][j])),
  }
}

type Props = {
  analysis: Analysis
  layout: Layout
  onLayout: (l: Layout) => void
  onAnalysis: (a: Analysis) => void
  reportInfo: ModelReportInfo
  onReportInfo: (i: ModelReportInfo) => void
}

export function ResultsView({ analysis, layout, onLayout, onAnalysis, reportInfo, onReportInfo }: Props) {
  const [tab, setTab] = useState<Tab>('diagram')
  const [busy, setBusy] = useState<'docx' | 'pdf' | null>(null)
  const [reportError, setReportError] = useState<string[]>([])

  async function download(format: 'docx' | 'pdf') {
    setBusy(format)
    setReportError([])
    try {
      await api.downloadReport(analysis.id, format, layout)
    } catch (e) {
      setReportError(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setBusy(null)
    }
  }
  const r = analysis.result
  const b = analysis.bootstrap
  const pooled = analysis.pooled ?? null
  const tabs: Tab[] = [
    'diagram',
    ...((r.descriptives?.length ?? 0) > 0 ? (['desc'] as Tab[]) : []),
    'outer',
    'reliability',
    'htmt',
    'fl',
    'cross',
    'corr',
    ...(r.scores ? (['scores'] as Tab[]) : []),
    'inner',
    ...(r.model_fit ? (['fit'] as Tab[]) : []),
    ...((r.simple_slopes?.length ?? 0) > 0 ? (['moderation'] as Tab[]) : []),
    ...((r.indirect_effects?.length ?? 0) > 0 ? (['mediation'] as Tab[]) : []),
    ...((r.interactions?.length ?? 0) === 0 && (r.higher_order?.length ?? 0) === 0 && !r.settings?.consistent
      ? (['predict'] as Tab[])
      : []),
    ...((r.interactions?.length ?? 0) === 0 && (r.higher_order?.length ?? 0) === 0 ? (['ipma'] as Tab[]) : []),
    ...((r.interactions?.length ?? 0) === 0 ? (['mga'] as Tab[]) : []),
    ...(b ? (['boot'] as Tab[]) : []),
    'modelReport',
  ]
  const formative = useMemo(() => new Set(r.formative ?? []), [r])
  // Konstruk interaksi (moderasi) tidak dinilai reliabilitas/validitas diskriminannya.
  const interactionNames = useMemo(() => new Set((r.interactions ?? []).map((i) => i.name)), [r])
  const reflective = r.constructs.filter((c) => !formative.has(c) && !interactionNames.has(c))
  // HOC dan dimensinya sendiri memang berkorelasi tinggi: tidak dinilai validitas diskriminannya.
  const hocPairs = new Set((r.higher_order ?? []).flatMap((h) => h.dimensions.flatMap((d) => [`${h.name}|${d}`, `${d}|${h.name}`])))
  const maskHoc = (m: Matrix): Matrix => ({
    ...m,
    values: m.values.map((row, i) => row.map((v, j) => (hocPairs.has(`${m.rows[i]}|${m.cols[j]}`) ? null : v))),
  })
  const fl = maskHoc(subMatrix(r.fornell_larcker, reflective))
  const htmt = maskHoc(subMatrix(r.htmt, reflective))
  const f2 = new Map((r.f_squared ?? []).map((x) => [pathKey(x.from, x.to), x.f2]))
  const innerVif = (r.inner_vif ?? []).filter((v) => (r.inner_vif ?? []).filter((w) => w.to === v.to).length > 1)
  const bootWeights = (b?.weights ?? []).filter((w) => formative.has(w.construct))

  // Model dan angka untuk diagram hasil, disusun dari hasil analisis itu sendiri.
  const [spec, values] = useMemo((): [ModelSpec, DiagramValues] => {
    const spec: ModelSpec = {
      constructs: r.constructs.map((name) => ({
        name,
        mode: (r.formative ?? []).includes(name) ? 'formative' : 'reflective',
        indicators: r.outer.filter((o) => o.construct === name).map((o) => o.indicator),
      })),
      paths: r.paths.map((p) => ({ from: p.from, to: p.to })),
    }
    const pv = new Map(b?.paths.map((p) => [pathKey(p.from, p.to), p.p]) ?? [])
    const values: DiagramValues = {
      r2: Object.fromEntries(r.r_squared.map((x) => [x.construct, x.r2])),
      loadings: Object.fromEntries(r.outer.map((o) => [o.indicator, o.loading])),
      weights: Object.fromEntries(r.outer.map((o) => [o.indicator, o.weight])),
      paths: Object.fromEntries(
        r.paths.map((p) => {
          const k = pathKey(p.from, p.to)
          return [k, { coef: p.coefficient, p: pv.get(k) }]
        }),
      ),
    }
    return [spec, values]
  }, [r, b])

  return (
    <section className="card step" id="step-results">
      <StepHeading n={4} title={t('res.title')} done>
        <div className="row">
          <button className="primary" disabled={busy !== null} onClick={() => void download('docx')}>
            {busy === 'docx' ? t('res.reportBusy') : t('res.reportDocx')}
          </button>
          <button disabled={busy !== null} onClick={() => void download('pdf')}>
            {busy === 'pdf' ? t('res.reportBusy') : t('res.reportPdf')}
          </button>
          <a className="button" href={api.exportUrl(analysis.id)} download>
            {t('res.export')}
          </a>
        </div>
      </StepHeading>
      <p className="hint">
        {t('res.summary', { n: r.n, iter: r.iterations })}{' '}
        {r.converged ? t('res.converged') : t('res.notConverged')}
        {r.settings?.consistent && <> {t('res.plsc')}</>}
        {r.settings?.center_by && <> {t('res.within', { col: r.settings.center_by, n: r.n_groups ?? '–' })}</>}
      </p>
      <Messages kind="error" items={reportError} />
      <Messages kind="warning" items={[...r.warnings, ...(b?.warnings ?? [])]} />

      <div className="tabs" role="tablist">
        {tabs.map((k) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>
            {t(`res.tab.${k}`)}
          </button>
        ))}
      </div>

      {tab === 'diagram' && (
        <>
          <p className="hint">{b ? t('res.diagram.hintBoot') : t('res.diagram.hint')}</p>
          <ModelDiagram spec={spec} layout={layout} onLayout={onLayout} values={values} height={480} />
        </>
      )}

      {tab === 'outer' && (
        <>
          <p className="hint">{t('res.outer.hint')}</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t('res.construct')}</th>
                  <th>{t('res.indicator')}</th>
                  <th>{t('res.mode')}</th>
                  <th>Loading</th>
                  <th>Weight</th>
                  <th>VIF</th>
                </tr>
              </thead>
              <tbody>
                {r.outer.map((o) => {
                  const isF = formative.has(o.construct)
                  return (
                    <tr key={o.indicator}>
                      <td>{o.construct}</td>
                      <td>{o.indicator}</td>
                      <td>{isF ? t('model.formative') : t('model.reflective')}</td>
                      <td className={cls(!isF && o.loading < 0.708)}>{fmt(o.loading)}</td>
                      <td>{fmt(o.weight)}</td>
                      <td className={cls(isF && (o.vif ?? 0) >= 5)}>{fmt(o.vif)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === 'reliability' && (
        <>
          <p className="hint">{t('res.rel.hint')}</p>
          {formative.size > 0 && <p className="hint">{t('res.formativeNote', { names: [...formative].join(', ') })}</p>}
          {(r.higher_order?.length ?? 0) > 0 && (
            <p className="hint">
              {t('res.hocNote', {
                items: (r.higher_order ?? []).map((h) => `${h.name} (${h.dimensions.join(', ')})`).join('; '),
              })}
            </p>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t('res.construct')}</th>
                  <th>Cronbach&apos;s alpha</th>
                  <th>rho_A</th>
                  <th>rho_C</th>
                  <th>AVE</th>
                </tr>
              </thead>
              <tbody>
                {r.reliability
                  .filter((x) => !formative.has(x.construct) && !interactionNames.has(x.construct))
                  .map((x) => (
                    <tr key={x.construct}>
                      <td>{x.construct}</td>
                      <td className={cls(below(x.alpha, 0.7))}>{fmt(x.alpha)}</td>
                      <td>{fmt(x.rho_a)}</td>
                      <td className={cls(below(x.rho_c, 0.7))}>{fmt(x.rho_c)}</td>
                      <td className={cls(below(x.ave, 0.5))}>{fmt(x.ave)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === 'htmt' && (
        <>
          <p className="hint">{t('res.htmt.hint')}</p>
          <MatrixTable matrix={htmt} flag={(v) => v >= 0.9} />
        </>
      )}

      {tab === 'fl' && (
        <>
          <p className="hint">{t('res.fl.hint')}</p>
          <MatrixTable
            matrix={fl}
            flag={(v, i, j) => i !== j && (v > (fl.values[i][i] ?? 1) || v > (fl.values[j][j] ?? 1))}
          />
        </>
      )}

      {tab === 'cross' && (
        <>
          <p className="hint">{t('res.cross.hint')}</p>
          <MatrixTable matrix={r.cross_loadings} />
        </>
      )}

      {tab === 'desc' && r.descriptives && <DescriptivesTab rows={r.descriptives} />}

      {tab === 'corr' && (
        <>
          <p className="hint">{t('res.corr.hint')}</p>
          <MatrixTable matrix={r.construct_correlations} />
        </>
      )}

      {tab === 'scores' && r.scores && <ScoresTab scores={r.scores} />}

      {tab === 'fit' && r.model_fit && <ModelFitTab fit={r.model_fit} />}

      {tab === 'inner' && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t('res.path')}</th>
                  <th>{t('res.coefficient')}</th>
                  <th>f²</th>
                  {pooled && <th>{t('res.pooled')}</th>}
                  {pooled?.bootstrapped && <th>{t('res.pooledP')}</th>}
                </tr>
              </thead>
              <tbody>
                {r.paths.map((p) => {
                  const q = pooled?.paths.find((x) => x.from === p.from && x.to === p.to)
                  return (
                    <tr key={`${p.from}->${p.to}`}>
                      <td>
                        {p.from} → {p.to}
                      </td>
                      <td>{fmt(p.coefficient)}</td>
                      <td>{fmt(f2.get(pathKey(p.from, p.to)))}</td>
                      {pooled && <td>{fmt(q?.coefficient)}</td>}
                      {pooled?.bootstrapped && <td>{fmtP(q?.p ?? null)}</td>}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t('res.construct')}</th>
                  <th>R²</th>
                  <th>{t('res.r2adj')}</th>
                </tr>
              </thead>
              <tbody>
                {r.r_squared.map((x) => (
                  <tr key={x.construct}>
                    <td>{x.construct}</td>
                    <td>{fmt(x.r2)}</td>
                    <td>{fmt(x.r2_adj)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="hint">{t('res.f2.hint')}</p>
          {innerVif.length > 0 && (
            <>
              <h3>{t('res.innerVif')}</h3>
              <p className="hint">{t('res.vif.hint')}</p>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>{t('res.predictor')}</th>
                      <th className="text">{t('res.target')}</th>
                      <th>VIF</th>
                    </tr>
                  </thead>
                  <tbody>
                    {innerVif.map((v) => (
                      <tr key={`${v.from}->${v.to}`}>
                        <td>{v.from}</td>
                        <td className="text">{v.to}</td>
                        <td className={cls((v.vif ?? 0) >= 5)}>{fmt(v.vif)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}

      {tab === 'moderation' && <ModerationTab result={r} boot={b} />}

      {tab === 'mediation' && <MediationTab result={r} boot={b} />}

      {tab === 'modelReport' && (
        <ModelReportTab analysis={analysis} layout={layout} info={reportInfo} onInfo={onReportInfo} />
      )}

      {tab === 'predict' && <PredictTab analysis={analysis} onAnalysis={onAnalysis} />}

      {tab === 'ipma' && <IPMATab analysis={analysis} onAnalysis={onAnalysis} />}

      {tab === 'mga' && (
        <MGATab analysis={analysis} onAnalysis={onAnalysis} spec={spec} layout={layout} onLayout={onLayout} />
      )}

      {tab === 'boot' && b && (
        <>
          <p className="hint">
            {t('res.boot.hint', { valid: b.n_valid, total: b.n_requested, seed: b.seed, ci: Math.round(b.ci * 100) })}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t('res.path')}</th>
                  <th>{t('res.boot.original')}</th>
                  <th>{t('res.boot.mean')}</th>
                  <th>SD</th>
                  <th>t</th>
                  <th>p</th>
                  <th>{t('res.boot.ci')}</th>
                </tr>
              </thead>
              <tbody>
                {b.paths.map((p) => (
                  <tr key={`${p.from}->${p.to}`} className={p.p !== null && p.p < 0.05 ? 'sig' : undefined}>
                    <td>
                      {p.from} → {p.to}
                    </td>
                    <td>{fmt(p.original)}</td>
                    <td>{fmt(p.mean)}</td>
                    <td>{fmt(p.sd)}</td>
                    <td>{fmt(p.t)}</td>
                    <td>{fmtP(p.p)}</td>
                    <td>
                      [{fmt(p.ci_lower)}; {fmt(p.ci_upper)}]
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {bootWeights.length > 0 && (
            <>
              <h3>{t('res.boot.weights')}</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>{t('res.indicator')}</th>
                      <th>{t('res.boot.original')}</th>
                      <th>SD</th>
                      <th>t</th>
                      <th>p</th>
                      <th>{t('res.boot.ci')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bootWeights.map((w) => (
                      <tr key={w.indicator} className={w.p !== null && w.p < 0.05 ? 'sig' : undefined}>
                        <td>
                          {w.indicator} → {w.construct}
                        </td>
                        <td>{fmt(w.original)}</td>
                        <td>{fmt(w.sd)}</td>
                        <td>{fmt(w.t)}</td>
                        <td>{fmtP(w.p)}</td>
                        <td>
                          [{fmt(w.ci_lower)}; {fmt(w.ci_upper)}]
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
          <BootExtras boot={b} htmt={htmt} />
        </>
      )}
    </section>
  )
}
