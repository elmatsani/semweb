import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Connection,
  type EdgeChange,
  type NodeChange,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useEffect, useMemo, useRef, useState, type DragEvent } from 'react'
import type { ConstructSpec, ModelSpec } from '../../../api/types'
import { fmt, fmtP } from '../../../components/format'
import { t } from '../../../i18n'
import {
  autoLayout,
  completeLayout,
  CONSTRUCT_H,
  CONSTRUCT_W,
  higherOrder,
  indicatorPosition,
  indicatorSide,
  pathKey,
  prefixOf,
  uniqueName,
  type Layout,
  type Side,
  type XY,
} from './layout'
import {
  ConstructView,
  FloatingEdge,
  IndicatorView,
  type DiagramNode,
  type FloatEdge,
} from './parts'
import { interactionName, renameConstruct, withInteractionNodes } from '../syntax'

const nodeTypes = { construct: ConstructView, indicator: IndicatorView }
const edgeTypes = { float: FloatingEdge }

/** Angka hasil yang ditampilkan di atas diagram (mode baca saja). */
export type DiagramValues = {
  r2: Record<string, number>
  paths: Record<string, { coef: number; p?: number | null }>
  loadings: Record<string, number>
  /** Outer weight; dipakai sebagai label indikator konstruk formatif. */
  weights?: Record<string, number>
}

type Props = {
  spec: ModelSpec
  layout: Layout
  onLayout: (l: Layout) => void
  /** Tanpa onChange, diagram hanya untuk dilihat. */
  onChange?: (s: ModelSpec) => void
  columns?: string[]
  values?: DiagramValues
  height?: number
}

const SIDES: (Side | undefined)[] = [undefined, 'top', 'bottom', 'left', 'right']
const DRAG_TYPE = 'application/x-semweb-columns'
const ARROW = { type: MarkerType.ArrowClosed, width: 16, height: 16, color: '#475569' }

export function ModelDiagram(props: Props) {
  return (
    <ReactFlowProvider>
      <Diagram {...props} />
    </ReactFlowProvider>
  )
}

