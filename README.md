# SEMWEB

Aplikasi analisis **SEM-PLS berbasis web** untuk peneliti, dengan antarmuka berbahasa Indonesia.
Sasaran awal: dipakai peneliti dan perekayasa BRIN, dipasang di infrastruktur dalam negeri.

> Status: Fase 1 (MVP) selesai, Fase 2 sedang berjalan. Lihat [Roadmap](#roadmap-fase-1).

## Struktur repo

```
semweb/
├── apps/
│   ├── api/                 # FastAPI (Python)
│   └── web/                 # React + TypeScript + Vite
├── packages/
│   └── engine/              # semweb_engine: mesin PLS-SEM (Python murni, NumPy)
│       └── tests/fixtures/  # golden fixture dari seminr
└── tools/
    └── seminr-oracle/       # skrip R pembuat golden fixture
```

## Mesin PLS (`packages/engine`)

`semweb_engine` adalah paket Python murni tanpa ketergantungan web. Fase 1 mendukung:

- Definisi model lewat sintaks teks (gaya lavaan/seminr) atau JSON, dengan validasi
  (siklus, konstruk tanpa indikator, indikator ganda, kolom tidak ada) dan pesan galat
  berbahasa Indonesia.
- Penanganan nilai hilang: penggantian rata-rata atau casewise deletion, kode hilang (mis. `-99`).
- Algoritma PLS-SEM iteratif, skema bobot dalam *path* (bawaan), *factor*, *centroid*;
  Mode A (reflektif); konvergensi 1e-7, maks 300 iterasi.
- Outer model: outer weight, outer loading, cross-loading, Cronbach's alpha, rho_C, rho_A, AVE,
  HTMT, Fornell-Larcker.
- Inner model: path coefficient, R², R² adjusted.
- Bootstrapping: CI persentil, t, p dua arah; deterministik dengan seed, bisa paralel.
- Statistik deskriptif (mean, SD, min, median, max, skewness, kurtosis).
- Analisis multigrup (`mga`): estimasi dan bootstrap per kelompok, uji beda jalur PLS-MGA
  Henseler (rumus sama dengan `seminr::estimate_pls_mga`), permutasi, t Welch dan parametrik,
  serta MICOM langkah 2-3.
- Konstruk orde tinggi (HOC) orde kedua dengan metode dua tahap seperti `seminr`
  (`Kualitas =~ Keandalan + Empati`, atau `<~` untuk HOC formatif).
- Consistent PLS (`PLSSettings(consistent=True)`), sama dengan `seminr::PLSc`, termasuk koreksi
  HOC (van Riel et al., 2017); ikut dihitung di bootstrap dan MGA.
- Model fit (`model_fit(result)`): SRMR, d_ULS, d_G, Chi², dan NFI untuk model jenuh dan
  model estimasi, dihitung seperti `cSEM` (d_G memakai logaritma natural seperti SmartPLS).
- IPMA (`ipma(result, target, scale_min, scale_max)`) seperti Ringle & Sarstedt (2016):
  kepentingan = efek total tak terstandar pada skor 0-100, performa = rata-rata skor 0-100.

Contoh:

```python
import pandas as pd
from semweb_engine import parse_syntax, estimate, bootstrap

spec = parse_syntax("""
# outer model (reflektif)
Kepuasan  =~ KP1 + KP2 + KP3
Loyalitas =~ LY1 + LY2 + LY3
# inner model
Loyalitas ~ Kepuasan
""")
data = pd.read_csv("survei.csv")
hasil = estimate(data, spec)
print(hasil.outer_loadings, hasil.reliability, hasil.htmt, hasil.r_squared)

boot = bootstrap(data, spec, n=2000, seed=1)
print(boot.paths)  # original, mean, sd, t, p, ci_lower, ci_upper
```

### Validasi kebenaran

Angka mesin dibandingkan dengan paket R [seminr](https://github.com/sem-in-r/seminr)
(dipakai **hanya** sebagai acuan uji, tidak di produksi) dengan toleransi 1e-6 pada dua model:
Corporate Reputation (Hair et al., dengan nilai hilang) dan ECSI (data `mobi`, 7 konstruk).
Selisih yang teramati saat ini di bawah 1e-14. Bootstrapping dibandingkan secara statistik
karena generator acak R dan NumPy berbeda.

Membuat ulang fixture (perlu R, seminr, jsonlite):

```bash
Rscript tools/seminr-oracle/generate_fixtures.R packages/engine/tests/fixtures
```

Model fit tidak ada di seminr, sehingga acuannya paket R [cSEM](https://github.com/FloSchuberth/cSEM)
(selisih teramati di bawah 1e-12):

```bash
Rscript tools/csem-oracle/generate_fit_fixtures.R packages/engine/tests/fixtures
```

Dataset di `tests/fixtures/` berasal dari paket seminr dan hanya dipakai untuk pengujian.

## Instalasi (Docker)

Untuk server lokal atau VPS pribadi, lihat **[docs/instalasi.md](docs/instalasi.md)**. Ringkasnya:

```bash
cp .env.example .env   # isi akun admin pertama (atau daftar sebagai pengguna pertama)
docker compose up -d --build
# buka http://localhost:8080
```

## Menjalankan saat pengembangan

Kebutuhan: Python ≥ 3.11, Node.js ≥ 20.

```bash
# Mesin + uji
cd packages/engine && pip install -e ".[dev]" && pytest

# API (http://127.0.0.1:8000, dokumentasi di /docs)
cd apps/api && pip install -r requirements-dev.txt && uvicorn app.main:app --reload

# Frontend (http://127.0.0.1:5173, /api diteruskan ke API)
cd apps/web && npm install && npm run dev
```

## Roadmap Fase 1

- [x] Kerangka monorepo, CI
- [x] Mesin PLS reflektif + golden test terhadap seminr
- [x] API: unggah CSV, validasi model, estimasi PLS, bootstrapping, ekspor XLSX
- [x] Antarmuka: unggah data, form dan sintaks model, tabel hasil, ekspor
- [x] Paket Docker Compose (lokal/VPS, HTTPS opsional)
- [x] Akun pengguna: daftar, masuk, lupa/atur ulang kata sandi (SMTP), profil, proyek per pengguna
- [ ] Login SSO institusi dan penyimpanan PostgreSQL (ditunda)

## Roadmap Fase 2

- [x] Editor model visual (React Flow): seret kolom ke kanvas untuk membuat konstruk, tarik
      panah antar konstruk untuk membuat jalur, tata letak otomatis; diagram hasil dengan
      loading, path coefficient, nilai p, dan R²
- [x] Laporan DOCX/PDF berbahasa Indonesia dengan interpretasi otomatis (loading, reliabilitas,
      AVE, HTMT, Fornell-Larcker, jalur dan uji hipotesis, R²) mengikuti ambang Hair et al.
- [ ] Model formatif (mode B), f² dan VIF
- [ ] Penyimpanan proyek (PostgreSQL)
- [ ] Antrean job bootstrapping (Celery + Redis)

## Roadmap Fase 4

- [x] Analisis multigrup (MGA) dan MICOM, misalnya per jenis kelamin
- [x] Konstruk orde tinggi (HOC), metode dua tahap, reflektif atau formatif
- [x] Consistent PLS (PLSc)
- [x] IPMA (peta kepentingan-kinerja)
- [x] Antarmuka berbahasa Inggris (pilih bahasa di kanan atas; pesan galat server dan laporan masih berbahasa Indonesia)
