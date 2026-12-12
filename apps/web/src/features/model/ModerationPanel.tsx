import { useState } from 'react'
import type { InteractionMethod, ModelSpec } from '../../api/types'
import { t } from '../../i18n'
import { interactionName } from './syntax'

type Props = { spec: ModelSpec; onChange: (s: ModelSpec) => void }

/** Tambah/hapus efek moderasi: M memoderasi pengaruh X terhadap Y. */
export function ModerationPanel({ spec, onChange }: Props) {
  const names = spec.constructs.map((c) => c.name).filter(Boolean)
  const [iv, setIv] = useState('')
  const [mod, setMod] = useState('')
  const [target, setTarget] = useState('')
  const [method, setMethod] = useState<InteractionMethod>('two_stage')
  const interactions = spec.interactions ?? []
  const ready = iv && mod && target && new Set([iv, mod, target]).size === 3

  function add() {
    if (!ready) return
    const item = { iv, moderator: mod, method }
    const name = interactionName(item)
    const paths = [...spec.paths]
    for (const from of [iv, mod, name]) {
      if (!paths.some((p) => p.from === from && p.to === target)) paths.push({ from, to: target })
    }
    const others = interactions.filter((i) => interactionName(i) !== name)
    onChange({ ...spec, paths, interactions: [...others, item] })
  }

  function remove(name: string) {
    onChange({
      ...spec,
      interactions: interactions.filter((i) => interactionName(i) !== name),
      paths: spec.paths.filter((p) => p.from !== name),
    })
  }

  function setItemMethod(name: string, m: InteractionMethod) {
    onChange({
      ...spec,
      interactions: interactions.map((i) => (interactionName(i) === name ? { ...i, method: m } : i)),
    })
  }

  const select = (value: string, set: (v: string) => void, label: string) => (
    <select aria-label={label} value={value} onChange={(e) => set(e.target.value)}>
      <option value="">{label}</option>
      {names.map((n) => (
        <option key={n}>{n}</option>
      ))}
    </select>
  )

  return (
    <details className="moderation" open={interactions.length > 0}>
      <summary>
        <strong>{t('mod.title')}</strong> <span className="hint">{t('mod.summary')}</span>
      </summary>
      <p className="hint">{t('mod.hint')}</p>
      {interactions.length > 0 && (
        <ul className="moderation-list">
          {interactions.map((i) => {
            const name = interactionName(i)
            const targets = spec.paths.filter((p) => p.from === name).map((p) => p.to)
            return (
              <li key={name}>
                {t('mod.item', { mod: i.moderator, iv: i.iv, target: targets.join(', ') || '?' })}{' '}
                <select
                  aria-label={t('mod.method')}
                  value={i.method}
                  onChange={(e) => setItemMethod(name, e.target.value as InteractionMethod)}
                >
                  <option value="two_stage">{t('mod.method.two_stage')}</option>
                  <option value="product_indicator">{t('mod.method.product_indicator')}</option>
                </select>{' '}
                <button className="link" onClick={() => remove(name)}>
                  {t('common.delete')}
                </button>
              </li>
            )
          })}
        </ul>
      )}
      <div className="row">
        {select(mod, setMod, t('mod.moderator'))}
        <span>{t('mod.moderates')}</span>
        {select(iv, setIv, t('mod.iv'))}
        →
        {select(target, setTarget, t('mod.target'))}
        <select aria-label={t('mod.method')} value={method} onChange={(e) => setMethod(e.target.value as InteractionMethod)}>
          <option value="two_stage">{t('mod.method.two_stage')}</option>
          <option value="product_indicator">{t('mod.method.product_indicator')}</option>
        </select>
        <button onClick={add} disabled={!ready}>
          {t('mod.add')}
        </button>
      </div>
    </details>
  )
}
