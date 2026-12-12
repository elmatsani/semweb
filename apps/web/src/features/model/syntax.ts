import type { InteractionSpec, ModelSpec } from '../../api/types'

export const interactionName = (i: InteractionSpec) => `${i.iv}*${i.moderator}`

/** Ubah model JSON menjadi sintaks teks (sama dengan ModelSpec.to_syntax di mesin). */
export function specToSyntax(spec: ModelSpec): string {
  const lines = ['# outer model']
  for (const c of spec.constructs) {
    if (!c.name) continue
    const op = c.mode === 'formative' ? '<~' : '=~'
    lines.push(`${c.name} ${op} ${c.indicators.join(' + ')}`)
  }
  lines.push('# inner model')
  const all = [...spec.constructs.map((c) => c.name), ...(spec.interactions ?? []).map(interactionName)]
  const targets = all.filter((n) => spec.paths.some((p) => p.to === n))
  for (const target of targets) {
    const sources = all.filter((n) => spec.paths.some((p) => p.to === target && p.from === n))
    lines.push(`${target} ~ ${sources.join(' + ')}`)
  }
  for (const i of spec.interactions ?? []) {
    if (i.method !== 'two_stage') lines.push(`${interactionName(i)} := ${i.method}`)
  }
  return lines.join('\n')
}

export const emptySpec: ModelSpec = { constructs: [], paths: [] }

/**
 * Rapikan efek moderasi setelah model diubah: buang moderasi yang konstruknya sudah tidak
 * ada atau yang tidak lagi punya jalur, beserta jalur yang merujuk moderasi yang hilang.
 */
export function pruneInteractions(spec: ModelSpec): ModelSpec {
  if (!spec.interactions?.length) return spec
  const names = new Set(spec.constructs.map((c) => c.name))
  const kept = spec.interactions.filter(
    (i) => names.has(i.iv) && names.has(i.moderator) && spec.paths.some((p) => p.from === interactionName(i)),
  )
  const valid = new Set([...names, ...kept.map(interactionName)])
  const paths = spec.paths.filter((p) => valid.has(p.from) && valid.has(p.to))
  if (kept.length === spec.interactions.length && paths.length === spec.paths.length) return spec
  return { ...spec, interactions: kept, paths }
}

/** Ganti nama konstruk di seluruh model, termasuk jalur dan efek moderasi. */
export function renameConstruct(spec: ModelSpec, old: string, name: string): ModelSpec {
  const interactions = (spec.interactions ?? []).map((i) => ({
    ...i,
    iv: i.iv === old ? name : i.iv,
    moderator: i.moderator === old ? name : i.moderator,
  }))
  const map = new Map<string, string>([[old, name]])
  ;(spec.interactions ?? []).forEach((i, k) => map.set(interactionName(i), interactionName(interactions[k])))
  return {
    constructs: spec.constructs.map((c) => (c.name === old ? { ...c, name } : c)),
    paths: spec.paths.map((p) => ({ from: map.get(p.from) ?? p.from, to: map.get(p.to) ?? p.to })),
    interactions,
  }
}

/** Model untuk digambar: konstruk interaksi ditampilkan sebagai elips tanpa indikator. */
export function withInteractionNodes(spec: ModelSpec): ModelSpec {
  if (!spec.interactions?.length) return spec
  const names = new Set(spec.constructs.map((c) => c.name))
  const extra = spec.interactions
    .map(interactionName)
    .filter((n) => !names.has(n))
    .map((name) => ({ name, mode: 'reflective' as const, indicators: [] }))
  return { ...spec, constructs: [...spec.constructs, ...extra] }
}