function Diagram({ spec: model, layout, onLayout, onChange, columns = [], values, height = 520 }: Props) {
  const readOnly = !onChange
  // Konstruk interaksi (moderasi) ikut digambar sebagai elips tanpa indikator.
  const spec = useMemo(() => withInteractionNodes(model), [model])
  const interactions = useMemo(
    () => new Set([...(model.interactions ?? []).map(interactionName), ...spec.constructs.map((c) => c.name).filter((n) => n.includes('*'))]),
    [model, spec],
  )
  const flow = useReactFlow()
  const wrapper = useRef<HTMLDivElement>(null)
  const [measured, setMeasured] = useState<Record<string, { width: number; height: number }>>({})
  const [selected, setSelected] = useState<string | null>(null)
  const [dropOn, setDropOn] = useState<string | null>(null)
  const [menu, setMenu] = useState<{ name: string; x: number; y: number } | null>(null)

  // Konstruk orde tinggi: dimensinya digambar sebagai panah antar konstruk, bukan indikator.
  const hoc = useMemo(() => higherOrder(spec), [spec])
  const dimOf = useMemo(() => {
    const m = new Map<string, string>()
    hoc.forEach((dims, h) => dims.forEach((d) => m.set(d, h)))
    return m
  }, [hoc])
  const full = useMemo(() => completeLayout(spec, layout), [spec, layout])
  useEffect(() => {
    if (full !== layout) onLayout(full)
  }, [full, layout, onLayout])

  // Paskan tampilan saat jumlah konstruk berubah drastis (mis. sintaks diterapkan).
  const count = spec.constructs.length
  const lastCount = useRef(count)
  useEffect(() => {
    if (Math.abs(count - lastCount.current) > 1) {
      setTimeout(() => void flow.fitView({ padding: 0.15, maxZoom: 1, duration: 200 }), 50)
    }
    lastCount.current = count
  }, [count, flow])

  const owner = useMemo(() => {
    const m = new Map<string, string>()
    spec.constructs.forEach((c) => c.indicators.forEach((i) => m.set(i, c.name)))
    return m
  }, [spec])

  const nodes: DiagramNode[] = useMemo(() => {
    const out: DiagramNode[] = []
    for (const c of spec.constructs) {
      const pos = full[c.name] ?? { x: 0, y: 0 }
      const id = `c:${c.name}`
      const r2 = values?.r2[c.name]
      out.push({
        id,
        type: 'construct',
        position: pos,
        data: {
          label: interactions.has(c.name) ? c.name.replace('*', ' × ') : c.name,
          sub: r2 !== undefined ? `R² = ${fmt(r2)}` : undefined,
          interaction: interactions.has(c.name),
          higher: hoc.has(c.name),
          readOnly,
          dropTarget: dropOn === c.name,
        },
        selected: selected === id,
        measured: measured[id],
        deletable: !readOnly,
      })
      if (hoc.has(c.name)) continue
      const side = indicatorSide(spec, c.name, full)
      c.indicators.forEach((ind, i) => {
        const iid = `i:${ind}`
        const loading = c.mode === 'formative' ? undefined : values?.loadings[ind]
        out.push({
          id: iid,
          type: 'indicator',
          position: indicatorPosition(pos, side, i, c.indicators.length),
          data: { label: ind, warn: loading !== undefined && loading < 0.708 },
          draggable: false,
          selected: selected === iid,
          measured: measured[iid],
          deletable: !readOnly,
        })
      })
    }
    return out
  }, [spec, full, values, readOnly, dropOn, selected, measured, interactions, hoc])

  const edges: FloatEdge[] = useMemo(() => {
    const out: FloatEdge[] = []
    for (const c of spec.constructs) {
      for (const ind of c.indicators) {
        const formative = c.mode === 'formative'
        const loading = formative ? undefined : values?.loadings[ind]
        const weight = formative ? values?.weights?.[ind] : undefined
        const node = hoc.has(c.name) ? `c:${ind}` : `i:${ind}`
        out.push({
          id: `l:${c.name}:${ind}`,
          type: 'float',
          source: formative ? node : `c:${c.name}`,
          target: formative ? `c:${c.name}` : node,
          markerEnd: ARROW,
          selectable: false,
          deletable: false,
          data: {
            label: loading !== undefined ? fmt(loading) : weight !== undefined ? fmt(weight) : undefined,
            weak: loading !== undefined && loading < 0.708,
          },
          style: hoc.has(c.name) ? { strokeWidth: 2, strokeDasharray: '2 4' } : undefined,
        })
      }
    }
    for (const p of spec.paths) {
      const id = `p:${pathKey(p.from, p.to)}`
      const v = values?.paths[pathKey(p.from, p.to)]
      let label: string | undefined
      if (v) label = v.p != null ? `${fmt(v.coef)} (p ${fmtP(v.p)})` : fmt(v.coef)
      out.push({
        id,
        type: 'float',
        source: `c:${p.from}`,
        target: `c:${p.to}`,
        markerEnd: ARROW,
        selected: selected === id,
        deletable: !readOnly,
        data: { label, strong: v?.p != null && v.p < 0.05 },
        style: interactions.has(p.from) ? { strokeWidth: 2, strokeDasharray: '6 4' } : { strokeWidth: 2 },
      })
    }
    return out
  }, [spec, values, readOnly, selected, interactions, hoc])

  // ---- perubahan model ----

  const names = spec.constructs.map((c) => c.name)

  function emit(s: ModelSpec, l: Layout = full) {
    if (l !== full) onLayout(l)
    // Konstruk interaksi hanya untuk tampilan; efek moderasinya disimpan di `interactions`.
    const constructs = s.constructs.filter((c) => !(c.indicators.length === 0 && interactions.has(c.name)))
    onChange?.({ ...s, constructs, interactions: s.interactions ?? model.interactions })
  }

  function addIndicators(target: string | null, cols: string[], at?: XY) {
    if (target && interactions.has(target)) target = null
    const fresh = cols.filter((c) => !owner.has(c))
    if (!fresh.length && target === null) return
    if (target) {
      emit({
        ...spec,
        constructs: spec.constructs.map((c) =>
          c.name === target ? { ...c, indicators: [...c.indicators, ...fresh] } : c,
        ),
      })
      return
    }
    const prefixes = new Set(fresh.map(prefixOf))
    const base =
      prefixes.size === 1 && fresh.length > 1 ? [...prefixes][0] : fresh.length === 1 ? prefixOf(fresh[0]) : t('model.newConstruct')
    const name = uniqueName(base, names)
    const l = at ? { ...full, [name]: { x: at.x - CONSTRUCT_W / 2, y: at.y - CONSTRUCT_H / 2 } } : full
    emit(
      { ...spec, constructs: [...spec.constructs, { name, mode: 'reflective', indicators: fresh }] },
      l,
    )
    setSelected(`c:${name}`)
  }

  function addEmptyConstruct() {
    const name = uniqueName(`${t('model.newConstruct')}${spec.constructs.length + 1}`, names)
    emit({ ...spec, constructs: [...spec.constructs, { name, mode: 'reflective', indicators: [] }] })
    setSelected(`c:${name}`)
  }

  function removeConstruct(name: string) {
    const l = { ...full }
    delete l[name]
    emit(
      {
        constructs: spec.constructs.filter((c) => c.name !== name),
        paths: spec.paths.filter((p) => p.from !== name && p.to !== name),
      },
      l,
    )
    setSelected(null)
  }

  function removeIndicator(ind: string) {
    emit({
      ...spec,
      constructs: spec.constructs.map((c) => ({ ...c, indicators: c.indicators.filter((i) => i !== ind) })),
    })
  }

  /** Jadikan ``name`` dimensi konstruk orde tinggi ``target`` ('' = lepas, '+' = HOC baru). */
  function setDimension(name: string, target: string) {
    let constructs = spec.constructs.map((c) =>
      hoc.has(c.name) ? { ...c, indicators: c.indicators.filter((i) => i !== name) } : c,
    )
    let l = full
    if (target === '+') {
      const hocName = uniqueName(t('diagram.hocName'), names)
      const me = full[name] ?? { x: 0, y: 0 }
      constructs = [...constructs, { name: hocName, mode: 'reflective', indicators: [name] }]
      l = { ...full, [hocName]: { x: me.x + 260, y: me.y } }
      target = hocName
    } else if (target) {
      constructs = constructs.map((c) => (c.name === target ? { ...c, indicators: [...c.indicators, name] } : c))
    }
    // Dimensi tidak punya jalur sendiri: jalurnya dipindah ke konstruk orde tinggi.
    const paths = target
      ? spec.paths
          .map((p) => ({ from: p.from === name ? target : p.from, to: p.to === name ? target : p.to }))
          .filter((p, i, all) => p.from !== p.to && all.findIndex((q) => q.from === p.from && q.to === p.to) === i)
      : spec.paths
    emit({ ...spec, constructs, paths }, l)
  }

  function removePath(from: string, to: string) {
    emit({ ...spec, paths: spec.paths.filter((p) => !(p.from === from && p.to === to)) })
    setSelected(null)
  }

  function rename(old: string, next: string) {
    const name = next.trim().replace(/\s+/g, '_')
    if (!name || name === old) return
    if (names.includes(name)) return
    const l: Layout = {}
    for (const [k, v] of Object.entries(full)) l[k === old ? name : k] = v
    emit(renameConstruct(model, old, name), l)
    setSelected(`c:${name}`)
  }

  function onConnect(c: Connection) {
    const from = c.source.slice(2)
    const to = c.target.slice(2)
    if (!c.source.startsWith('c:') || !c.target.startsWith('c:') || from === to) return
    if (spec.paths.some((p) => p.from === from && p.to === to)) return
    if (interactions.has(to)) return
    emit({ ...spec, paths: [...spec.paths, { from, to }] })
  }

  function onNodesChange(changes: Iterable<NodeChange<DiagramNode>>) {
    let l = full
    const dims: Record<string, { width: number; height: number }> = {}
    for (const ch of changes) {
      if (ch.type === 'position' && ch.position && ch.id.startsWith('c:')) {
        const name = ch.id.slice(2)
        l = { ...l, [name]: { ...l[name], ...ch.position } }
      } else if (ch.type === 'dimensions' && ch.dimensions) {
        dims[ch.id] = ch.dimensions
      } else if (ch.type === 'select') {
        setSelected((cur) => (ch.selected ? ch.id : cur === ch.id ? null : cur))
      }
    }
    if (Object.keys(dims).length) setMeasured((m) => ({ ...m, ...dims }))
    if (l !== full) onLayout(l)
  }

  function onEdgesChange(changes: Iterable<EdgeChange<FloatEdge>>) {
    for (const ch of changes) {
      if (ch.type === 'select') setSelected((cur) => (ch.selected ? ch.id : cur === ch.id ? null : cur))
    }
  }

  function onDelete({ nodes: ns, edges: es }: { nodes: DiagramNode[]; edges: FloatEdge[] }) {
    const gone = new Set(ns.filter((n) => n.id.startsWith('c:')).map((n) => n.id.slice(2)))
    const goneInd = new Set(ns.filter((n) => n.id.startsWith('i:')).map((n) => n.id.slice(2)))
    const gonePaths = new Set(es.filter((e) => e.id.startsWith('p:')).map((e) => e.id.slice(2)))
    const l = { ...full }
    gone.forEach((n) => delete l[n])
    emit(
      {
        constructs: spec.constructs
          .filter((c) => !gone.has(c.name))
          .map((c) => ({ ...c, indicators: c.indicators.filter((i) => !goneInd.has(i)) })),
        paths: spec.paths.filter(
          (p) => !gone.has(p.from) && !gone.has(p.to) && !gonePaths.has(pathKey(p.from, p.to)),
        ),
      },
      l,
    )
    setSelected(null)
  }

  // ---- seret kolom dari daftar ke kanvas ----

  function constructAt(pt: XY): string | null {
    for (const c of spec.constructs) {
      const p = full[c.name]
      if (!p) continue
      if (pt.x >= p.x && pt.x <= p.x + CONSTRUCT_W && pt.y >= p.y && pt.y <= p.y + CONSTRUCT_H) {
        return c.name
      }
    }
    return null
  }

  function onDragOver(e: DragEvent) {
    if (!e.dataTransfer.types.includes(DRAG_TYPE)) return
    e.preventDefault()
    e.dataTransfer.dropEffect = 'copy'
    const hit = constructAt(flow.screenToFlowPosition({ x: e.clientX, y: e.clientY }))
    if (hit !== dropOn) setDropOn(hit)
  }

  function onDrop(e: DragEvent) {
    const raw = e.dataTransfer.getData(DRAG_TYPE)
    setDropOn(null)
    if (!raw) return
    e.preventDefault()
    const pt = flow.screenToFlowPosition({ x: e.clientX, y: e.clientY })
    addIndicators(constructAt(pt), JSON.parse(raw) as string[], pt)
  }

  // ---- panel samping ----

  const free = columns.filter((c) => !owner.has(c))
  const groups = new Map<string, string[]>()
  free.forEach((c) => groups.set(prefixOf(c), [...(groups.get(prefixOf(c)) ?? []), c]))
  const selConstruct = selected?.startsWith('c:')
    ? spec.constructs.find((c) => `c:${c.name}` === selected && !interactions.has(c.name))
    : undefined
  const selPath = selected?.startsWith('p:') ? spec.paths.find((p) => `p:${pathKey(p.from, p.to)}` === selected) : undefined
  const selIndicator = selected?.startsWith('i:') ? selected.slice(2) : undefined

  function dragStart(e: DragEvent, cols: string[]) {
    e.dataTransfer.setData(DRAG_TYPE, JSON.stringify(cols))
    e.dataTransfer.effectAllowed = 'copy'
  }

  function setSide(name: string, side: Side | undefined) {
    const cur = full[name]
    if (!cur) return
    const next = { x: cur.x, y: cur.y, ...(side ? { side } : {}) }
    onLayout({ ...full, [name]: next })
    setMenu(null)
  }

  function tidy() {
    const l = autoLayout(spec)
    // Pilihan sisi indikator dari pengguna tetap dipertahankan.
    for (const [k, v] of Object.entries(full)) if (v.side && l[k]) l[k] = { ...l[k], side: v.side }
    onLayout(l)
    setTimeout(() => void flow.fitView({ padding: 0.15, maxZoom: 1, duration: 200 }), 50)
  }

  const canvas = (
    <div
      className="diagram-canvas"
      style={{ height }}
      ref={wrapper}
      onDragOver={readOnly ? undefined : onDragOver}
      onDragLeave={() => setDropOn(null)}
      onDrop={readOnly ? undefined : onDrop}
    >
      <ReactFlow<DiagramNode, FloatEdge>
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onDelete={onDelete}
        onPaneClick={() => {
          setSelected(null)
          setMenu(null)
        }}
        onNodeContextMenu={(e, node) => {
          // Klik kanan pada elips atau pada salah satu kotak indikatornya.
          const name = node.id.startsWith('c:') ? node.id.slice(2) : owner.get(node.id.slice(2))
          if (!name) return
          e.preventDefault()
          const box = wrapper.current?.getBoundingClientRect()
          if (!readOnly) setSelected(`c:${name}`)
          setMenu({ name, x: e.clientX - (box?.left ?? 0), y: e.clientY - (box?.top ?? 0) })
        }}
        // Tanpa handler klik, React Flow mematikan pointer event node pada mode baca saja,
        // sehingga klik kanan jatuh ke menu bawaan browser.
        onNodeClick={() => setMenu(null)}
        onPaneContextMenu={(e) => {
          e.preventDefault()
          setMenu(null)
        }}
        onMoveStart={() => setMenu(null)}
        nodesDraggable={!readOnly}
        nodesConnectable={!readOnly}
        elementsSelectable={!readOnly}
        deleteKeyCode={readOnly ? null : ['Delete', 'Backspace']}
        fitView
        fitViewOptions={{ padding: 0.15, maxZoom: 1 }}
        minZoom={0.2}
        maxZoom={2}
        proOptions={{ hideAttribution: true }}
      >
        <Background gap={20} size={1} />
        <Controls showInteractive={false} />
      </ReactFlow>
      {!spec.constructs.length && <div className="diagram-empty">{t('diagram.empty')}</div>}
      {menu && (
        <div className="diagram-menu" style={{ left: menu.x, top: menu.y }} role="menu">
          <div className="diagram-menu-title">{t('diagram.side')}</div>
          {SIDES.map((side) => (
            <button
              key={side ?? 'auto'}
              role="menuitemradio"
              aria-checked={full[menu.name]?.side === side}
              onClick={() => setSide(menu.name, side)}
            >
              {t(`diagram.side.${side ?? 'auto'}`)}
            </button>
          ))}
        </div>
      )}
    </div>
  )

  if (readOnly) return canvas

  return (
    <div className="diagram">
      <aside className="diagram-side">
        <h4>{t('diagram.columns')}</h4>
        <p className="hint small">
          {selConstruct ? t('diagram.columnsHintSelected', { name: selConstruct.name }) : t('diagram.columnsHint')}
        </p>
        <div className="col-groups">
          {[...groups.entries()].map(([prefix, cols]) => (
            <div key={prefix} className="col-group">
              {cols.length > 1 && (
                <button
                  className="col-group-head"
                  draggable
                  onDragStart={(e) => dragStart(e, cols)}
                  onClick={() => addIndicators(selConstruct?.name ?? null, cols)}
                  title={t('diagram.groupTip')}
                >
                  {prefix} <span className="count">({cols.length})</span>
                </button>
              )}
              {cols.map((col) => (
                <button
                  key={col}
                  className="col-item"
                  draggable
                  onDragStart={(e) => dragStart(e, [col])}
                  onClick={() => addIndicators(selConstruct?.name ?? null, [col])}
                >
                  {col}
                </button>
              ))}
            </div>
          ))}
          {!columns.length && <p className="hint small">{t('model.noData')}</p>}
          {columns.length > 0 && !free.length && <p className="hint small">{t('diagram.allUsed')}</p>}
        </div>
        <button onClick={addEmptyConstruct}>{t('model.addConstruct')}</button>
        <button onClick={tidy} disabled={!spec.constructs.length}>
          {t('diagram.tidy')}
        </button>
      </aside>

      <div className="diagram-main">
        {canvas}
        <div className="diagram-panel">
          {selConstruct ? (
            <ConstructPanel
              key={selConstruct.name}
              name={selConstruct.name}
              indicators={selConstruct.indicators}
              taken={names}
              side={full[selConstruct.name]?.side}
              onSide={(sd) => setSide(selConstruct.name, sd)}
              onRename={(n) => rename(selConstruct.name, n)}
              mode={selConstruct.mode}
              onMode={(m) =>
                emit({
                  ...spec,
                  constructs: spec.constructs.map((c) => (c.name === selConstruct.name ? { ...c, mode: m } : c)),
                })
              }
              onRemoveIndicator={removeIndicator}
              onDelete={() => removeConstruct(selConstruct.name)}
              higher={hoc.has(selConstruct.name)}
              hocOptions={[...hoc.keys()].filter((h) => h !== selConstruct.name)}
              dimensionOf={dimOf.get(selConstruct.name) ?? ''}
              onDimensionOf={(h) => setDimension(selConstruct.name, h)}
            />
          ) : selPath ? (
            <div className="row">
              <strong>
                {selPath.from} → {selPath.to}
              </strong>
              <button className="link" onClick={() => removePath(selPath.from, selPath.to)}>
                {t('diagram.deletePath')}
              </button>
            </div>
          ) : selIndicator ? (
            <div className="row">
              <strong>{selIndicator}</strong>
              <span className="hint">{t('diagram.indicatorOf', { name: owner.get(selIndicator) ?? '' })}</span>
              <button
                className="link"
                onClick={() => {
                  removeIndicator(selIndicator)
                  setSelected(null)
                }}
              >
                {t('diagram.removeIndicator')}
              </button>
            </div>
          ) : (
            <p className="hint small">{t('diagram.help')}</p>
          )}
        </div>
      </div>
    </div>
  )
}

