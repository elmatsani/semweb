import type { BootstrapResult, PLSResult } from '../../api/types'
import { fmt, fmtP } from '../../components/format'
import { t } from '../../i18n'

const route = (from: string, through: string[], to: string) => [from, ...through, to].join(' → ')

type Props = { result: PLSResult; boot: BootstrapResult | null }

/** Efek tidak langsung spesifik, jenis mediasi, dan efek total. */
export function MediationTab({ result, boot }: Props) {
  const indirect = result.indirect_effects ?? []
  if (indirect.length === 0) return <p className="hint">{t('res.med.none')}</p>

  const med = boot?.mediation ?? []
  if (!boot || med.length === 0) {
    return (
      <>
        <p className="hint">{t('res.med.hint')}</p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th className="text">{t('res.med.route')}</th>
                <th>{t('res.med.indirect')}</th>
              </tr>
            </thead>
            <tbody>
              {indirect.map((e) => (
                <tr key={e.route}>
                  <td className="text">{route(e.from, e.through, e.to)}</td>
                  <td>{fmt(e.effect)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <TotalTable result={result} boot={null} />
      </>
    )
  }

  const bi = new Map((boot.indirect ?? []).map((r) => [r.route, r]))
  return (
    <>
      <p className="hint">{t('res.med.hintBoot')}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th className="text">{t('res.med.route')}</th>
              <th>{t('res.med.indirect')}</th>
              <th>t</th>
              <th>p</th>
              <th>{t('res.boot.ci')}</th>
              <th>{t('res.med.direct')}</th>
              <th className="text wrap">{t('res.med.type')}</th>
            </tr>
          </thead>
          <tbody>
            {med.map((m) => {
              const b = bi.get(m.route)
              return (
                <tr key={m.route} className={m.indirect_significant ? 'sig' : undefined}>
                  <td className="text wrap">{route(m.from, m.through, m.to)}</td>
                  <td>{fmt(m.indirect)}</td>
                  <td>{fmt(b?.t)}</td>
                  <td>{fmtP(b?.p)}</td>
                  <td>{b ? `[${fmt(b.ci_lower)}; ${fmt(b.ci_upper)}]` : '–'}</td>
                  <td>{m.direct === null ? '–' : fmt(m.direct)}</td>
                  <td className="text wrap">{t(`res.med.kind.${m.type}`)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <TotalTable result={result} boot={boot} />
    </>
  )
}

function TotalTable({ result, boot }: Props) {
  const rows = result.total_effects ?? []
  if (rows.length === 0) return null
  const bt = new Map((boot?.total_effects ?? []).map((r) => [`${r.from}->${r.to}`, r]))
  return (
    <>
      <h3>{t('res.med.total')}</h3>
      <p className="hint">{t('res.med.totalHint')}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th className="text">{t('res.med.relation')}</th>
              <th>{t('res.med.direct')}</th>
              <th>{t('res.med.totalIndirect')}</th>
              <th>{t('res.med.total')}</th>
              {boot && (
                <>
                  <th>t</th>
                  <th>p</th>
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const b = bt.get(`${r.from}->${r.to}`)
              return (
                <tr key={`${r.from}->${r.to}`} className={b?.p != null && b.p < 0.05 ? 'sig' : undefined}>
                  <td className="text">
                    {r.from} → {r.to}
                  </td>
                  <td>{r.direct ? fmt(r.direct) : '–'}</td>
                  <td>{r.indirect ? fmt(r.indirect) : '–'}</td>
                  <td>{fmt(r.total)}</td>
                  {boot && (
                    <>
                      <td>{fmt(b?.t)}</td>
                      <td>{fmtP(b?.p)}</td>
                    </>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </>
  )
}
