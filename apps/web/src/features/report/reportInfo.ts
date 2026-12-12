import type { ColumnProfile, ProjectState, ReportInfo } from '../../api/types'

/** Isian awal informasi penelitian dan teks Laporan Lengkap. */
export const emptyReportInfo: ReportInfo = {
  title: '',
  authors: '',
  institution: '',
  year: String(new Date().getFullYear()),
  background: '',
  objectives: '',
  data_description: '',
  indicator_labels: '',
  ai_notes: '',
  references: '',
  constructs: [],
  hypotheses: [],
  sections: {},
}

/** Ambil isian dari proyek; isian lama Laporan Model (judul, nama konstruk) ikut dipakai. */
export function reportInfoFrom(st: Partial<ProjectState>): ReportInfo {
  if (st.report_info) return { ...emptyReportInfo, ...st.report_info }
  const old = st.model_report
  return {
    ...emptyReportInfo,
    title: old?.title ?? '',
    constructs: (old?.constructs ?? []).map((c) => ({ code: c.code, name: c.name, definition: '' })),
  }
}

/**
 * Tebak kode konstruk dari nama kolom indikator: kolom numerik berakhiran angka
 * (TKS1, TKS_2, KAP.3) dikelompokkan menurut awalannya; awalan dengan minimal dua kolom
 * dianggap konstruk.
 */
export function guessConstructs(profile: ColumnProfile[]): string[] {
  const counts = new Map<string, number>()
  for (const c of profile) {
    if (c.type !== 'numerik' || c.possible_identity) continue
    const m = /^(.*?[A-Za-z])[_.\- ]?\d+$/.exec(c.name)
    if (m) counts.set(m[1], (counts.get(m[1]) ?? 0) + 1)
  }
  return [...counts].filter(([, n]) => n >= 2).map(([p]) => p)
}

/** Baris konstruk untuk kode-kode tertentu, mempertahankan isian yang sudah ada. */
export function constructRows(info: ReportInfo, codes: string[]): ReportInfo['constructs'] {
  const known = new Map(info.constructs.map((c) => [c.code, c]))
  const rows = codes.map((code) => known.get(code) ?? { code, name: '', definition: '' })
  // Konstruk yang diisi pengguna tetapi tidak ada di daftar tetap disimpan.
  return [...rows, ...info.constructs.filter((c) => !codes.includes(c.code))]
}
