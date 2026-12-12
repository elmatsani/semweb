// Tipe respons API (lihat apps/api/app/serialize.py).

export type Matrix = { rows: string[]; cols: string[]; values: (number | null)[][] }

export type ColumnProfile = {
  name: string
  type: 'numerik' | 'teks'
  missing: number
  unique: number
  valid_name: boolean
  possible_identity: boolean
}

export type Dataset = {
  id: string
  filename: string
  n_rows: number
  columns: string[]
  profile: ColumnProfile[]
  preview: { columns: string[]; rows: (string | number | null)[][] }
  warnings?: string[]
}

export type ConstructSpec = { name: string; mode: 'reflective' | 'formative'; indicators: string[] }
export type PathSpec = { from: string; to: string }
export type InteractionMethod = 'two_stage' | 'product_indicator'
/** Efek moderasi: moderator memoderasi pengaruh iv. Nama konstruknya `iv*moderator`. */
export type InteractionSpec = { iv: string; moderator: string; method: InteractionMethod }
export type ModelSpec = { constructs: ConstructSpec[]; paths: PathSpec[]; interactions?: InteractionSpec[] }

export type AnalysisSettings = {
  weighting: 'path' | 'factor' | 'centroid'
  missing: 'mean' | 'casewise'
  missing_value: number | null
  /** Consistent PLS (PLSc): konstruk reflektif sebagai common factor. */
  consistent?: boolean
  /** Kolom kelompok untuk memusatkan indikator per kelompok (analisis within). */
  center_by?: string | null
}

export type PLSResult = {
  settings?: AnalysisSettings & { max_iter?: number; tol?: number }
  /** Jumlah kelompok bila indikator dipusatkan per kelompok. */
  n_groups?: number | null
  n: number
  n_original: number
  missing_counts: Record<string, number>
  iterations: number
  converged: boolean
  warnings: string[]
  constructs: string[]
  outer: {
    construct: string
    indicator: string
    mode?: 'reflective' | 'formative'
    loading: number
    weight: number
    vif?: number | null
  }[]
  reliability: {
    construct: string
    alpha: number | null
    rho_c: number | null
    rho_a: number | null
    ave: number | null
  }[]
  htmt: Matrix
  fornell_larcker: Matrix
  cross_loadings: Matrix
  construct_correlations: Matrix
  /** Statistik deskriptif indikator (analisis lama mungkin belum punya). */
  descriptives?: Descriptive[]
  /** Skor variabel laten terstandardisasi, satu baris per observasi. */
  scores?: Scores
  /** Kecocokan model; null bila belum didukung (moderasi/orde tinggi). */
  model_fit?: ModelFit | null
  paths: { from: string; to: string; coefficient: number }[]
  r_squared: { construct: string; r2: number; r2_adj: number }[]
  formative?: string[]
  /** Konstruk orde tinggi (dua tahap) beserta dimensinya. */
  higher_order?: { name: string; dimensions: string[]; mode: 'reflective' | 'formative' }[]
  f_squared?: { from: string; to: string; f2: number | null }[]
  inner_vif?: { from: string; to: string; vif: number | null }[]
  interactions?: { name: string; iv: string; moderator: string; method: InteractionMethod }[]
  simple_slopes?: SimpleSlope[]
  total_effects?: { from: string; to: string; direct: number | null; indirect: number | null; total: number | null }[]
  indirect_effects?: { route: string; from: string; through: string[]; to: string; effect: number | null }[]
}

export type BootRow = {
  original: number
  mean: number
  sd: number
  t: number | null
  p: number | null
  ci_lower: number
  ci_upper: number
}

export type BootstrapResult = {
  n_requested: number
  n_valid: number
  seed: number
  ci: number
  warnings: string[]
  paths: (BootRow & { from: string; to: string })[]
  loadings: (BootRow & { construct: string; indicator: string })[]
  weights?: (BootRow & { construct: string; indicator: string })[]
  indirect?: (BootRow & { route: string; from: string; through: string[]; to: string })[]
  total_indirect?: (BootRow & { from: string; to: string })[]
  total_effects?: (BootRow & { from: string; to: string })[]
  r_squared?: (BootRow & { construct: string })[]
  htmt?: (BootRow & { a: string; b: string })[]
  mediation?: MediationRow[]
}

export type MediationRow = {
  route: string
  from: string
  through: string[]
  to: string
  indirect: number | null
  indirect_significant: boolean
  direct: number | null
  direct_significant: boolean | null
  type: 'complementary' | 'competitive' | 'indirect_only' | 'direct_only' | 'no_effect'
  type_label: string
}

export type PredictOptions = { k: number; reps: number; technique: 'DA' | 'EA'; omission_distance: number }

export type PredictResult = {
  k: number
  reps: number
  seed: number
  technique: 'DA' | 'EA'
  omission_distance: number
  items: {
    indicator: string
    construct: string
    q2_predict: number | null
    pls_rmse: number | null
    pls_mae: number | null
    lm_rmse: number | null
    lm_mae: number | null
  }[]
  summary: { level: 'high' | 'medium' | 'low' | 'none'; better_than_lm: number; items: number; q2_all_positive: boolean }
  q2: { construct: string; sso: number | null; sse: number | null; q2: number | null }[]
  warnings: string[]
}

