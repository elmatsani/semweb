import { useState } from 'react'
import { api } from '../../api/client'
import type { Analysis } from '../../api/types'
import { fmt, fmtP } from '../../components/format'
import { MatrixTable } from '../../components/MatrixTable'
import { Messages } from '../../components/Messages'
import { t } from '../../i18n'

type Tab = 'outer' | 'reliability' | 'htmt' | 'fl' | 'cross' | 'inner' | 'boot'

const cls = (bad: boolean) => (bad ? 'bad' : undefined)

export function ResultsView({ analysis }: { analysis: Analysis }) {
  const [tab, setTab] = useState<Tab>('outer')
  const r = analysis.result
  const b = analysis.bootstrap
  const tabs: Tab[] = ['outer', 'reliability', 'htmt', 'fl', 'cross', 'inner', ...(b ? (['boot'] as Tab[]) : [])]
  const fl = r.fornell_larcker

  return (
    <section className="card">
      <div className="row spread">
        <h2>4. {t('res.title')}</h2>
        <a className="button primary" href={api.exportUrl(analysis.id)} download>
          {t('res.export')}
        </a>
      </div>
      <p className="hint">
        {t('res.summary', { n: r.n, iter: r.iterations })}{' '}
        {r.converged ? t('res.converged') : t('res.notConverged')}
      </p>
      <Messages kind="warning" items={[...r.warnings, ...(b?.warnings ?? [])]} />

      <div className="tabs" role="tablist">
        {tabs.map((k) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>
            {t(`res.tab.${k}`)}
          </button>
        ))}
      </div>

      {tab === 'outer' && (
        <>
          <p className="hint">{t('res.outer.hint')}</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t('res.construct')}</th>
                  <th>{t('res.indicator')}</th>
                  <th>Loading</th>
                  <th>Weight</th>
                </tr>
              </thead>
              <tbody>
                {r.outer.map((o) => (
                  <tr key={o.indicator}>
                    <td>{o.construct}</td>
                    <td>{o.indicator}</td>
                    <td className={cls(o.loading < 0.708)}>{fmt(o.loading)}</td>
                    <td>{fmt(o.weight)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === 'reliability' && (
        <>
          <p className="hint">{t('res.rel.hint')}</p>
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
                {r.reliability.map((x) => (
                  <tr key={x.construct}>
                    <td>{x.construct}</td>
                    <td className={cls(x.alpha < 0.7)}>{fmt(x.alpha)}</td>
                    <td>{fmt(x.rho_a)}</td>
                    <td className={cls(x.rho_c < 0.7)}>{fmt(x.rho_c)}</td>
                    <td className={cls(x.ave < 0.5)}>{fmt(x.ave)}</td>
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
          <MatrixTable matrix={r.htmt} flag={(v) => v >= 0.9} />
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

      {tab === 'inner' && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t('res.path')}</th>
                  <th>{t('res.coefficient')}</th>
                </tr>
              </thead>
              <tbody>
                {r.paths.map((p) => (
                  <tr key={`${p.from}->${p.to}`}>
                    <td>
                      {p.from} → {p.to}
                    </td>
                    <td>{fmt(p.coefficient)}</td>
                  </tr>
                ))}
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
        </>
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
        </>
      )}
    </section>
  )
}
