import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { api, ApiError, type AdminSummary, type AdminUser, type User } from '../../api/client'
import { Messages } from '../../components/Messages'
import { locale, t } from '../../i18n'
import { initials } from '../account/initials'
import { PasswordInput } from '../auth/PasswordInput'

type Props = { me: User; onBack: () => void }
type Filter = 'all' | 'active' | 'inactive' | 'admin'

const fmtDate = (iso: string | null) =>
  iso ? new Intl.DateTimeFormat(locale(), { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso)) : '—'

/** Halaman admin: ringkasan, daftar pengguna, dan tindakan per pengguna. */
export function AdminView({ me, onBack }: Props) {
  const [summary, setSummary] = useState<AdminSummary | null>(null)
  const [list, setList] = useState<AdminUser[] | null>(null)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [adding, setAdding] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const [busy, setBusy] = useState<string | null>(null)
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null)
  const [resetInfo, setResetInfo] = useState<{ user: string; link: string; emailed: boolean } | null>(null)

  const load = useCallback(async () => {
    try {
      const [s, u] = await Promise.all([api.adminSummary(), api.adminUsers()])
      setSummary(s)
      setList(u)
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  async function act(id: string, fn: () => Promise<void>) {
    setBusy(id)
    setErrors([])
    try {
      await fn()
    } catch (e) {
      setErrors(e instanceof ApiError ? e.messages : [String(e)])
    } finally {
      setBusy(null)
    }
  }

  const update = (u: AdminUser, body: Parameters<typeof api.adminUpdateUser>[1]) =>
    act(u.id, async () => {
      const next = await api.adminUpdateUser(u.id, body)
      setList((l) => l?.map((x) => (x.id === u.id ? next : x)) ?? null)
      setSummary(await api.adminSummary())
    })

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase()
    return (list ?? []).filter(
      (u) =>
        (filter === 'all' ||
          (filter === 'active' && u.active) ||
          (filter === 'inactive' && !u.active) ||
          (filter === 'admin' && u.role === 'admin')) &&
        (!q || `${u.name} ${u.email} ${u.institution ?? ''}`.toLowerCase().includes(q)),
    )
  }, [list, query, filter])

  return (
    <div className="page">
      <div className="page-head row spread">
        <button className="ghost" onClick={onBack}>
          ← {t('account.back')}
        </button>
      </div>
      <div className="page-title">
        <h2>{t('admin.title')}</h2>
        <p className="hint">{t('admin.hint')}</p>
      </div>

      {summary && (
        <div className="stat-grid">
          <Stat label={t('admin.stat.users')} value={summary.users} />
          <Stat label={t('admin.stat.active')} value={summary.active} />
          <Stat label={t('admin.stat.inactive')} value={summary.inactive} tone={summary.inactive ? 'warn' : undefined} />
          <Stat label={t('admin.stat.projects')} value={summary.projects} />
        </div>
      )}
      {summary && (
        <p className="hint admin-config">
          {t('admin.registration')}: <strong>{t(`admin.registration.${summary.registration}`)}</strong>
          {' · '}
          {t('admin.email')}: <strong>{summary.email_enabled ? t('admin.email.on') : t('admin.email.off')}</strong>
          {' · '}
          {t('admin.configHint')}
        </p>
      )}

      <Messages kind="error" items={errors} />
      {resetInfo && (
        <div className="msg msg-success reset-box">
          <p>{t(resetInfo.emailed ? 'admin.reset.emailed' : 'admin.reset.copy', { user: resetInfo.user })}</p>
          <div className="row">
            <input readOnly value={resetInfo.link} onFocus={(e) => e.currentTarget.select()} aria-label={t('admin.reset.link')} />
            <button className="small" onClick={() => void navigator.clipboard?.writeText(resetInfo.link)}>
              {t('admin.reset.copyButton')}
            </button>
            <button className="small ghost" onClick={() => setResetInfo(null)}>
              {t('common.close')}
            </button>
          </div>
        </div>
      )}

      <section className="card">
        <div className="row spread admin-toolbar">
          <div className="row">
            <input
              type="search"
              className="search"
              placeholder={t('admin.search')}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <div className="tabs compact" role="tablist">
              {(['all', 'active', 'inactive', 'admin'] as const).map((f) => (
                <button key={f} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)}>
                  {t(`admin.filter.${f}`)}
                </button>
              ))}
            </div>
          </div>
          <button className="primary" onClick={() => setAdding(!adding)} aria-expanded={adding}>
            + {t('admin.add')}
          </button>
        </div>

        {adding && (
          <AddUserForm
            onDone={(u) => {
              setAdding(false)
              setList((l) => [u, ...(l ?? [])])
              void api.adminSummary().then(setSummary)
            }}
            onCancel={() => setAdding(false)}
          />
        )}

        {!list ? (
          <p className="hint">{t('common.loading')}</p>
        ) : shown.length === 0 ? (
          <p className="hint">{t('admin.empty')}</p>
        ) : (
          <div className="table-wrap">
            <table className="users-table">
              <thead>
                <tr>
                  <th>{t('admin.col.user')}</th>
                  <th className="text">{t('auth.institution')}</th>
                  <th className="text">{t('admin.col.role')}</th>
                  <th className="text">{t('admin.col.status')}</th>
                  <th>{t('admin.col.projects')}</th>
                  <th className="text">{t('admin.col.lastLogin')}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {shown.map((u) => {
                  const self = u.id === me.id
                  return (
                    <tr key={u.id}>
                      <td className="text">
                        <div className="user-cell">
                          <span className="avatar" aria-hidden="true">
                            {initials(u.name)}
                          </span>
                          <div>
                            <strong>{u.name}</strong>
                            {self && <span className="badge muted">{t('admin.you')}</span>}
                            <span className="menu-email">{u.email}</span>
                          </div>
                        </div>
                      </td>
                      <td className="text">{u.institution ?? '—'}</td>
                      <td className="text">
                        <select
                          value={u.role}
                          disabled={self || busy === u.id}
                          onChange={(e) => void update(u, { role: e.target.value as User['role'] })}
                          aria-label={t('admin.col.role')}
                        >
                          <option value="user">{t('account.role.user')}</option>
                          <option value="admin">{t('account.role.admin')}</option>
                        </select>
                      </td>
                      <td className="text">
                        <span className={u.active ? 'badge' : 'badge warn'}>
                          {u.active
                            ? t('admin.status.active')
                            : u.last_login_at
                              ? t('admin.status.inactive')
                              : t('admin.status.pending')}
                        </span>
                      </td>
                      <td>{u.projects}</td>
                      <td className="text">{fmtDate(u.last_login_at)}</td>
                      <td className="text actions">
                        {!self && (
                          <button className="small" disabled={busy === u.id} onClick={() => void update(u, { active: !u.active })}>
                            {u.active ? t('admin.deactivate') : u.last_login_at ? t('admin.activate') : t('admin.approve')}
                          </button>
                        )}
                        <button
                          className="small"
                          disabled={busy === u.id}
                          onClick={() =>
                            void act(u.id, async () => {
                              const r = await api.adminResetLink(u.id)
                              setResetInfo({ user: u.name, link: r.link, emailed: r.emailed })
                            })
                          }
                        >
                          {t('admin.resetLink')}
                        </button>
                        {!self &&
                          (confirmDelete === u.id ? (
                            <button
                              className="small danger"
                              disabled={busy === u.id}
                              onClick={() =>
                                void act(u.id, async () => {
                                  await api.adminDeleteUser(u.id)
                                  setConfirmDelete(null)
                                  setList((l) => l?.filter((x) => x.id !== u.id) ?? null)
                                  setSummary(await api.adminSummary())
                                })
                              }
                            >
                              {t('admin.confirmDelete', { n: u.projects })}
                            </button>
                          ) : (
                            <button className="small link" onClick={() => setConfirmDelete(u.id)}>
                              {t('common.delete')}
                            </button>
                          ))}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}

function Stat({ label, value, tone }: { label: string; value: number; tone?: 'warn' }) {
  return (
    <div className={tone ? `stat ${tone}` : 'stat'}>
      <span className="stat-value">{value}</span>
      <span className="stat-label">{label}</span>
    </div>
  )
}

function AddUserForm({ onDone, onCancel }: { onDone: (u: AdminUser) => void; onCancel: () => void }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [institution, setInstitution] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<User['role']>('user')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<string[]>([])

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (password.length < 8) return setErrors([t('auth.passwordTooShort', { n: 8 })])
    setBusy(true)
    setErrors([])
    try {
      onDone(await api.adminCreateUser({ name, email, password, role, institution: institution || undefined }))
    } catch (err) {
      setErrors(err instanceof ApiError ? err.messages : [String(err)])
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="add-user" onSubmit={(e) => void submit(e)}>
      <h3 className="card-title">{t('admin.addTitle')}</h3>
      <div className="form-grid">
        <label>
          {t('auth.name')}
          <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} />
        </label>
        <label>
          {t('auth.email')}
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label>
          {t('auth.institution')}
          <input value={institution} onChange={(e) => setInstitution(e.target.value)} maxLength={200} />
        </label>
        <label>
          {t('admin.initialPassword')}
          <PasswordInput value={password} onChange={setPassword} autoComplete="new-password" />
        </label>
        <label>
          {t('admin.col.role')}
          <select value={role} onChange={(e) => setRole(e.target.value as User['role'])}>
            <option value="user">{t('account.role.user')}</option>
            <option value="admin">{t('account.role.admin')}</option>
          </select>
        </label>
      </div>
      <p className="hint small">{t('admin.addHint')}</p>
      <Messages kind="error" items={errors} />
      <div className="row">
        <button className="primary" type="submit" disabled={busy || !name || !email || !password}>
          {t('admin.addSubmit')}
        </button>
        <button type="button" className="ghost" onClick={onCancel}>
          {t('common.cancel')}
        </button>
      </div>
    </form>
  )
}
