const nf = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 3, maximumFractionDigits: 3 })

/** Format angka gaya Indonesia (desimal koma), 3 digit. */
export function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '–'
  return nf.format(v)
}

export function fmtP(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '–'
  return v < 0.001 ? '< 0,001' : nf.format(v)
}
