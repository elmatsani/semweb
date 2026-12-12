import { useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Analysis, ReportInfo, ReportSection, ReportTemplate } from '../../api/types'
import { Messages } from '../../components/Messages'
import { t } from '../../i18n'
import { constructRows } from './reportInfo'

type Props = {
  analysis: Analysis
  layout: unknown
  info: ReportInfo
  onInfo: (i: ReportInfo) => void
}

type Hyp = ReportInfo['hypotheses'][number]

// Permintaan AI yang berjalan bersamaan dari satu layar.
const PARALLEL = 3

/**
 * Laporan Lengkap: tabel hasil disusun otomatis, teks analisis tiap bagian ditulis AI dari
 * hasil analisis dan informasi penelitian (langkah 1), lalu bisa disunting sebelum diunduh.
 */
export function FullReportTab({ analysis, layout, info, onInfo }: Props) {
  const r = analysis.result
  const [template, setTemplate] = useState<ReportTemplate | null>(null)
  const [busy, setBusy] = useState<'docx' | 'pdf' | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [open, setOpen] = useState<string | null>(null)
  const [writing, setWriting] = useState<Set<string>>(new Set())
  const [run, setRun] = useState<{ done: number; total: number } | null>(null)
  const [instruction, setInstruction] = useState<Record<string, string>>({})
  // Teks sebelum tulisan AI terakhir, agar bisa dikembalikan.
  const [undo, setUndo] = useState<Record<string, string>>({})
  const [notes, setNotes] = useState<Record<string, string[]>>({})
  const stop = useRef(false)
  // Isian terbaru, agar hasil AI yang datang bersamaan tidak saling menimpa.
  const latest = useRef(info)
  latest.current = info

  useEffect(() => {
    api
      .reportSections(analysis.id)
      .then(setTemplate)
      .catch((e) => setErrors(e instanceof ApiError ? e.messages : [String(e)]))
  }, [analysis.id])

  const interactions = useMemo(() => new Set((r.interactions ?? []).map((i) => i.name)), [r])
  const codes = r.constructs.filter((c) => !interactions.has(c))
  const hypRows: Hyp[] = r.paths.map((p, k) => {
    const found = info.hypotheses.find((h) => h.from === p.from && h.to === p.to)
    return found ?? { label: info.hypotheses.length ? '' : `H${k + 1}`, from: p.from, to: p.to, sign: 'positif' }
  })
  const unnamed = codes.filter((c) => !info.constructs.find((x) => x.code === c && x.name.trim()))
  const noContext = !info.background.trim() && !info.objectives.trim()

  const update = (patch: Partial<ReportInfo>) => {
    latest.current = { ...latest.current, ...patch }
    onInfo(latest.current)
  }
  const setSection = (key: string, text: string) => update({ sections: { ...latest.current.sections, [key]: text } })
  const setHyp = (k: number, patch: Partial<Hyp>) =>
    update({ hypotheses: hypRows.map((h, i) => (i === k ? { ...h, ...patch } : h)) })

  function payload(): ReportInfo {
    const cur = latest.current
    return {
      ...cur,
      constructs: constructRows(cur, codes).filter((c) => c.code),
      hypotheses: hypRows.filter((h) => h.label.trim() !== ''),
    }
  }

  async function download(format: 'docx' | 'pdf') {
    setBusy(format)
    setErrors([])
    try {
      await api.downloadFullReport(analysis.id, format, layout, payload())
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setBusy(null)
    }
  }

  async function write(key: string): Promise<boolean> {
    setWriting((w) => new Set(w).add(key))
    setNotes((n) => ({ ...n, [key]: [] }))
    try {
      const d = await api.draftSection(analysis.id, key, instruction[key] ?? '', payload())
      setUndo((u) => ({ ...u, [key]: latest.current.sections[key] ?? '' }))
      setSection(key, d.text)
      setNotes((n) => ({ ...n, [key]: d.warnings }))
      return true
    } catch (e) {
      setNotes((n) => ({ ...n, [key]: e instanceof ApiError ? e.messages : [String(e)] }))
      return false
    } finally {
      setWriting((w) => {
        const next = new Set(w)
        next.delete(key)
        return next
      })
    }
  }

  /** Tulis bagian-bagian per tahap: hasil analisis dulu, lalu pembahasan, lalu ringkasan. */
  async function writeAll(onlyEmpty: boolean) {
    if (!template) return
    const todo = template.sections.filter((s) => !onlyEmpty || !(latest.current.sections[s.key] ?? '').trim())
    if (!todo.length) return
    stop.current = false
    setErrors([])
    let done = 0
    setRun({ done, total: todo.length })
    for (const phase of [1, 2, 3]) {
      const queue = todo.filter((s) => s.phase === phase)
      const worker = async () => {
        while (queue.length && !stop.current) {
          const s = queue.shift()!
          await write(s.key)
          done += 1
          setRun({ done, total: todo.length })
        }
      }
      await Promise.all(Array.from({ length: PARALLEL }, worker))
      if (stop.current) break
    }
    setRun(null)
  }

  const filled = (s: ReportSection) => (info.sections[s.key] ?? '').trim() !== ''
  const sections = template?.sections ?? []
  const nFilled = sections.filter(filled).length
  const ai = Boolean(template?.ai_enabled)
  const running = run !== null

  return (
    <>
      <p className="hint">{t('fr.intro')}</p>
      {noContext && <Messages kind="warning" items={[t('fr.noContext')]} />}
      {unnamed.length > 0 && <Messages kind="warning" items={[t('fr.unnamed', { list: unnamed.join(', ') })]} />}
      {!analysis.bootstrap && <Messages kind="warning" items={[t('fr.needBoot')]} />}
      {r.settings?.center_by && <p className="hint">{t('fr.within', { col: r.settings.center_by })}</p>}
      {template && !ai && <Messages kind="warning" items={[t('fr.aiOff')]} />}

      {ai && (
        <div className="row">
          {running ? (
            <>
              <span>{t('fr.running', { done: run.done, total: run.total })}</span>
              <button className="small" onClick={() => (stop.current = true)}>
                {t('fr.stop')}
              </button>
            </>
          ) : nFilled === 0 ? (
            <button className="primary" disabled={!template} onClick={() => void writeAll(false)}>
              {t('fr.writeAll')}
            </button>
          ) : (
            <>
              {nFilled < sections.length && (
                <button className="primary" onClick={() => void writeAll(true)}>
                  {t('fr.writeEmpty')}
                </button>
              )}
              <button onClick={() => void writeAll(false)}>{t('fr.rewriteAll')}</button>
            </>
          )}
        </div>
      )}
      {ai && <p className="hint small">{t('fr.aiNote')}</p>}

      <h3>{t('fr.sections')}</h3>
      <p className="hint small">
        {t('fr.progress', { n: nFilled, total: sections.length })} {t('fr.markup')}
      </p>
      {sections.map((s) => {
        const isOpen = open === s.key
        const busyHere = writing.has(s.key)
        return (
          <div key={s.key} className="report-section">
            <button type="button" className="link" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : s.key)}>
              {isOpen ? '▾' : '▸'} {s.title}{' '}
              {busyHere ? (
                <span className="hint">{t('fr.writing')}</span>
              ) : filled(s) ? (
                <span className="ok">✓</span>
              ) : (
                <span className="hint">{t('fr.empty')}</span>
              )}
            </button>
            {isOpen && (
              <>
                <textarea
                  rows={12}
                  placeholder={s.hint}
                  value={info.sections[s.key] ?? ''}
                  disabled={busyHere}
                  onChange={(e) => setSection(s.key, e.target.value)}
                />
                {ai && (
                  <div className="row">
                    <input
                      className="grow"
                      placeholder={t('fr.instruction')}
                      value={instruction[s.key] ?? ''}
                      onChange={(e) => setInstruction({ ...instruction, [s.key]: e.target.value })}
                    />
                    <button className="small" disabled={busyHere || running} onClick={() => void write(s.key)}>
                      {filled(s) ? t('fr.improve') : t('fr.writeOne')}
                    </button>
                    {undo[s.key] !== undefined && !busyHere && (
                      <button
                        className="small"
                        onClick={() => {
                          setSection(s.key, undo[s.key])
                          setUndo((u) => {
                            const rest = { ...u }
                            delete rest[s.key]
                            return rest
                          })
                        }}
                      >
                        {t('fr.undo')}
                      </button>
                    )}
                  </div>
                )}
              </>
            )}
            <Messages kind="warning" items={notes[s.key] ?? []} />
          </div>
        )
      })}

      <h3>{t('fr.hypotheses')}</h3>
      <p className="hint">{t('fr.hypHint')}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th className="text">{t('fr.label')}</th>
              <th className="text">{t('res.path')}</th>
              <th className="text">{t('fr.sign')}</th>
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
                    <option value="positif">{t('fr.positive')}</option>
                    <option value="negatif">{t('fr.negative')}</option>
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="row">
        <button className="primary" disabled={busy !== null || running} onClick={() => void download('docx')}>
          {busy === 'docx' ? t('res.reportBusy') : t('fr.docx')}
        </button>
        <button disabled={busy !== null || running} onClick={() => void download('pdf')}>
          {busy === 'pdf' ? t('res.reportBusy') : t('fr.pdf')}
        </button>
      </div>
      <Messages kind="error" items={errors} />
    </>
  )
}
