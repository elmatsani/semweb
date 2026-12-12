import { useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { ProjectSummary } from '../../api/types'
import { Messages } from '../../components/Messages'
import { locale, t } from '../../i18n'

export type SaveStatus = 'idle' | 'saving' | 'saved' | 'error'

type Props = {
  /** Proyek yang sedang dibuka; null = pekerjaan belum disimpan. */
  project: { id: string; name: string } | null
  status: SaveStatus
  onCreate: (name: string) => Promise<void>
  onRename: (name: string) => Promise<void>
  onOpen: (id: string) => Promise<void>
  onNew: () => void
  /** Dipanggil setelah proyek dihapus dari server. */
  onDeleted: (id: string) => void
}

const dateFmt = {
  format: (d: Date) => new Intl.DateTimeFormat(locale(), { dateStyle: 'medium', timeStyle: 'short' }).format(d),
}

export function ProjectBar({ project, status, onCreate, onRename, onOpen, onNew, onDeleted }: Props) {
  const [list, setList] = useState<ProjectSummary[] | null>(null)
  const [naming, setNaming] = useState<null | 'create' | 'rename'>(null)
  const [name, setName] = useState('')
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [busy, setBusy] = useState(false)

  async function guard(fn: () => Promise<void>) {
    setBusy(true)
    setErrors([])
    try {
      await fn()
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setBusy(false)
    }
  }

  const toggleList = () =>
    list
      ? setList(null)
      : void guard(async () => {
          setNaming(null)
          setList(await api.listProjects())
        })

  const submitName = () =>
    void guard(async () => {
      const n = name.trim()
      if (!n) return
      if (naming === 'create') await onCreate(n)
      else await onRename(n)
      setNaming(null)
    })

  const startNaming = (kind: 'create' | 'rename') => {
    setList(null)
    setName(kind === 'rename' && project ? project.name : '')
    setNaming(kind)
  }

  return (
    <section className="card project-bar">
      <div className="row">
        <span className="project-name">
          {project ? (
            <>
              {t('project.label')}: <strong>{project.name}</strong>
            </>
          ) : (
            <span className="hint">{t('project.unsaved')}</span>
          )}
        </span>
        {project && status !== 'idle' && (
          <span className={status === 'error' ? 'hint bad-text' : 'hint'} role="status">
            {t(`project.status.${status}`)}
          </span>
        )}
        <span className="spacer" />
        {project ? (
          <button onClick={() => startNaming('rename')} disabled={busy}>
            {t('project.rename')}
          </button>
        ) : (
          <button className="primary" onClick={() => startNaming('create')} disabled={busy}>
            {t('project.save')}
          </button>
        )}
        <button onClick={toggleList} disabled={busy} aria-expanded={Boolean(list)}>
          {t('project.open')}
        </button>
        <button
          onClick={() => {
            setList(null)
            setNaming(null)
            onNew()
          }}
          disabled={busy}
        >
          {t('project.new')}
        </button>
      </div>
      {naming && (
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault()
            submitName()
          }}
        >
          <input
            autoFocus
            aria-label={t('project.name')}
            placeholder={t('project.namePlaceholder')}
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <button className="primary" type="submit" disabled={busy || !name.trim()}>
            {naming === 'create' ? t('project.save') : t('common.save')}
          </button>
          <button type="button" className="link" onClick={() => setNaming(null)}>
            {t('common.cancel')}
          </button>
          {naming === 'create' && <span className="hint">{t('project.saveHint')}</span>}
        </form>
      )}
      {list && (
        <div className="project-list">
          {list.length === 0 ? (
            <p className="hint">{t('project.empty')}</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t('project.name')}</th>
                    <th className="text">{t('project.dataset')}</th>
                    <th className="text">{t('project.updated')}</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {list.map((p) => (
                    <tr key={p.id}>
                      <td className="text">{p.name}</td>
                      <td className="text">
                        {p.dataset ? `${p.dataset.filename} (${p.dataset.n_rows})` : t('project.noDataset')}
                      </td>
                      <td className="text">{dateFmt.format(new Date(p.updated_at))}</td>
                      <td className="text actions">
                        <button
                          className="small"
                          disabled={busy}
                          onClick={() =>
                            void guard(async () => {
                              await onOpen(p.id)
                              setList(null)
                            })
                          }
                        >
                          {t('project.openOne')}
                        </button>
                        {confirmDelete === p.id ? (
                          <button
                            className="small danger"
                            disabled={busy}
                            onClick={() =>
                              void guard(async () => {
                                await api.deleteProject(p.id)
                                setConfirmDelete(null)
                                setList(list.filter((x) => x.id !== p.id))
                                onDeleted(p.id)
                              })
                            }
                          >
                            {t('project.confirmDelete')}
                          </button>
                        ) : (
                          <button className="small link" onClick={() => setConfirmDelete(p.id)}>
                            {t('common.delete')}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="hint">{t('project.deleteHint')}</p>
        </div>
      )}
      <Messages kind="error" items={errors} />
    </section>
  )
}
