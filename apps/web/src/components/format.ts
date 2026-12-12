import { formatNumber } from '../i18n'

/** Format angka 3 digit sesuai bahasa aktif (desimal koma untuk Indonesia). */
export function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '–'
  return formatNumber(v, 3)
}

export function fmtP(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '–'
  return v < 0.001 ? `< ${formatNumber(0.001, 3)}` : formatNumber(v, 3)
}
