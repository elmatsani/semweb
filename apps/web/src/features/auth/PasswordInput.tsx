import { useState } from 'react'
import { t } from '../../i18n'

type Props = {
  value: string
  onChange: (v: string) => void
  autoComplete: 'current-password' | 'new-password'
  autoFocus?: boolean
  id?: string
}

/** Isian kata sandi dengan tombol tampilkan/sembunyikan. */
export function PasswordInput({ value, onChange, autoComplete, autoFocus, id }: Props) {
  const [show, setShow] = useState(false)
  return (
    <span className="password-input">
      <input
        id={id}
        type={show ? 'text' : 'password'}
        autoComplete={autoComplete}
        autoFocus={autoFocus}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required
      />
      <button
        type="button"
        className="password-toggle"
        onClick={() => setShow(!show)}
        aria-label={show ? t('auth.hidePassword') : t('auth.showPassword')}
        aria-pressed={show}
      >
        {show ? t('auth.hide') : t('auth.show')}
      </button>
    </span>
  )
}
