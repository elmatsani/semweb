// Semua teks antarmuka disimpan di file terjemahan agar bahasa lain bisa
// ditambahkan tanpa mengubah komponen. Bahasa bawaan: Indonesia.
import en from './en.json'
import id from './id.json'

type Messages = Record<string, string>

export const LANGUAGES = ['id', 'en'] as const
export type Language = (typeof LANGUAGES)[number]

const STORAGE_KEY = 'semweb.lang'
const LOCALES: Record<Language, string> = { id: 'id-ID', en: 'en-US' }
const catalogs: Record<Language, Messages> = { id, en }

function initial(): Language {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved && (LANGUAGES as readonly string[]).includes(saved)) return saved as Language
  } catch {
    // localStorage tidak tersedia (mode privat); pakai bawaan.
  }
  return 'id'
}

let lang: Language = initial()
let current: Messages = catalogs[lang]
if (typeof document !== 'undefined') document.documentElement.lang = lang

export function language(): Language {
  return lang
}

/** Kode locale untuk Intl (format angka dan tanggal). */
export function locale(): string {
  return LOCALES[lang]
}

export function setLanguage(next: Language): void {
  lang = next
  current = catalogs[next]
  document.documentElement.lang = next
  try {
    localStorage.setItem(STORAGE_KEY, next)
  } catch {
    // abaikan
  }
}

export function hasKey(key: string): boolean {
  return key in current || key in catalogs.id
}

export function t(key: string, params: Record<string, string | number> = {}): string {
  const template = current[key] ?? catalogs.id[key] ?? key
  return template.replace(/\{(\w+)\}/g, (_, name: string) =>
    name in params ? String(params[name]) : `{${name}}`,
  )
}

const formats = new Map<string, Intl.NumberFormat>()

/** Format angka sesuai bahasa aktif (desimal koma untuk Indonesia, titik untuk Inggris). */
export function formatNumber(v: number, minDigits: number, maxDigits = minDigits): string {
  const key = `${lang}:${minDigits}:${maxDigits}`
  let nf = formats.get(key)
  if (!nf) {
    nf = new Intl.NumberFormat(locale(), {
      minimumFractionDigits: minDigits,
      maximumFractionDigits: maxDigits,
    })
    formats.set(key, nf)
  }
  return nf.format(v)
}
