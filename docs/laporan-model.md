# Laporan Model (format Panduan OR TKPEKM)

SEMWEB dapat membuat **Laporan Model** berformat Panduan OR TKPEKM (BRIN) langsung dari hasil
analisis PLS-SEM. Buka tab **Laporan Model** di langkah Hasil.

## Yang diisi otomatis

- Halaman judul dan tabel tim penyusun (dari isian identitas)
- BAB II B: tabel dimensi (kode, nama, lapis, jumlah indikator) dan daftar hipotesis
- BAB III A: diagram model struktural hasil estimasi
- BAB III B: ringkasan kualitas pengukuran (loading, rho_C, AVE, HTMT, VIF), tabel uji hipotesis
  (H, jalur, β, t, p, status Didukung/Tidak didukung, dan β gabungan bila analisis per kelompok),
  R², Q² dan PLSpredict, efek tidak langsung yang signifikan, serta IPMA bila sudah dijalankan
- Lampiran: seluruh hasil analisis SEMWEB (sama dengan Laporan Word biasa)

## Yang diisi pengguna

- Identitas: judul model, kegiatan, organisasi riset, lembaga, tahun, kota dan tanggal, tim
- Nama lengkap dan lapis tiap konstruk
- Label hipotesis (H1, H2, ...) dan arah dugaan (positif/negatif) tiap jalur
- Narasi tiap bab: kata pengantar, abstraksi, BAB I, BAB II, pembahasan BAB III, BAB IV,
  BAB V, ucapan terima kasih, daftar pustaka, lampiran. Bagian yang kosong ditulis
  `[Lengkapi: ...]` agar mudah dilengkapi di Word.

Format teks narasi: baris kosong memisahkan paragraf, `- ` membuat butir, `1. ` membuat daftar
bernomor, `### ` membuat subjudul, dan baris berawalan `|` membuat tabel:

```
| Pihak | Peran |
|---|---|
| Pemerintah desa | Memimpin diagnosis |
```

Isian tersimpan bersama proyek.

## Analisis di dalam kelompok (within)

Bila responden berasal dari beberapa kelompok (mis. desa), pilih kolom kelompok pada
**Analisis di dalam kelompok** di langkah Analisis. Setiap indikator dikurangi rata-rata
kelompoknya (setara efek tetap kelompok), bootstrapping diambil terstratifikasi per kelompok,
dan model gabungan (tanpa pemusatan) ikut diestimasi serta di-bootstrap sebagai pembanding.
Statistik deskriptif dan IPMA tetap memakai data asli. Analisis multigrup belum bisa dipakai
bersama pemusatan per kelompok.

## Di luar cakupan SEMWEB

Analisis yang bukan PLS-SEM, seperti NCA, ICC, indeks komposit dengan bobot AHP dan simulasi
Monte Carlo, CVPAT, atau korelasi dengan data observasi, perlu dihitung dengan alat lain lalu
ditempel ke narasi.

## Draf narasi oleh AI (opsional)

Bila admin mengisi kunci API AI, setiap bagian narasi di tab Laporan Model mendapat tombol
**Draf AI** / **Perbaiki dengan AI** dan kotak arahan opsional. Tombol muncul setelah judul
bagian diklik. Yang dikirim ke layanan AI hanya ringkasan hasil analisis (tingkat konstruk),
identitas, nama konstruk, hipotesis, dan bagian lain yang sudah ditulis; data responden tidak
dikirim. AI diminta tidak mengarang angka atau rujukan dan menandai fakta yang belum ada dengan
`[Lengkapi: ...]`. Tombol **Kembalikan teks sebelumnya** membatalkan draf terakhir.

Pengaturan di `.env` (satu folder dengan `docker-compose.yml`), isi salah satu kunci:

- `SEMWEB_OPENAI_API_KEY`: kunci dari platform.openai.com (awalan `sk-`).
- `SEMWEB_ANTHROPIC_API_KEY`: kunci dari console.anthropic.com (awalan `sk-ant-`).
- `SEMWEB_AI_PROVIDER`: `auto` (bawaan, dipilih dari kunci yang diisi), `openai`, atau
  `anthropic`.
- `SEMWEB_AI_MODEL`: kosong = bawaan (`gpt-6.3-astra` untuk OpenAI, `claude-opus-5-5` untuk
  Anthropic).
- `SEMWEB_OPENAI_MODEL`: khusus OpenAI, model utama (menggantikan `SEMWEB_AI_MODEL`).
- `SEMWEB_OPENAI_FALLBACK_MODEL`: khusus OpenAI, daftar model cadangan dipisah koma, mis.
  `gpt-6.2-sol,gpt-5.6-luna`. Bila model utama gagal (tidak tersedia, kuota habis, galat
  server), model berikutnya dicoba berurutan; kunci yang ditolak tidak dicoba ulang.
- `SEMWEB_AI_EFFORT`: tingkat penalaran, `medium` (bawaan), `low`, atau `high`.

Setelah mengubah `.env`, jalankan `docker compose up -d` agar kontainer memakai nilai baru.
Periksa dengan `docker compose exec api python -c "from app import ai_draft; print(ai_draft.provider(), ai_draft.model_name())"`.

Biaya dibebankan ke akun pemilik kunci API. Perhatikan kebijakan lembaga tentang pengiriman
teks penelitian ke layanan luar sebelum mengaktifkannya.
