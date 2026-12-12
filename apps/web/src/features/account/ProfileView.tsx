import { useState, type FormEvent } from 'react'
import { api, ApiError, type User } from '../../api/client'
import { Messages } from '../../components/Messages'
import { locale, t } from '../../i18n'
import { PasswordInput } from '../auth/PasswordInput'
import { initials } from './initials'

const MIN_PASSWORD = 8

type Props = { user: User; onUser: (u: User) => void; onBack: () => void }

export function ProfileView({ user, onUser, onBack }: Props) {
  return (
    <div className="page">
      <div className="page-head">
        <button className="ghost" onClick={onBack}>
          ← {t('account.back')}
        </button>
      </div>
      <section className="card profile-hero">
        <span className="avatar xl" aria-hidden="true">
          {initials(user.name)}
        </span>
        <div>
          <h2>{user.name}</h2>
          <p className="hint">
            {user.email} · {t(`account.role.${user.role}`)}
            {' · '}
            {t('account.since', {
              date: new Intl.DateTimeFormat(locale(), { dateStyle: 'long' }).format(new Date(user.created_at)),
            })}
          </p>
        </div>
      </section>
      <div className="page-grid">
        <ProfileForm user={user} onUser={onUser} />
        <PasswordForm onUser={onUser} />
      </div>
    </div>
  )
}

function ProfileForm({ user, onUser }: { user: User; onUser: (u: User) => void }) {
  const [name, setName] = useState(user.name)
  const [institution, setInstitution] = useState(user.institution ?? '')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const [saved, setSaved] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErrors([])
    setSaved(false)
    try {
      onUser(await api.updateProfile({ name, institution }))
      setSaved(true)
    } catch (err) {
      setErrors(err instanceof ApiError ? err.messages : [String(err)])
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card" onSubmit={(e) => void submit(e)}>
      <h3 className="card-title">{t('account.profileInfo')}</h3>
      <label className="field">
        <span>{t('auth.name')}</span>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required />
      </label>
      <label className="field">
        <span>{t('auth.institution')}</span>
        <input
          value={institution}
          onChange={(e) => setInstitution(e.target.value)}
          maxLength={200}
          placeholder={t('auth.institutionPlaceholder')}
        />
      </label>
      <label className="field">
        <span>{t('auth.email')}</span>
        <input value={user.email} disabled />
      </label>
      <Messages kind="error" items={errors} />
      {saved && <p className="msg msg-success">{t('account.saved')}</p>}
      <button className="primary" type="submit" disabled={busy || !name.trim()}>
        {t('common.save')}
      </button>
    </form>
  )
}

function PasswordForm({ onUser }: { onUser: (u: User) => void }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const [saved, setSaved] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setSaved(false)
    if (next.length < MIN_PASSWORD) return setErrors([t('auth.passwordTooShort', { n: MIN_PASSWORD })])
    if (next !== confirm) return setErrors([t('auth.passwordMismatch')])
    setBusy(true)
    setErrors([])
    try {
      onUser(await api.changePassword(current, next))
      setCurrent('')
      setNext('')
      setConfirm('')
      setSaved(true)
    } catch (err) {
      setErrors(err instanceof ApiError ? err.messages : [String(err)])
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card" onSubmit={(e) => void submit(e)}>
      <h3 className="card-title">{t('account.changePassword')}</h3>
      <label className="field">
        <span>{t('account.currentPassword')}</span>
        <PasswordInput value={current} onChange={setCurrent} autoComplete="current-password" />
      </label>
      <label className="field">
        <span>{t('auth.newPassword')}</span>
        <PasswordInput value={next} onChange={setNext} autoComplete="new-password" />
      </label>
      <label className="field">
        <span>{t('auth.passwordConfirm')}</span>
        <PasswordInput value={confirm} onChange={setConfirm} autoComplete="new-password" />
      </label>
      <p className="hint small">{t('account.passwordHint')}</p>
      <Messages kind="error" items={errors} />
      {saved && <p className="msg msg-success">{t('account.passwordSaved')}</p>}
      <button className="primary" type="submit" disabled={busy || !current || !next}>
        {t('account.changePassword')}
      </button>
    </form>
  )
}