export type MGAOptions = {
  group_column: string
  groups: [string, string]
  n_boot: number
  n_perm: number
  seed: number
}

export type GroupColumn = { column: string; values: { value: string; count: number }[] }

export type MGAPath = {
  from: string
  to: string
  overall: number | null
  beta_a: number | null
  beta_b: number | null
  diff: number | null
  se_a: number | null
  se_b: number | null
  p_a: number | null
  p_b: number | null
  p_henseler: number | null
  p_henseler_one: number | null
  t_param: number | null
  p_param: number | null
  t_welch: number | null
  df_welch: number | null
  p_welch: number | null
  p_perm: number | null
}

export type MicomRow = {
  construct: string
  c: number | null
  c_q05: number | null
  compositional: boolean
  mean_diff: number | null
  mean_lo: number | null
  mean_hi: number | null
  equal_mean: boolean
  var_diff: number | null
  var_lo: number | null
  var_hi: number | null
  equal_var: boolean
  invariance: 'full' | 'partial' | 'none'
}

export type MGAResult = {
  group_column: string
  groups: [string, string]
  n: [number, number]
  n_boot: number
  n_perm: number
  seed: number
  paths: MGAPath[]
  r_squared: { construct: string; r2_a: number | null; r2_b: number | null }[]
  outer: {
    indicator: string
    construct: string
    loading_a: number | null
    loading_b: number | null
    weight_a: number | null
    weight_b: number | null
  }[]
  micom: MicomRow[]
  warnings: string[]
}

export type IPMAOptions = { target: string; scale_min: number | null; scale_max: number | null }

export type IPMAResult = {
  target: string
  scale_min: number | null
  scale_max: number | null
  target_performance: number | null
  constructs: { construct: string; importance: number | null; performance: number | null; total_effect: number | null }[]
  indicators: { indicator: string; construct: string; importance: number | null; performance: number | null; weight: number | null }[]
  warnings: string[]
}

export type Analysis = {
  id: string
  type: 'pls' | 'bootstrap'
  dataset_id: string
  result: PLSResult
  bootstrap: BootstrapResult | null
  predict?: PredictResult | null
  mga?: MGAResult | null
  ipma?: IPMAResult | null
  pooled?: PooledResult | null
}

export type Validation = { valid: boolean; problems: string[]; spec: ModelSpec | null }

/** Isi proyek yang disimpan: semua yang perlu untuk melanjutkan pekerjaan. */
export type ProjectState = {
  dataset_id: string | null
  analysis_id: string | null
  spec: ModelSpec
  layout: Record<string, unknown>
  settings: AnalysisSettings
  n_boot: number
  seed: number
  report_info?: ReportInfo
  /** Isian lama Laporan Model (format OR TKPEKM); hanya dibaca untuk migrasi. */
  model_report?: { title?: string; constructs?: { code: string; name: string }[] }
}

/** Hasil model gabungan (tanpa pemusatan per kelompok) sebagai pembanding analisis within. */
export type PooledResult = {
  n: number
  paths: { from: string; to: string; coefficient: number | null; p: number | null }[]
  r_squared: { construct: string; r2: number | null }[]
  bootstrapped: boolean
}

/** Informasi penelitian (diisi saat unggah data) dan teks bagian Laporan Lengkap. */
export type ReportInfo = {
  title: string
  authors: string
  institution: string
  year: string
  background: string
  objectives: string
  data_description: string
  indicator_labels: string
  ai_notes: string
  references: string
  constructs: { code: string; name: string; definition: string }[]
  hypotheses: { label: string; from: string; to: string; sign: 'positif' | 'negatif' }[]
  sections: Record<string, string>
}

export type ReportSection = { key: string; title: string; hint: string; phase: number }

export type SectionDraft = { section: string; text: string; model: string; warnings: string[] }

export type ReportTemplate = {
  ai_enabled?: boolean
  ai_provider?: string | null
  sections: ReportSection[]
}

export type ProjectSummary = {
  id: string
  name: string
  created_at: string
  updated_at: string
  dataset: { id: string; filename: string; n_rows: number } | null
}

export type Project = ProjectSummary & { state: Partial<ProjectState> }

export type Job = {
  id: string
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  done: number
  total: number
  analysis_id: string | null
  error: string | null
  cancel_requested: boolean
  /** Jumlah pekerjaan lain yang antre di depan (hanya saat status queued). */
  queue_position: number | null
}

export type SimpleSlope = {
  interaction: string
  iv: string
  moderator: string
  target: string
  method: InteractionMethod
  b_iv: number
  b_mod: number
  b_int: number
  slope_low: number
  slope_mean: number
  slope_high: number
  intercept_low: number
  intercept_mean: number
  intercept_high: number
}

export type Descriptive = {
  indicator: string
  n: number
  missing: number
  mean: number | null
  sd: number | null
  min: number | null
  median: number | null
  max: number | null
  skewness: number | null
  kurtosis: number | null
}

export type Scores = { cols: string[]; values: (number | null)[][] }

export type ModelFit = {
  measures: { measure: 'srmr' | 'd_uls' | 'd_g' | 'chi2' | 'nfi'; saturated: number | null; estimated: number | null }[]
  warnings: string[]
}
