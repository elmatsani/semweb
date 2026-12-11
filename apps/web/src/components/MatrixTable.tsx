import type { Matrix } from '../api/types'
import { fmt } from './format'

type Props = {
  matrix: Matrix
  /** Tandai sel yang melanggar kriteria. */
  flag?: (value: number, row: number, col: number) => boolean
}

export function MatrixTable({ matrix, flag }: Props) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th />
            {matrix.cols.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.rows.map((r, i) => (
            <tr key={r}>
              <th scope="row">{r}</th>
              {matrix.values[i].map((v, j) => (
                <td key={j} className={v !== null && flag?.(v, i, j) ? 'bad' : undefined}>
                  {v === null ? '' : fmt(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
