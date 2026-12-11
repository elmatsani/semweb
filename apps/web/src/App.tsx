import { useEffect, useState } from 'react'
import { t } from './i18n'

type Health = { status: string; engine_version: string }

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? (r.json() as Promise<Health>) : Promise.reject(r.status)))
      .then(setHealth)
      .catch(() => setFailed(true))
  }, [])

  const status = failed
    ? t('status.error')
    : health
      ? t('status.ok', { version: health.engine_version })
      : t('status.checking')

  return (
    <main className="app">
      <header>
        <h1>{t('app.title')}</h1>
        <p className="tagline">{t('app.tagline')}</p>
      </header>
      <p className={`status ${failed ? 'status-error' : ''}`} role="status">
        {status}
      </p>
      <section>
        <h2>{t('steps.title')}</h2>
        <ol>
          <li>{t('steps.data')}</li>
          <li>{t('steps.model')}</li>
          <li>{t('steps.run')}</li>
          <li>{t('steps.export')}</li>
        </ol>
      </section>
      <footer>{t('footer.note')}</footer>
    </main>
  )
}
