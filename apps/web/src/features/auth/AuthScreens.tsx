import { useState, type FormEvent, type ReactNode } from 'react'
import { api, ApiError, type AuthStatus } from '../../api/client'
import { Messages } from '../../components/Messages'
import { t } from '../../i18n'
import { AuthLayout } from './AuthLayout'
import { PasswordInput } from './PasswordInput'

export type AuthMode = 'login' | 'register' | 'forgot' | 'reset'

type Props = {
  status: AuthStatus
  onAuth: (s: AuthStatus) => void
  /** Token dari tautan atur ulang kata sandi (halaman /reset-password). */
  resetToken: string | null
  onResetDone: () => void
}

const MIN_PASSWORD = 8

export function AuthScreens({ status, onAuth, resetToken, onResetDone }: Props) {
  const [mode, setMode] = useState<AuthMode>(resetToken ? 'reset' : status.setup_required ? 'register' : 'login')
  const [notice, setNotice] = useState<string | null>(null)
  const go = (m: AuthMode, msg: string | null = null) => {
    setNotice(msg)
    setMode(m)
  }
  const canRegister = status.setup_required || status.registration !== 'closed'

  return (
    <AuthLayout>
      {notice && <p className="msg msg-success">{notice}</p>}
      {mode === 'login' && (
        <LoginForm
          onAuth={onAuth}
          setup={status.setup_required}
          canRegister={canRegister}
          onRegister={() => go('register')}
          onForgot={() => go('forgot')}
        />
      )}
      {mode === 'register' && (
        <RegisterForm
          setup={status.setup_required}
          approval={status.registration === 'approval'}
          onAuth={onAuth}
          onPending={() => go('login', t('auth.pendingApproval'))}
          onLogin={() => go('login')}
        />
      )}
      {mode === 'forgot' && <ForgotForm onLogin={() => go('login')} />}
      {mode === 'reset' && resetToken && (
        <ResetForm
          token={resetToken}
          onDone={(s) => {
            onResetDone()
            if (s.authenticated) onAuth(s)
            else go('login', t('auth.resetDone'))
          }}
          onForgot={() => {
            onResetDone()
            go('forgot')
          }}
        />
      )}
    </AuthLayout>
  )
}

function useSubmit() {
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  async function run(fn: () => Promise<void>) {
    setBusy(true)
    setErrors([])
    try {
      await fn()
    } catch (err) {
      setErrors(err instanceof ApiError ? err.messages : [String(err)])
    } finally {
      setBusy(false)
    }
  }
  return { busy, errors, setErrors, run }
}

function Field({ label, children, extra }: { label: string; children: ReactNode; extra?: ReactNode }) {
  return (
    <label className="field">
      <span className="field-label">
        {label}
        {extra}
      </span>
      {children}
    </label>
  )
}

function LoginForm(props: {
  onAuth: (s: AuthStatus) => void
  setup: boolean
  canRegister: boolean
  onRegister: () => void
  onForgot: () => void
}) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { busy, errors, run } = useSubmit()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => props.onAuth(await api.login(email, password)))
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <h2>{t('auth.title')}</h2>
      <p className="hint">{t('auth.subtitle')}</p>
      {props.setup && (
        <div className="msg msg-warning">
          {t('auth.setupNotice')}{' '}
          <button type="button" className="link" onClick={props.onRegister}>
            {t('auth.setupAction')}
          </button>
        </div>
      )}
      <Field label={t('auth.email')}>
        <input type="email" autoComplete="username" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} required />
      </Field>
      <Field
        label={t('auth.password')}
        extra={
          <button type="button" className="link field-extra" onClick={props.onForgot}>
            {t('auth.forgotLink')}
          </button>
        }
      >
        <PasswordInput value={password} onChange={setPassword} autoComplete="current-password" />
      </Field>
      <Messages kind="error" items={errors} />
      <button className="primary block" type="submit" disabled={busy || !email || !password}>
        {busy ? t('auth.submitting') : t('auth.submit')}
      </button>
      {props.canRegister && !props.setup && (
        <p className="auth-switch">
          {t('auth.noAccount')}{' '}
          <button type="button" className="link" onClick={props.onRegister}>
            {t('auth.registerLink')}
          </button>
        </p>
      )}
    </form>
  )
}

