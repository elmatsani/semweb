import { useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Analysis, IPMAResult } from '../../api/types'
import { fmt } from '../../components/format'
import { Messages } from '../../components/Messages'
import { t } from '../../i18n'

type Props = { analysis: Analysis; onAnalysis: (a: Analysis) => void }

const one = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 1, maximumFractionDigits: 1 })

/** Importance-Performance Map Analysis: dihitung atas permintaan, disimpan bersama hasil. */
export function IPMATab({ analysis, onAnalysis }: Props) {
  const r = analysis.result
  const ip = analysis.ipma ?? null
  const endogenous = r.r_squared.map((x) => x.construct)
  // Sasaran bawaan: konstruk endogen paling akhir (tidak memengaruhi konstruk lain).
  const last = endogenous.find((c) => !r.paths.some((p) => p.from === c)) ?? endogenous[0] ?? ''
  const [target, setTarget] = useState(ip?.target ?? last)
  const [scaleMin, setScaleMin] = useState<string>(ip?.scale_min != null ? String(ip.scale_min) : '')
  const [scaleMax, setScaleMax] = useState<string>(ip?.scale_max != null ? String(ip.scale_max) : '')
  const [level, setLevel] = useState<'constructs' | 'indicators'>('constructs')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<string[]>([])

  async function run() {
    setBusy(true)
    setErrors([])
    try {
      onAnalysis(
        await api.runIPMA(analysis.id, {
          target,
          scale_min: scaleMin === '' ? null : Number(scaleMin),
          scale_max: scaleMax === '' ? null : Number(scaleMax),
        }),
      )
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <p className="hint">{t('res.ipma.intro')}</p>
      <div className="form-grid">
        <label>
          {t('res.ipma.target')}
          <select value={target} onChange={(e) => setTarget(e.target.value)}>
            {endogenous.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t('res.ipma.scaleMin')}
          <input type="number" placeholder={t('res.ipma.auto')} value={scaleMin} onChange={(e) => setScaleMin(e.target.value)} />
        </label>
        <label>
          {t('res.ipma.scaleMax')}
          <input type="number" placeholder={t('res.ipma.auto')} value={scaleMax} onChange={(e) => setScaleMax(e.target.value)} />
        </label>
      </div>
      <p className="hint small">{t('res.ipma.scaleHint')}</p>
      <div className="row">
        <button className={ip ? undefined : 'primary'} disabled={busy || !target} onClick={() => void run()}>
          {busy ? t('res.pred.running') : ip ? t('res.pred.rerun') : t('res.ipma.run')}
        </button>
      </div>
      <Messages kind="error" items={errors} />

      {ip && (
        <>
          <Messages kind="warning" items={ip.warnings} />
          <p>
            {t('res.ipma.targetPerf', { target: ip.target, perf: one.format(ip.target_performance ?? 0) })}
          </p>
          <div className="row">
            {(['constructs', 'indicators'] as const).map((k) => (
              <button key={k} className={level === k ? 'primary small' : 'small'} onClick={() => setLevel(k)}>
                {t(`res.ipma.level.${k}`)}
              </button>
            ))}
          </div>
          <IPMAMap ip={ip} level={level} />
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {level === 'indicators' && <th className="text">{t('res.indicator')}</th>}
                  <th className="text">{t('res.construct')}</th>
                  <th>{t('res.ipma.importance')}</th>
                  <th>{t('res.ipma.performance')}</th>
                </tr>
              </thead>
              <tbody>
                {level === 'constructs'
                  ? ip.constructs.map((c) => (
                      <tr key={c.construct}>
                        <td className="text">{c.construct}</td>
                        <td>{fmt(c.importance)}</td>
                        <td>{one.format(c.performance ?? 0)}</td>
                      </tr>
                    ))
                  : ip.indicators.map((i) => (
                      <tr key={i.indicator}>
                        <td className="text">{i.indicator}</td>
                        <td className="text">{i.construct}</td>
                        <td>{fmt(i.importance)}</td>
                        <td>{one.format(i.performance ?? 0)}</td>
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

/** Peta kepentingan (x) - performa (y) dengan garis rata-rata sebagai pembagi kuadran. */
function IPMAMap({ ip, level }: { ip: IPMAResult; level: 'constructs' | 'indicators' }) {
  const pts =
    level === 'constructs'
      ? ip.constructs.map((c) => ({ label: c.construct, x: c.importance ?? 0, y: c.performance ?? 0 }))
      : ip.indicators.map((i) => ({ label: i.indicator, x: i.importance ?? 0, y: i.performance ?? 0 }))
  const W = 640
  const H = 380
  const m = { l: 56, r: 24, t: 20, b: 48 }
  const xStep = niceStep(Math.max(0.01, ...pts.map((p) => p.x)) * 1.1 / 4)
  const xMin = Math.min(0, Math.floor(Math.min(...pts.map((p) => p.x)) / xStep) * xStep)
  const xMax = Math.ceil((Math.max(0.01, ...pts.map((p) => p.x)) * 1.1) / xStep) * xStep
  const yMin = Math.max(0, Math.floor(Math.min(...pts.map((p) => p.y)) / 10) * 10 - 10)
  const yMax = Math.min(100, Math.floor(Math.max(...pts.map((p) => p.y)) / 10) * 10 + 10)
  const sx = (x: number) => m.l + ((x - xMin) / (xMax - xMin)) * (W - m.l - m.r)
  const sy = (y: number) => m.t + ((yMax - y) / (yMax - yMin || 1)) * (H - m.t - m.b)
  const mx = pts.reduce((s, p) => s + p.x, 0) / (pts.length || 1)
  const my = pts.reduce((s, p) => s + p.y, 0) / (pts.length || 1)
  const ticks = [0, 1, 2, 3, 4]
  const xTicks: number[] = []
  for (let v = xMin; v <= xMax + xStep / 2; v += xStep) xTicks.push(v)
  const showLabels = pts.length <= 15
  // Geser label yang bertumpuk ke bawah agar tetap terbaca.
  const placed: { x: number; y: number; w: number }[] = []
  const labelY = new Map<string, number>()
  for (const p of [...pts].sort((a, b) => b.y - a.y)) {
    const x = sx(p.x) + 9
    const w = p.label.length * 6.2
    let y = sy(p.y)
    while (placed.some((q) => Math.abs(q.y - y) < 13 && x < q.x + q.w && q.x < x + w)) y += 13
    placed.push({ x, y, w })
    labelY.set(p.label, y)
  }
  return (
    <svg className="ipma-map" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t('res.ipma.mapLabel')}>
      {ticks.map((k) => {
        const gy = yMin + ((yMax - yMin) * k) / 4
        return (
          <g key={k}>
            <line x1={m.l} x2={W - m.r} y1={sy(gy)} y2={sy(gy)} className="grid" />
            <text x={m.l - 6} y={sy(gy)} className="tick" textAnchor="end" dominantBaseline="middle">
              {Math.round(gy)}
            </text>
          </g>
        )
      })}
      {xTicks.map((gx) => (
        <text key={gx} x={sx(gx)} y={H - m.b + 16} className="tick" textAnchor="middle">
          {gx.toLocaleString('id-ID', { maximumFractionDigits: 3 })}
        </text>
      ))}
      <line x1={sx(mx)} x2={sx(mx)} y1={m.t} y2={H - m.b} className="mean" />
      <line x1={m.l} x2={W - m.r} y1={sy(my)} y2={sy(my)} className="mean" />
      <text x={W - m.r - 6} y={H - m.b - 8} className="quadrant" textAnchor="end">
        {t('res.ipma.priority')}
      </text>
      {pts.map((p) => (
        <g key={p.label} className="pt">
          <circle cx={sx(p.x)} cy={sy(p.y)} r={6} />
          <circle cx={sx(p.x)} cy={sy(p.y)} r={14} className="hit">
            <title>{`${p.label}: ${t('res.ipma.importance')} ${fmt(p.x)}, ${t('res.ipma.performance')} ${one.format(p.y)}`}</title>
          </circle>
          {showLabels && (
            <text x={sx(p.x) + 9} y={labelY.get(p.label)} dominantBaseline="middle" className="label">
              {p.label}
            </text>
          )}
        </g>
      ))}
      <text x={(m.l + W - m.r) / 2} y={H - 8} textAnchor="middle" className="axis">
        {t('res.ipma.importance')}
      </text>
      <text x={14} y={(m.t + H - m.b) / 2} textAnchor="middle" className="axis" transform={`rotate(-90 14 ${(m.t + H - m.b) / 2})`}>
        {t('res.ipma.performance')}
      </text>
    </svg>
  )
}

/** Langkah sumbu yang "bulat": 1, 2, 2,5, atau 5 × 10^k. */
function niceStep(raw: number): number {
  const p = 10 ** Math.floor(Math.log10(raw))
  const f = raw / p
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p
}
