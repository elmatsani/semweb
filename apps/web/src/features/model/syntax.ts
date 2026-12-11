import type { ModelSpec } from '../../api/types'

/** Ubah model JSON menjadi sintaks teks (sama dengan ModelSpec.to_syntax di mesin). */
export function specToSyntax(spec: ModelSpec): string {
  const lines = ['# outer model']
  for (const c of spec.constructs) {
    if (!c.name) continue
    const op = c.mode === 'formative' ? '<~' : '=~'
    lines.push(`${c.name} ${op} ${c.indicators.join(' + ')}`)
  }
  lines.push('# inner model')
  const targets = spec.constructs.map((c) => c.name).filter((n) => spec.paths.some((p) => p.to === n))
  for (const target of targets) {
    const sources = spec.constructs
      .map((c) => c.name)
      .filter((n) => spec.paths.some((p) => p.to === target && p.from === n))
    lines.push(`${target} ~ ${sources.join(' + ')}`)
  }
  return lines.join('\n')
}

export const emptySpec: ModelSpec = { constructs: [], paths: [] }