function RegisterForm(props: {
  setup: boolean
  approval: boolean
  onAuth: (s: AuthStatus) => void
  onPending: () => void
  onLogin: () => void
}) {
  const [name, setName] = useState('')
  const [institution, setInstitution] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const { busy, errors, setErrors, run } = useSubmit()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (password.length < MIN_PASSWORD) return setErrors([t('auth.passwordTooShort', { n: MIN_PASSWORD })])
    if (password !== confirm) return setErrors([t('auth.passwordMismatch')])
    void run(async () => {
      const s = await api.register({ name, email, password, institution: institution || undefined })
      if (s.pending_approval) props.onPending()
      else props.onAuth(s)
    })
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <h2>{props.setup ? t('auth.setupTitle') : t('auth.registerTitle')}</h2>
      <p className="hint">{props.setup ? t('auth.setupHint') : props.approval ? t('auth.approvalHint') : t('auth.registerHint')}</p>
      <Field label={t('auth.name')}>
        <input autoComplete="name" autoFocus value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required />
      </Field>
      <Field label={t('auth.institution')} extra={<span className="field-optional">{t('auth.optional')}</span>}>
        <input
          autoComplete="organization"
          value={institution}
          onChange={(e) => setInstitution(e.target.value)}
          maxLength={200}
          placeholder={t('auth.institutionPlaceholder')}
        />
      </Field>
      <Field label={t('auth.email')}>
        <input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      </Field>
      <div className="field-pair">
        <Field label={t('auth.password')}>
          <PasswordInput value={password} onChange={setPassword} autoComplete="new-password" />
        </Field>
        <Field label={t('auth.passwordConfirm')}>
          <PasswordInput value={confirm} onChange={setConfirm} autoComplete="new-password" />
        </Field>
      </div>
      <p className="hint small">{t('auth.passwordRule', { n: MIN_PASSWORD })}</p>
      <Messages kind="error" items={errors} />
      <button className="primary block" type="submit" disabled={busy || !name || !email || !password}>
        {busy ? t('auth.submitting') : props.setup ? t('auth.setupSubmit') : t('auth.registerSubmit')}
      </button>
      {!props.setup && (
        <p className="auth-switch">
          {t('auth.haveAccount')}{' '}
          <button type="button" className="link" onClick={props.onLogin}>
            {t('auth.loginLink')}
          </button>
        </p>
      )}
    </form>
  )
}

function ForgotForm({ onLogin }: { onLogin: () => void }) {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState<null | { email_enabled: boolean }>(null)
  const { busy, errors, run } = useSubmit()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => setSent(await api.forgotPassword(email)))
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <h2>{t('auth.forgotTitle')}</h2>
      {sent ? (
        <>
          <p className="msg msg-success">{sent.email_enabled ? t('auth.forgotSent') : t('auth.forgotNoEmail')}</p>
          <button type="button" className="primary block" onClick={onLogin}>
            {t('auth.backToLogin')}
          </button>
        </>
      ) : (
        <>
          <p className="hint">{t('auth.forgotHint')}</p>
          <Field label={t('auth.email')}>
            <input type="email" autoComplete="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} required />
          </Field>
          <Messages kind="error" items={errors} />
          <button className="primary block" type="submit" disabled={busy || !email}>
            {busy ? t('auth.submitting') : t('auth.forgotSubmit')}
          </button>
          <p className="auth-switch">
            <button type="button" className="link" onClick={onLogin}>
              ← {t('auth.backToLogin')}
            </button>
          </p>
        </>
      )}
    </form>
  )
}

function ResetForm({ token, onDone, onForgot }: { token: string; onDone: (s: AuthStatus) => void; onForgot: () => void }) {
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const { busy, errors, setErrors, run } = useSubmit()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (password.length < MIN_PASSWORD) return setErrors([t('auth.passwordTooShort', { n: MIN_PASSWORD })])
    if (password !== confirm) return setErrors([t('auth.passwordMismatch')])
    void run(async () => onDone(await api.resetPassword(token, password)))
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <h2>{t('auth.resetTitle')}</h2>
      <p className="hint">{t('auth.resetHint')}</p>
      <Field label={t('auth.newPassword')}>
        <PasswordInput value={password} onChange={setPassword} autoComplete="new-password" autoFocus />
      </Field>
      <Field label={t('auth.passwordConfirm')}>
        <PasswordInput value={confirm} onChange={setConfirm} autoComplete="new-password" />
      </Field>
      <p className="hint small">{t('auth.passwordRule', { n: MIN_PASSWORD })}</p>
      <Messages kind="error" items={errors} />
      <button className="primary block" type="submit" disabled={busy || !password}>
        {busy ? t('auth.submitting') : t('auth.resetSubmit')}
      </button>
      <p className="auth-switch">
        <button type="button" className="link" onClick={onForgot}>
          {t('auth.requestNewLink')}
        </button>
      </p>
    </form>
  )
}
