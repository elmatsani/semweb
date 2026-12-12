import type { ReactNode } from 'react'

type Props = { n: number; title: string; hint?: string; done?: boolean; children?: ReactNode }

/** Judul langkah kerja bernomor (1 Data, 2 Model, 3 Analisis, 4 Hasil). */
export function StepHeading({ n, title, hint, done, children }: Props) {
  return (
    <div className="step-heading">
      <span className={done ? 'step-badge done' : 'step-badge'} aria-hidden="true">
        {done ? '✓' : n}
      </span>
      <div className="step-title">
        <h2>{title}</h2>
        {hint && <p className="hint">{hint}</p>}
      </div>
      {children && <div className="step-actions">{children}</div>}
    </div>
  )
}
