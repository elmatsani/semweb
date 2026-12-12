import { useEffect, useRef, useState } from 'react'
import type { User } from '../../api/client'
import { t } from '../../i18n'
import { initials } from './initials'

export type MenuAction = 'profile' | 'admin' | 'logout'

/** Tombol akun di bilah atas: nama, peran, dan menu profil/keluar. */
export function UserMenu({ user, onAction }: { user: User; onAction: (a: MenuAction) => void }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', close)
    }
  }, [open])

  const pick = (a: MenuAction) => {
    setOpen(false)
    onAction(a)
  }

  return (
    <div className="user-menu" ref={ref}>
      <button className="user-button ghost" onClick={() => setOpen(!open)} aria-expanded={open} aria-haspopup="menu">
        <span className="avatar" aria-hidden="true">
          {initials(user.name)}
        </span>
        <span className="user-button-name">{user.name}</span>
        <span className="caret" aria-hidden="true">
          ▾
        </span>
      </button>
      {open && (
        <div className="menu" role="menu">
          <div className="menu-head">
            <span className="avatar large" aria-hidden="true">
              {initials(user.name)}
            </span>
            <div>
              <strong>{user.name}</strong>
              <span className="menu-email">{user.email}</span>
              {user.role === 'admin' && <span className="badge">{t('account.role.admin')}</span>}
            </div>
          </div>
          <button role="menuitem" onClick={() => pick('profile')}>
            {t('account.profile')}
          </button>
          {user.role === 'admin' && (
            <button role="menuitem" onClick={() => pick('admin')}>
              {t('account.manageUsers')}
            </button>
          )}
          <button role="menuitem" className="menu-danger" onClick={() => pick('logout')}>
            {t('auth.logout')}
          </button>
        </div>
      )}
    </div>
  )
}
