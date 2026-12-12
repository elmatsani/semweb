import { useState, type FormEvent } from 'react'
import { api, ApiError, type AuthStatus } from '../../api/client'
import { Messages } from '../../components/Messages'
import { t } from '../../i18n'
import { AuthLayout } from './AuthLayout'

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
    <AuthLayout>
      <form className="auth-form" onSubmit={(e) => void submit(e)}>
        <h2>{t('auth.title')}</h2>
        <label className="field">
          <span>{t('auth.password')}</span>
          <input
            type="password"
            autoComplete="current-password"
            autoFocus
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <Messages kind="error" items={errors} />
        <button className="primary block" type="submit" disabled={busy || !password}>
          {busy ? t('auth.submitting') : t('auth.submit')}
        </button>
      </form>
    </AuthLayout>
  )
}
