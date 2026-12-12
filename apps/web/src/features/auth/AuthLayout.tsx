import type { ReactNode } from 'react'
import { Logo, LogoMark } from '../../components/brand/Logo'
import { t } from '../../i18n'

/** Tata letak halaman masuk/daftar: panel merek di kiri, formulir di kanan. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth">
      <aside className="auth-hero">
        <div className="auth-hero-inner">
          <LogoMark size={88} light />
          <h1>{t('login.hero.title')}</h1>
          <p>{t('login.hero.text')}</p>
          <ul className="auth-features">
            <li>{t('login.feature.model')}</li>
            <li>{t('login.feature.methods')}</li>
            <li>{t('login.feature.report')}</li>
          </ul>
        </div>
      </aside>
      <section className="auth-main">
        <div className="auth-card">
          <Logo height={44} />
          {children}
        </div>
      </section>
    </div>
  )
}
