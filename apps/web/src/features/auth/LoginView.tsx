import { useState, type FormEvent } from 'react'
import { api, ApiError, type AuthStatus } from '../../api/client'
import { Messages } from '../../components/Messages'
import { t } from '../../i18n'

export function LoginView({ onLogin }: { onLogin: (s: AuthStatus) => void }) {
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<string[]>([])

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErrors([])
    try {
      onLogin(await api.login(password))
    } catch (err) {
      setErrors(err instanceof ApiError ? err.messages : [String(err)])
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="app login">
      <h1>{t('app.title')}</h1>
      <p className="tagline">{t('app.tagline')}</p>
      <form className="card" onSubmit={(e) => void submit(e)}>
        <h2>{t('auth.title')}</h2>
        <label className="form-grid">
          {t('auth.password')}
          <input
            type="password"
            autoComplete="current-password"
            autoFocus
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <button className="primary" type="submit" disabled={busy || !password}>
          {busy ? t('auth.submitting') : t('auth.submit')}
        </button>
        <Messages kind="error" items={errors} />
      </form>
    </main>
  )
}
