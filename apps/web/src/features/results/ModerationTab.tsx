import type { BootstrapResult, PLSResult, SimpleSlope } from '../../api/types'
import { fmt, fmtP } from '../../components/format'
import { formatNumber, t } from '../../i18n'

const LEVELS = [
  { key: 'low', color: '#b42318', dash: '7 5' },
  { key: 'mean', color: '#0f5ea8', dash: undefined },
  { key: 'high', color: '#15803d', dash: '2 4' },
] as const

const f2Label = (f2: number | null | undefined) =>
  f2 == null ? '–' : f2 >= 0.025 ? 'besar' : f2 >= 0.01 ? 'sedang' : f2 >= 0.005 ? 'kecil' : 'sangat kecil'

/** Grafik simple slope: Y menurut X pada moderator -1 SD, rata-rata, +1 SD. */
function SlopePlot({ s }: { s: SimpleSlope }) {
  const W = 520
  const H = 320
  const L = 56
  const R = 180
  const T = 28
  const B = 48
  const y = (k: 'low' | 'mean' | 'high', x: number) => s[`intercept_${k}`] + s[`slope_${k}`] * x
  const ys = LEVELS.flatMap((l) => [y(l.key, -1), y(l.key, 1)])
  const pad = Math.max(0.05, (Math.max(...ys) - Math.min(...ys)) * 0.1)
  const lo = Math.min(...ys) - pad
  const hi = Math.max(...ys) + pad
  const px = (x: number) => L + ((x + 1) / 2) * (W - L - R)
  const py = (v: number) => T + ((hi - v) / (hi - lo)) * (H - T - B)
  const ticks = [0, 1, 2, 3, 4].map((i) => lo + ((hi - lo) * i) / 4)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="slope-plot" role="img" aria-label={t('res.modr.slopes')}>
      {ticks.map((v) => (
        <g key={v}>
          <line x1={px(-1)} x2={px(1)} y1={py(v)} y2={py(v)} stroke="#e2e8f0" />
          <text x={px(-1) - 6} y={py(v)} textAnchor="end" dominantBaseline="middle" className="tick">
            {formatNumber(v, 2)}
          </text>
        </g>
      ))}
      {[-1, 0, 1].map((x) => (
        <g key={x}>
          <line x1={px(x)} x2={px(x)} y1={py(hi)} y2={py(lo)} stroke="#e2e8f0" />
          <text x={px(x)} y={py(lo) + 16} textAnchor="middle" className="tick">
            {x === 0 ? '0' : x < 0 ? '-1 SD' : '+1 SD'}
          </text>
        </g>
      ))}
      <rect x={px(-1)} y={py(hi)} width={px(1) - px(-1)} height={py(lo) - py(hi)} fill="none" stroke="#64748b" />
      {LEVELS.map((l) => (
        <line
          key={l.key}
          x1={px(-1)}
          y1={py(y(l.key, -1))}
          x2={px(1)}
          y2={py(y(l.key, 1))}
          stroke={l.color}
          strokeWidth={3}
          strokeDasharray={l.dash}
        />
      ))}
      <text x={(px(-1) + px(1)) / 2} y={H - 8} textAnchor="middle" className="axis">
        {s.iv}
      </text>
      <text x={px(-1)} y={T - 10} className="axis">
        {s.target}
      </text>
      <text x={W - R + 16} y={T + 4} className="axis">
        {s.moderator}:
      </text>
      {LEVELS.map((l, i) => (
        <g key={l.key} transform={`translate(${W - R + 16}, ${T + 26 + i * 22})`}>
          <line x1={0} x2={26} y1={0} y2={0} stroke={l.color} strokeWidth={3} strokeDasharray={l.dash} />
          <text x={32} y={0} dominantBaseline="middle" className="tick">
            {t(`res.modr.${l.key}`)} (b = {fmt(s[`slope_${l.key}`])})
          </text>
        </g>
      ))}
    </svg>
  )
}

type Props = { result: PLSResult; boot: BootstrapResult | null }

export function ModerationTab({ result, boot }: Props) {
  const slopes = result.simple_slopes ?? []
  const f2 = new Map((result.f_squared ?? []).map((f) => [`${f.from}->${f.to}`, f.f2]))
  const bp = new Map((boot?.paths ?? []).map((p) => [`${p.from}->${p.to}`, p]))
  return (
    <>
      <p className="hint">{t('res.modr.hint')}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th className="text">{t('res.modr.effect')}</th>
              <th>{t('res.modr.coef')}</th>
              <th>f²</th>
              <th className="text" />
              {boot && (
                <>
                  <th>t</th>
                  <th>p</th>
                  <th>{t('res.boot.ci')}</th>
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {slopes.map((s) => {
              const key = `${s.interaction}->${s.target}`
              const b = bp.get(key)
              return (
                <tr key={key} className={b?.p != null && b.p < 0.05 ? 'sig' : undefined}>
                  <td className="text">
                    {s.iv} × {s.moderator} → {s.target}
                  </td>
                  <td>{fmt(s.b_int)}</td>
                  <td>{fmt(f2.get(key))}</td>
                  <td className="text">{f2Label(f2.get(key))}</td>
                  {boot && (
                    <>
                      <td>{fmt(b?.t)}</td>
                      <td>{fmtP(b?.p)}</td>
                      <td>{b ? `[${fmt(b.ci_lower)}; ${fmt(b.ci_upper)}]` : '–'}</td>
                    </>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {slopes.map((s) => (
        <div key={`${s.interaction}->${s.target}`}>
          <h3>
            {t('res.modr.slopes')}: {s.moderator} × {s.iv} → {s.target}
          </h3>
          <p className="hint">{t('res.modr.slopeHint', { target: s.target, iv: s.iv, mod: s.moderator })}</p>
          <SlopePlot s={s} />
        </div>
      ))}
    </>
  )
}
