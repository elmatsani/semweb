import type { ModelReportInfo } from '../../api/types'

/** Isian awal Laporan Model (format OR TKPEKM). */
export const emptyReportInfo: ModelReportInfo = {
  title: '',
  program: '',
  organization: '',
  institution: 'Badan Riset dan Inovasi Nasional',
  year: String(new Date().getFullYear()),
  city: '',
  date: '',
  team: [
    { role: 'Ketua', name: '', affiliation: '' },
    { role: 'Anggota', name: '', affiliation: '' },
  ],
  constructs: [],
  hypotheses: [],
  sections: {},
  include_appendix: true,
}
