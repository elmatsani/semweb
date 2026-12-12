import {
  BaseEdge,
  Handle,
  Position,
  useConnection,
  useInternalNode,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import { t } from '../../../i18n'

export type ConstructData = {
  label: string
  /** Teks tambahan di dalam elips (mis. R²). */
  sub?: string
  readOnly?: boolean
  dropTarget?: boolean
  /** Konstruk interaksi (moderasi): digambar dengan garis putus-putus. */
  interaction?: boolean
  /** Konstruk orde tinggi: digambar dengan garis ganda. */
  higher?: boolean
}
export type IndicatorData = { label: string; warn?: boolean }
export type ConstructNode = Node<ConstructData, 'construct'>
export type IndicatorNode = Node<IndicatorData, 'indicator'>
export type DiagramNode = ConstructNode | IndicatorNode

export type FloatData = { label?: string; strong?: boolean; weak?: boolean }
export type FloatEdge = Edge<FloatData, 'float'>

export function ConstructView({ id, data, selected }: NodeProps<ConstructNode>) {
  const connection = useConnection()
  const connecting = connection.inProgress && connection.fromNode.id !== id
  const cls = [
    'construct-node',
    selected && 'selected',
    data.dropTarget && 'drop',
    data.interaction && 'interaction',
    data.higher && 'higher',
  ].filter(Boolean)
  return (
    <div className={cls.join(' ')} title={data.readOnly ? undefined : t('diagram.constructTip')}>
      {/* Saat menarik jalur, seluruh elips menjadi target agar mudah dilepas. */}
      <Handle
        className={connecting ? 'target-cover active' : 'target-cover'}
        type="target"
        position={Position.Left}
        isConnectable={!data.readOnly}
      />
      <Handle
        className={data.readOnly ? 'source-dot hidden-handle' : 'source-dot'}
        type="source"
        position={Position.Right}
        isConnectable={!data.readOnly}
      />
      <span className="construct-name">{data.label.replace(/_/g, '_\u200b')}</span>
      {data.sub && <span className="construct-sub">{data.sub}</span>}
    </div>
  )
}

export function IndicatorView({ data, selected }: NodeProps<IndicatorNode>) {
  const cls = ['indicator-node', selected && 'selected', data.warn && 'warn'].filter(Boolean)
  return (
    <div className={cls.join(' ')}>
      <Handle className="hidden-handle" type="target" position={Position.Left} isConnectable={false} />
      <Handle className="hidden-handle" type="source" position={Position.Right} isConnectable={false} />
      {data.label}
    </div>
  )
}

type Shape = { cx: number; cy: number; w: number; h: number; ellipse: boolean }

function shapeOf(node: ReturnType<typeof useInternalNode>): Shape | null {
  if (!node) return null
  const w = node.measured.width ?? 0
  const h = node.measured.height ?? 0
  const p = node.internals.positionAbsolute
  return { cx: p.x + w / 2, cy: p.y + h / 2, w, h, ellipse: node.type === 'construct' }
}

/** Titik pada tepi bentuk (elips atau persegi) ke arah (dx, dy). */
function border(s: Shape, dx: number, dy: number): { x: number; y: number } {
  const a = s.w / 2
  const b = s.h / 2
  if (dx === 0 && dy === 0) return { x: s.cx, y: s.cy }
  const k = s.ellipse
    ? 1 / Math.sqrt((dx * dx) / (a * a) + (dy * dy) / (b * b))
    : Math.min(dx ? a / Math.abs(dx) : Infinity, dy ? b / Math.abs(dy) : Infinity)
  return { x: s.cx + dx * k, y: s.cy + dy * k }
}

/** Garis lurus dari tepi ke tepi, seperti diagram jalur pada umumnya. */
export function FloatingEdge({ id, source, target, markerEnd, style, data, selected }: EdgeProps<FloatEdge>) {
  const s = shapeOf(useInternalNode(source))
  const tg = shapeOf(useInternalNode(target))
  if (!s || !tg || !s.w || !tg.w) return null
  const dx = tg.cx - s.cx
  const dy = tg.cy - s.cy
  const p1 = border(s, dx, dy)
  const p2 = border(tg, -dx, -dy)
  const path = `M ${p1.x},${p1.y} L ${p2.x},${p2.y}`
  const cls = ['float-edge', data?.strong && 'strong', data?.weak && 'weak', selected && 'selected']
  return (
    <BaseEdge
      id={id}
      path={path}
      markerEnd={markerEnd}
      style={style}
      className={cls.filter(Boolean).join(' ')}
      label={data?.label}
      labelX={(p1.x + p2.x) / 2}
      labelY={(p1.y + p2.y) / 2}
      labelShowBg
      labelBgPadding={[4, 2]}
      labelBgBorderRadius={3}
      labelStyle={{ fontSize: 12, fontWeight: data?.strong ? 700 : 400 }}
    />
  )
}
