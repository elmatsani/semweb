# Laporan Lengkap dengan bantuan AI

SEMWEB dapat membuat **Laporan Lengkap** hasil SEM-PLS: tabel dan angka disusun otomatis dari
analisis, sedangkan teks analisis tiap bagian ditulis AI lalu dapat disunting sebelum diunduh
sebagai Word atau PDF.

## 1. Isi informasi penelitian bersama unggahan CSV

Setelah CSV diunggah di langkah **Data**, isi kotak **Informasi penelitian untuk Laporan
Lengkap** (boleh dilengkapi kapan saja, tersimpan bersama proyek):

- judul penelitian, peneliti, lembaga, tahun (untuk sampul);
- latar belakang dan masalah, tujuan dan pertanyaan penelitian, data dan sampel;
- konstruk: kode (diambil otomatis dari awalan nama kolom, mis. `TKS1`, `TKS2` → `TKS`; harus
  sama dengan nama konstruk di model), nama lengkap, dan definisi singkat;
- butir pernyataan indikator (opsional, satu baris per indikator, mis.
  `TKS1: Warga memahami program pengelolaan sampah desa`);
- daftar pustaka (opsional; AI hanya mengutip rujukan dari daftar ini atau rujukan metodologi
  PLS-SEM yang umum);
- arahan untuk AI (opsional, mis. pembaca sasaran dan gaya bahasa).

## 2. Susun laporan di tab Laporan Lengkap (AI)

Setelah analisis (sebaiknya dengan bootstrapping) selesai, buka tab **Laporan Lengkap (AI)**
dan tekan **Susun laporan dengan AI**. AI menulis bagian hasil lebih dulu (metode, statistik
deskriptif, model pengukuran, model struktural dan uji hipotesis, analisis lanjutan bila ada),
lalu pembahasan, kesimpulan, rekomendasi, keterbatasan, dan terakhir ringkasan eksekutif.
Setiap bagian bisa dibuka untuk disunting, diperbaiki dengan arahan tambahan, atau dikembalikan
ke teks sebelumnya. Label dan arah dugaan hipotesis diatur di tab yang sama.

Susunan laporan:

1. Sampul dan Ringkasan Eksekutif
2. Pendahuluan: latar belakang dan tujuan; tabel konstruk dan daftar hipotesis
3. Metode Penelitian: data dan prosedur; pengaturan analisis
4. Hasil dan Analisis: statistik deskriptif, evaluasi model pengukuran, evaluasi model
   struktural dan uji hipotesis (dengan diagram), analisis lanjutan (mediasi, moderasi,
   Q²/PLSpredict, IPMA, multigrup, model gabungan); setiap subbab diakhiri teks analisis
5. Pembahasan
6. Kesimpulan dan Rekomendasi (termasuk keterbatasan)
7. Daftar Pustaka

Format teks: baris kosong memisahkan paragraf, `- ` membuat butir, `1. ` membuat daftar
bernomor, `### ` membuat subjudul, dan baris berawalan `|` membuat tabel.

Yang dikirim ke layanan AI hanya hasil statistik agregat (statistik deskriptif per indikator,
loading, reliabilitas, koefisien, p, R², dan seterusnya) dan informasi penelitian; data
responden tidak dikirim. AI diminta tidak mengarang angka atau rujukan dan menandai fakta yang
belum ada dengan `[Lengkapi: ...]`. Periksa setiap teks sebelum dipakai.

## Analisis di dalam kelompok (within)

Bila responden berasal dari beberapa kelompok (mis. desa), pilih kolom kelompok pada
**Analisis di dalam kelompok** di langkah Analisis. Setiap indikator dikurangi rata-rata
kelompoknya (setara efek tetap kelompok), bootstrapping diambil terstratifikasi per kelompok,
dan model gabungan (tanpa pemusatan) ikut diestimasi serta di-bootstrap sebagai pembanding.
Statistik deskriptif dan IPMA tetap memakai data asli. Analisis multigrup belum bisa dipakai
bersama pemusatan per kelompok.

## Mengaktifkan AI (admin)

Tanpa kunci API, tab Laporan Lengkap tetap bisa dipakai dengan menulis teks sendiri.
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