function ConstructPanel(p: {
  name: string
  indicators: string[]
  taken: string[]
  side: Side | undefined
  onSide: (s: Side | undefined) => void
  onRename: (n: string) => void
  mode: ConstructMode
  onMode: (m: ConstructMode) => void
  onRemoveIndicator: (i: string) => void
  onDelete: () => void
  higher: boolean
  hocOptions: string[]
  dimensionOf: string
  onDimensionOf: (h: string) => void
}) {
  const [draft, setDraft] = useState(p.name)
  const clean = draft.trim().replace(/\s+/g, '_')
  const clash = clean !== p.name && p.taken.includes(clean)
  const invalid = !/^[A-Za-z_][A-Za-z0-9_.]*$/.test(clean)
  const commit = () => {
    if (!clash && !invalid) p.onRename(clean)
    else setDraft(p.name)
  }
  return (
    <div>
      <div className="row">
        <input
          aria-label={t('model.constructName')}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => e.key === 'Enter' && commit()}
        />
        <ModeSelect value={p.mode} onChange={p.onMode} />
        <button className="link" onClick={p.onDelete}>
          {t('diagram.deleteConstruct')}
        </button>
      </div>
      <div className="row side-picker">
        <span className="hint small">{t('diagram.side')}:</span>
        {SIDES.map((sd) => (
          <button
            key={sd ?? 'auto'}
            className={p.side === sd ? 'small on' : 'small'}
            aria-pressed={p.side === sd}
            onClick={() => p.onSide(sd)}
          >
            {t(`diagram.side.${sd ?? 'auto'}`)}
          </button>
        ))}
      </div>
      {(clash || invalid) && <p className="hint bad-text">{clash ? t('diagram.nameTaken') : t('diagram.nameInvalid')}</p>}
      <div className="chips">
        {p.indicators.map((i) => (
          <span key={i} className="chip on">
            {i}
            <button className="chip-x" aria-label={`${t('common.delete')} ${i}`} onClick={() => p.onRemoveIndicator(i)}>
              ×
            </button>
          </span>
        ))}
        {!p.indicators.length && <span className="hint small">{t('diagram.noIndicators')}</span>}
      </div>
      {p.higher ? (
        <p className="hint small">{t('diagram.hocHint')}</p>
      ) : (
        <label className="row hoc-picker">
          <span className="hint small">{t('diagram.dimensionOf')}</span>
          <select value={p.dimensionOf} onChange={(e) => p.onDimensionOf(e.target.value)}>
            <option value="">{t('diagram.dimensionNone')}</option>
            {p.hocOptions.map((h) => (
              <option key={h} value={h}>
                {h}
              </option>
            ))}
            <option value="+">{t('diagram.dimensionNew')}</option>
          </select>
        </label>
      )}
    </div>
  )
}

type ConstructMode = ConstructSpec['mode']

/** Pilihan jenis konstruk: reflektif (Mode A) atau formatif (Mode B). */
export function ModeSelect({ value, onChange }: { value: ConstructMode; onChange: (m: ConstructMode) => void }) {
  return (
    <select
      aria-label={t('model.mode')}
      title={t('model.modeHint')}
      value={value}
      onChange={(e) => onChange(e.target.value as ConstructMode)}
    >
      <option value="reflective">{t('model.reflective')}</option>
      <option value="formative">{t('model.formative')}</option>
    </select>
  )
}
