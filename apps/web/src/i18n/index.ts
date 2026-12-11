// Semua teks antarmuka disimpan di file terjemahan agar bahasa lain bisa
// ditambahkan tanpa mengubah komponen. Bahasa bawaan: Indonesia.
import id from './id.json'

type Messages = Record<string, string>

const catalogs: Record<string, Messages> = { id }
let current: Messages = catalogs.id

export function setLanguage(lang: string): void {
  current = catalogs[lang] ?? catalogs.id
}

export function t(key: string, params: Record<string, string | number> = {}): string {
  const template = current[key] ?? catalogs.id[key] ?? key
  return template.replace(/\{(\w+)\}/g, (_, name: string) =>
    name in params ? String(params[name]) : `{${name}}`,
  )
}
