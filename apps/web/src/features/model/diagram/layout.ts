import type { ModelSpec } from '../../../api/types'

export type XY = { x: number; y: number }
export type Side = 'left' | 'right' | 'top' | 'bottom'
/** Posisi konstruk (pojok kiri atas) dan, bila dipilih pengguna, sisi indikatornya. */
export type Placement = XY & { side?: Side }
/** Tata letak diagram, kunci = nama konstruk. */
export type Layout = Record<string, Placement>

export const CONSTRUCT_W = 140
export const CONSTRUCT_H = 68
export const INDICATOR_W = 76
export const INDICATOR_H = 30
const IND_GAP = 8
const IND_OFFSET = 64
const COL_W = 340
const ROW_H = 230

/** Konstruk orde tinggi (HOC): semua "indikatornya" adalah nama konstruk lain (dimensi). */
export function higherOrder(spec: ModelSpec): Map<string, string[]> {
  const names = new Set(spec.constructs.map((c) => c.name))
  const out = new Map<string, string[]>()
  for (const c of spec.constructs) {
    if (c.indicators.length && c.indicators.every((i) => names.has(i) && i !== c.name)) out.set(c.name, c.indicators)
  }
  return out
}

/** Model dengan hubungan dimensi -> HOC sebagai jalur, untuk keperluan tata letak saja. */
function withHocLinks(spec: ModelSpec): ModelSpec {
  const extra = [...higherOrder(spec)].flatMap(([h, dims]) => dims.map((d) => ({ from: d, to: h })))
  return extra.length ? { ...spec, paths: [...spec.paths, ...extra] } : spec
}

/** Kedalaman setiap konstruk: panjang jalur terpanjang dari konstruk eksogen. */
function depths(model: ModelSpec): Map<string, number> {
  const spec = withHocLinks(model)
  const names = spec.constructs.map((c) => c.name)
  const depth = new Map<string, number>(names.map((n) => [n, 0]))
  // Relaksasi berulang; model berjalur siklus dibatasi jumlah putaran.
  for (let round = 0; round < names.length; round++) {
    let changed = false
    for (const p of spec.paths) {
      const d = (depth.get(p.from) ?? 0) + 1
      if (depth.has(p.to) && d > (depth.get(p.to) ?? 0) && d < names.length) {
        depth.set(p.to, d)
        changed = true
      }
    }
    if (!changed) break
  }
  return depth
}

/** Tata letak otomatis berlapis: eksogen di kiri, endogen ke kanan. */
export function autoLayout(model: ModelSpec, keep: Layout = {}): Layout {
  const spec = withHocLinks(model)
  const depth = depths(model)
  const columns = new Map<number, string[]>()
  for (const c of spec.constructs) {
    const d = depth.get(c.name) ?? 0
    columns.set(d, [...(columns.get(d) ?? []), c.name])
  }
  const tallest = Math.max(1, ...[...columns.values()].map((v) => v.length))
  const out: Layout = {}
  for (const [d, names] of columns) {
    const top = ((tallest - names.length) * ROW_H) / 2
    names.forEach((n, i) => {
      out[n] = keep[n] ?? { x: 200 + d * COL_W, y: 60 + top + i * ROW_H }
    })
  }
  // Jalur yang melompati lapisan bisa tertutup konstruk di tengah: geser konstruk itu ke bawah.
  for (const p of spec.paths) {
    const a = out[p.from]
    const b = out[p.to]
    if (!a || !b || Math.abs(b.x - a.x) <= COL_W) continue
    for (const c of spec.constructs) {
      const m = out[c.name]
      if (keep[c.name] || c.name === p.from || c.name === p.to) continue
      if (m.x <= Math.min(a.x, b.x) || m.x >= Math.max(a.x, b.x)) continue
      const yOnLine = a.y + ((m.x - a.x) / (b.x - a.x)) * (b.y - a.y)
      if (Math.abs(yOnLine - m.y) < CONSTRUCT_H) out[c.name] = { ...m, y: m.y + ROW_H * 0.75 }
    }
  }
  return out
}

