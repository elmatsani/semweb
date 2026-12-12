import { useEffect, useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { ConstructSpec, ModelSpec } from '../../api/types'
import { Messages } from '../../components/Messages'
import { StepHeading } from '../../components/StepHeading'
import { t } from '../../i18n'
import { ModeSelect, ModelDiagram } from './diagram/ModelDiagram'
import type { Layout } from './diagram/layout'
import { ModerationPanel } from './ModerationPanel'
import { pruneInteractions, renameConstruct, specToSyntax } from './syntax'

type Props = {
  columns: string[]
  datasetId: string | null
  spec: ModelSpec
  onChange: (s: ModelSpec) => void
  onValidity: (valid: boolean) => void
  layout: Layout
  onLayout: (l: Layout) => void
}

const EXAMPLE = `# outer model (reflektif)
Kepuasan  =~ KP1 + KP2 + KP3
Loyalitas =~ LY1 + LY2 + LY3
# inner model
Loyalitas ~ Kepuasan`

type Mode = 'diagram' | 'form' | 'syntax'

export function ModelStep({ columns, datasetId, spec, onChange: setSpec, onValidity, layout, onLayout }: Props) {
  const onChange = (s: ModelSpec) => setSpec(pruneInteractions(s))
  const [mode, setMode] = useState<Mode>('diagram')
  const [text, setText] = useState('')
  const [syntaxErrors, setSyntaxErrors] = useState<string[]>([])
  const [problems, setProblems] = useState<string[]>([])
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')

  // Validasi di server setiap model berubah (ditunda sebentar).
  useEffect(() => {
    if (!spec.constructs.length) return
    const handle = setTimeout(() => {
      api
        .validate(spec, datasetId ?? undefined)
        .then((v) => {
          setProblems(v.problems)
          onValidity(v.valid)
        })
        .catch((e) => setProblems(e instanceof ApiError ? e.messages : [String(e)]))
    }, 300)
    return () => clearTimeout(handle)
  }, [spec, datasetId, onValidity])

  const used = new Map<string, string>()
  spec.constructs.forEach((c) => c.indicators.forEach((i) => used.set(i, c.name)))
  const names = spec.constructs.map((c) => c.name).filter(Boolean)

  function update(idx: number, patch: Partial<ConstructSpec>) {
    const old = spec.constructs[idx]
    let next: ModelSpec = spec
    if (patch.name !== undefined && patch.name !== old.name) next = renameConstruct(spec, old.name, patch.name)
    onChange({ ...next, constructs: next.constructs.map((c, i) => (i === idx ? { ...c, ...patch } : c)) })
  }

  function addConstruct() {
    const base = t('model.newConstruct')
    let n = spec.constructs.length + 1
    while (names.includes(`${base}${n}`)) n++
    onChange({ ...spec, constructs: [...spec.constructs, { name: `${base}${n}`, mode: 'reflective', indicators: [] }] })
  }

  function removeConstruct(idx: number) {
    const name = spec.constructs[idx].name
    onChange({
      ...spec,
      constructs: spec.constructs.filter((_, i) => i !== idx),
      paths: spec.paths.filter((p) => p.from !== name && p.to !== name),
    })
  }

  function toggleIndicator(idx: number, col: string) {
    const c = spec.constructs[idx]
    const indicators = c.indicators.includes(col)
      ? c.indicators.filter((i) => i !== col)
      : [...c.indicators, col]
    update(idx, { indicators })
  }

  function addPath() {
    if (!from || !to || from === to) return
    if (spec.paths.some((p) => p.from === from && p.to === to)) return
    onChange({ ...spec, paths: [...spec.paths, { from, to }] })
  }

  async function applySyntax() {
    setSyntaxErrors([])
    try {
      const r = await api.parseSyntax(text)
      onChange(r.spec)
    } catch (e) {
      setSyntaxErrors(e instanceof ApiError ? e.messages : [String(e)])
    }
  }

  function switchTo(m: Mode) {
    if (m === 'syntax') setText(spec.constructs.length ? specToSyntax(spec) : EXAMPLE)
    setSyntaxErrors([])
    setMode(m)
  }

  return (
    <section className="card step" id="step-model">
      <StepHeading n={2} title={t('model.title')} hint={t('model.stepHint')} />
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={mode === 'diagram'} onClick={() => switchTo('diagram')}>
          {t('model.tab.diagram')}
        </button>
        <button role="tab" aria-selected={mode === 'form'} onClick={() => switchTo('form')}>
          {t('model.tab.form')}
        </button>
        <button role="tab" aria-selected={mode === 'syntax'} onClick={() => switchTo('syntax')}>
          {t('model.tab.syntax')}
        </button>
      </div>

      {mode === 'diagram' ? (
        <ModelDiagram
          spec={spec}
          layout={layout}
          onLayout={onLayout}
          onChange={onChange}
          columns={columns}
        />
      ) : mode === 'form' ? (
        <>
          <h3>{t('model.outer')}</h3>
          {spec.constructs.map((c, idx) => (
            <div className="construct" key={idx}>
              <div className="row">
                <input
                  aria-label={t('model.constructName')}
                  value={c.name}
                  onChange={(e) => update(idx, { name: e.target.value.replace(/\s/g, '_') })}
                />
                <ModeSelect value={c.mode} onChange={(m) => update(idx, { mode: m })} />
                <button className="link" onClick={() => removeConstruct(idx)}>
                  {t('common.delete')}
                </button>
              </div>
              <div className="chips">
                {columns
                  .filter((col) => !used.has(col) || used.get(col) === c.name)
                  .map((col) => (
                    <label key={col} className={c.indicators.includes(col) ? 'chip on' : 'chip'}>
                      <input
                        type="checkbox"
                        checked={c.indicators.includes(col)}
                        onChange={() => toggleIndicator(idx, col)}
                      />
                      {col}
                    </label>
                  ))}
                {!columns.length && <span className="hint">{t('model.noData')}</span>}
              </div>
              {names.length > 2 && (
                <div className="chips">
                  <span className="hint small">{t('model.dimensions')}</span>
                  {names
                    .filter((n) => n !== c.name && (!used.has(n) || used.get(n) === c.name))
                    .map((n) => (
                      <label key={n} className={c.indicators.includes(n) ? 'chip on' : 'chip'}>
                        <input
                          type="checkbox"
                          checked={c.indicators.includes(n)}
                          onChange={() => toggleIndicator(idx, n)}
                        />
                        {n}
                      </label>
                    ))}
                </div>
              )}
            </div>
          ))}
          <button onClick={addConstruct}>{t('model.addConstruct')}</button>

          <h3>{t('model.inner')}</h3>
          <ul className="paths">
            {spec.paths.map((p) => (
              <li key={`${p.from}->${p.to}`}>
                {p.from} → {p.to}{' '}
                <button
                  className="link"
                  onClick={() =>
                    onChange({ ...spec, paths: spec.paths.filter((q) => q !== p) })
                  }
                >
                  {t('common.delete')}
                </button>
              </li>
            ))}
          </ul>
          <div className="row">
            <select aria-label={t('model.from')} value={from} onChange={(e) => setFrom(e.target.value)}>
              <option value="">{t('model.from')}</option>
              {names.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
            →
            <select aria-label={t('model.to')} value={to} onChange={(e) => setTo(e.target.value)}>
              <option value="">{t('model.to')}</option>
              {names.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
            <button onClick={addPath} disabled={!from || !to || from === to}>
              {t('model.addPath')}
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="hint">{t('model.syntaxHint')}</p>
          <textarea
            rows={12}
            spellCheck={false}
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-label={t('model.tab.syntax')}
          />
          <button onClick={() => void applySyntax()}>{t('model.applySyntax')}</button>
          <Messages kind="error" items={syntaxErrors} />
        </>
      )}

      {spec.constructs.length > 1 && <ModerationPanel spec={spec} onChange={onChange} />}

      {spec.constructs.length > 0 &&
        (problems.length ? (
          <Messages kind="warning" items={problems} />
        ) : (
          <p className="ok">{t('model.valid')}</p>
        ))}
    </section>
  )
}
