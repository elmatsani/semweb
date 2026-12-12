import { useEffect, useMemo, useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Analysis, ModelReportInfo, ReportSection, ReportTemplate } from '../../api/types'
import { Messages } from '../../components/Messages'
import { t } from '../../i18n'

type Props = {
  analysis: Analysis
  layout: unknown
  info: ModelReportInfo
  onInfo: (i: ModelReportInfo) => void
}

type Hyp = ModelReportInfo['hypotheses'][number]

/** Isian Laporan Model (format OR TKPEKM): identitas, konstruk, hipotesis, dan narasi per bab. */
export function ModelReportTab({ analysis, layout, info, onInfo }: Props) {
  const r = analysis.result
  const [template, setTemplate] = useState<ReportTemplate | null>(null)
  const [busy, setBusy] = useState<'docx' | 'pdf' | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [open, setOpen] = useState<string | null>(null)
  const [drafting, setDrafting] = useState<string | null>(null)
  const [instruction, setInstruction] = useState<Record<string, string>>({})
  // Teks sebelum draf AI terakhir, agar bisa dikembalikan.
  const [undo, setUndo] = useState<Record<string, string>>({})
  const [draftNotes, setDraftNotes] = useState<Record<string, string[]>>({})

  useEffect(() => {
    api
      .reportTemplate()
      .then(setTemplate)
      .catch((e) => setErrors(e instanceof ApiError ? e.messages : [String(e)]))
  }, [])

  const interactions = useMemo(() => new Set((r.interactions ?? []).map((i) => i.name)), [r])
  const constructs = r.constructs.filter((c) => !interactions.has(c))

  // Baris konstruk dan hipotesis selalu mengikuti model hasil analisis; isian lama dipertahankan.
  const constructRows = constructs.map(
    (code) => info.constructs.find((c) => c.code === code) ?? { code, name: '', layer: '' },
  )
  const hypRows: Hyp[] = r.paths.map((p, k) => {
    const found = info.hypotheses.find((h) => h.from === p.from && h.to === p.to)
    return found ?? { label: info.hypotheses.length ? '' : `H${k + 1}`, from: p.from, to: p.to, sign: 'positif' }
  })

  const set = (patch: Partial<ModelReportInfo>) => onInfo({ ...info, ...patch })
  const setConstruct = (code: string, patch: Partial<{ name: string; layer: string }>) =>
    set({ constructs: constructRows.map((c) => (c.code === code ? { ...c, ...patch } : c)) })
  const setHyp = (k: number, patch: Partial<Hyp>) =>
    set({ hypotheses: hypRows.map((h, i) => (i === k ? { ...h, ...patch } : h)) })
  const setSection = (key: string, text: string) => set({ sections: { ...info.sections, [key]: text } })
  const setTeam = (k: number, patch: Partial<ModelReportInfo['team'][number]>) =>
    set({ team: info.team.map((m, i) => (i === k ? { ...m, ...patch } : m)) })

  async function download(format: 'docx' | 'pdf') {
    setBusy(format)
    setErrors([])
    try {
      await api.downloadModelReport(analysis.id, format, layout, payload())
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setBusy(null)
    }
  }

  function payload(): ModelReportInfo {
    return { ...info, constructs: constructRows, hypotheses: hypRows.filter((h) => h.label.trim() !== '') }
  }

  async function draft(key: string) {
    setDrafting(key)
    setDraftNotes({ ...draftNotes, [key]: [] })
    try {
      const d = await api.draftSection(analysis.id, key, instruction[key] ?? '', payload())
      setUndo({ ...undo, [key]: info.sections[key] ?? '' })
      setSection(key, d.text)
      setDraftNotes({ ...draftNotes, [key]: [t('mr.ai.review'), ...d.warnings] })
    } catch (e) {
      setDraftNotes({ ...draftNotes, [key]: e instanceof ApiError ? e.messages : [String(e)] })
    } finally {
      setDrafting(null)
    }
  }

  const filled = (s: ReportSection) => (info.sections[s.key] ?? '').trim() !== ''
  const allSections = template
    ? [...template.front, ...template.chapters.flatMap((c) => c.sections), ...template.back]
    : []
  const nFilled = allSections.filter(filled).length

  const sectionEditor = (s: ReportSection, chapter?: string) => {
    const label = s.title || chapter || s.key
    const isOpen = open === s.key
    return (
      <div key={s.key} className="report-section">
        <button type="button" className="link" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : s.key)}>
          {isOpen ? '▾' : '▸'} {label} {filled(s) ? <span className="ok">✓</span> : <span className="hint">{t('mr.empty')}</span>}
        </button>
        {isOpen && (
          <>
            <textarea
              rows={s.key === 'kata_kunci' ? 2 : 10}
              placeholder={s.hint}
              value={info.sections[s.key] ?? ''}
              onChange={(e) => setSection(s.key, e.target.value)}
            />
            {template?.ai_enabled && (
              <div className="row">
                <input
                  className="grow"
                  placeholder={t('mr.ai.instruction')}
                  value={instruction[s.key] ?? ''}
                  onChange={(e) => setInstruction({ ...instruction, [s.key]: e.target.value })}
                />
                <button className="small" disabled={drafting !== null} onClick={() => void draft(s.key)}>
                  {drafting === s.key
                    ? t('mr.ai.busy')
                    : filled(s)
                      ? t('mr.ai.improve')
                      : t('mr.ai.draft')}
                </button>
                {undo[s.key] !== undefined && (
                  <button
                    className="small"
                    onClick={() => {
                      setSection(s.key, undo[s.key])
                      const rest = { ...undo }
                      delete rest[s.key]
                      setUndo(rest)
                    }}
                  >
                    {t('mr.ai.undo')}
                  </button>
                )}
              </div>
            )}
            <Messages kind="warning" items={draftNotes[s.key] ?? []} />
          </>
        )}
      </div>
    )
  }

  return (
    <>
      <p className="hint">{t('mr.intro')}</p>
      {r.settings?.center_by && <p className="hint">{t('mr.within', { col: r.settings.center_by })}</p>}
      {!analysis.bootstrap && <Messages kind="warning" items={[t('mr.needBoot')]} />}
      <div className="row">
        <button className="primary" disabled={busy !== null} onClick={() => void download('docx')}>
          {busy === 'docx' ? t('res.reportBusy') : t('mr.docx')}
        </button>
        <button disabled={busy !== null} onClick={() => void download('pdf')}>
          {busy === 'pdf' ? t('res.reportBusy') : t('mr.pdf')}
        </button>
      </div>
      <Messages kind="error" items={errors} />

      <h3>{t('mr.identity')}</h3>
      <div className="form-grid">
        {(['title', 'program', 'organization', 'institution', 'year', 'city', 'date'] as const).map((k) => (
          <label key={k}>
            {t(`mr.f.${k}`)}
            <input value={info[k]} placeholder={t(`mr.p.${k}`)} onChange={(e) => set({ [k]: e.target.value })} />
          </label>
        ))}
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th className="text">{t('mr.role')}</th>
              <th className="text">{t('mr.name')}</th>
              <th className="text">{t('mr.affiliation')}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {info.team.map((m, k) => (
              <tr key={k}>
                <td className="text">
                  <input value={m.role} onChange={(e) => setTeam(k, { role: e.target.value })} />
                </td>
                <td className="text">
                  <input value={m.name} onChange={(e) => setTeam(k, { name: e.target.value })} />
                </td>
                <td className="text">
                  <input value={m.affiliation} onChange={(e) => setTeam(k, { affiliation: e.target.value })} />
                </td>
                <td>
                  <button className="small" onClick={() => set({ team: info.team.filter((_, i) => i !== k) })}>
                    {t('mr.remove')}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button className="small" onClick={() => set({ team: [...info.team, { role: 'Anggota', name: '', affiliation: '' }] })}>
        {t('mr.addMember')}
      </button>

      <h3>{t('mr.constructs')}</h3>
      <p className="hint">{t('mr.constructsHint')}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th className="text">{t('mr.code')}</th>
              <th className="text">{t('mr.dimension')}</th>
              <th className="text">{t('mr.layer')}</th>
            </tr>
          </thead>
          <tbody>
            {constructRows.map((c) => (
              <tr key={c.code}>
                <td className="text">{c.code}</td>
                <td className="text">
                  <input value={c.name} onChange={(e) => setConstruct(c.code, { name: e.target.value })} />
                </td>
                <td className="text">
                  <input
                    value={c.layer}
                    placeholder={t('mr.layerPh')}
                    onChange={(e) => setConstruct(c.code, { layer: e.target.value })}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3>{t('mr.hypotheses')}</h3>
      <p className="hint">{t('mr.hypHint')}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th className="text">{t('mr.label')}</th>
              <th className="text">{t('res.path')}</th>
              <th className="text">{t('mr.sign')}</th>
            </tr>
          </thead>
          <tbody>
            {hypRows.map((h, k) => (
              <tr key={`${h.from}->${h.to}`}>
                <td className="text">
                  <input value={h.label} size={5} onChange={(e) => setHyp(k, { label: e.target.value })} />
                </td>
                <td className="text">
                  {h.from} → {h.to}
                </td>
                <td className="text">
                  <select value={h.sign} onChange={(e) => setHyp(k, { sign: e.target.value as Hyp['sign'] })}>
                    <option value="positif">{t('mr.positive')}</option>
                    <option value="negatif">{t('mr.negative')}</option>
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3>{t('mr.narrative')}</h3>
      <p className="hint">{t('mr.narrativeHint')}</p>
      {template?.ai_enabled && <p className="hint">{t('mr.ai.note')}</p>}
      {template && (
        <>
          <p className="hint small">{t('mr.progress', { n: nFilled, total: allSections.length })}</p>
          <h4>{t('mr.front')}</h4>
          {template.front.map((s) => sectionEditor(s))}
          {template.chapters.map((c) => (
            <div key={c.title}>
              <h4>{c.title}</h4>
              {c.sections.map((s) => sectionEditor(s, c.title))}
            </div>
          ))}
          <h4>{t('mr.back')}</h4>
          {template.back.map((s) => sectionEditor(s))}
        </>
      )}
      <label className="check">
        <input
          type="checkbox"
          checked={info.include_appendix}
          onChange={(e) => set({ include_appendix: e.target.checked })}
        />
        <span>{t('mr.appendix')}</span>
      </label>
    </>
  )
}