/** Lengkapi tata letak untuk konstruk baru tanpa memindahkan yang sudah ada. */
export function completeLayout(spec: ModelSpec, layout: Layout): Layout {
  const missing = spec.constructs.filter((c) => !layout[c.name])
  if (!missing.length) return layout
  if (missing.length === spec.constructs.length) return autoLayout(spec)
  const out = { ...layout }
  const maxY = Math.max(0, ...Object.values(layout).map((p) => p.y))
  missing.forEach((c, i) => {
    out[c.name] = { x: 200 + i * COL_W, y: maxY + ROW_H }
  })
  return out
}

/**
 * Sisi tempat indikator digambar: sisi yang paling jauh dari jalur ke konstruk lain.
 * Bila seri, eksogen di kiri, endogen akhir di kanan, perantara di atas.
 */
export function indicatorSide(model: ModelSpec, name: string, layout: Layout = {}): Side {
  const spec = withHocLinks(model)
  const hasIn = spec.paths.some((p) => p.to === name)
  const hasOut = spec.paths.some((p) => p.from === name)
  const preferred: Side = !hasIn ? 'left' : !hasOut ? 'right' : 'top'
  const me = layout[name]
  if (me?.side) return me.side
  if (!me) return preferred
  const dirs: { x: number; y: number }[] = []
  for (const p of spec.paths) {
    const other = p.from === name ? p.to : p.to === name ? p.from : null
    const o = other ? layout[other] : undefined
    if (!o) continue
    const dx = o.x - me.x
    const dy = o.y - me.y
    const len = Math.hypot(dx, dy)
    if (len > 0) dirs.push({ x: dx / len, y: dy / len })
  }
  const vec: Record<Side, [number, number]> = { left: [-1, 0], right: [1, 0], top: [0, -1], bottom: [0, 1] }
  const score = (s: Side) => Math.max(-1, ...dirs.map((d) => d.x * vec[s][0] + d.y * vec[s][1]))
  const order: Side[] = [preferred, ...(['left', 'right', 'top', 'bottom'] as Side[]).filter((s) => s !== preferred)]
  let best: Side = preferred
  for (const s of order) if (score(s) < score(best) - 0.05) best = s
  return best
}

/** Posisi (pojok kiri atas) indikator ke-i dari n di sekitar konstruk. */
export function indicatorPosition(c: XY, side: Side, i: number, n: number): XY {
  const cx = c.x + CONSTRUCT_W / 2
  const cy = c.y + CONSTRUCT_H / 2
  if (side === 'left' || side === 'right') {
    const total = n * INDICATOR_H + (n - 1) * IND_GAP
    const y = cy - total / 2 + i * (INDICATOR_H + IND_GAP)
    const x =
      side === 'left'
        ? c.x - IND_OFFSET - INDICATOR_W
        : c.x + CONSTRUCT_W + IND_OFFSET
    return { x, y }
  }
  const total = n * INDICATOR_W + (n - 1) * IND_GAP
  const x = cx - total / 2 + i * (INDICATOR_W + IND_GAP)
  const y =
    side === 'top' ? c.y - IND_OFFSET - INDICATOR_H : c.y + CONSTRUCT_H + IND_OFFSET
  return { x, y }
}

/** Kelompokkan kolom berdasarkan awalan huruf (KP1, KP2 -> KP). */
export function prefixOf(col: string): string {
  const m = /^(.*?)[_.\s-]?\d+$/.exec(col)
  return m && m[1] ? m[1] : col
}

/** Nama konstruk yang valid dan belum dipakai. */
export function uniqueName(base: string, taken: string[]): string {
  let clean = base.replace(/[^A-Za-z0-9_]/g, '_').replace(/^(\d)/, 'K_$1') || 'Konstruk'
  if (!taken.includes(clean)) return clean
  let n = 2
  while (taken.includes(`${clean}${n}`)) n++
  clean = `${clean}${n}`
  return clean
}

/** Kunci unik untuk jalur from -> to. */
export const pathKey = (from: string, to: string) => `${from}\u0000${to}`
