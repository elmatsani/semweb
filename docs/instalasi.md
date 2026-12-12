# Panduan instalasi SEMWEB

Panduan ini untuk menjalankan SEMWEB di **komputer/server lokal** atau di **VPS pribadi**
memakai Docker. Setiap pengguna memiliki akun sendiri (email dan kata sandi) dan hanya
melihat proyeknya sendiri. Login SSO institusi belum disertakan.

## 1. Yang dibutuhkan

- Docker Engine 24 atau lebih baru beserta plugin Docker Compose
  (`docker compose version` harus berjalan).
  Di Windows/macOS cukup memasang Docker Desktop.
- Git, untuk mengunduh kode.
- Sumber daya minimal: 2 vCPU, 2 GB RAM, 5 GB disk. Bootstrapping memakai semua core,
  jadi makin banyak core makin cepat.

## 2. Unduh kode dan siapkan konfigurasi

```bash
git clone https://github.com/elmatsani/semweb.git
cd semweb
cp .env.example .env
```

Buka `.env` dengan editor teks. Untuk akun admin pertama ada dua cara:

- **Cara mudah:** biarkan `SEMWEB_ADMIN_EMAIL` kosong. Setelah SEMWEB berjalan, buka
  halamannya dan klik **Buat akun admin**; orang pertama yang mendaftar menjadi admin.
  Lakukan segera, sebelum server dibuka untuk orang lain.
- **Lewat `.env`:** isi

  ```ini
  SEMWEB_ADMIN_EMAIL=admin@domainanda.id
  SEMWEB_ADMIN_PASSWORD=kata-sandi-yang-kuat
  ```

  Akun ini dibuat otomatis saat SEMWEB mulai, hanya bila belum ada pengguna.

Pilih juga siapa yang boleh mendaftar lewat `SEMWEB_REGISTRATION` (`open`, `approval`,
atau `closed`). Semua pilihan konfigurasi dijelaskan di dalam `.env.example`.

### Mengelola pengguna

Admin membuka menu akun (pojok kanan atas) → **Kelola pengguna** untuk menambah akun,
menjadikan pengguna lain admin, menyetujui pendaftaran (`SEMWEB_REGISTRATION=approval`),
menonaktifkan akun, membuat tautan atur ulang kata sandi, atau menghapus akun beserta datanya.

### Email untuk "Lupa kata sandi"

Isi bagian `SEMWEB_SMTP_*` di `.env` agar tautan atur ulang kata sandi dikirim lewat email.
Bila SMTP belum diatur, tautan itu ditulis ke log API dan bisa disalin oleh pengelola server:

```bash
docker compose logs api | grep reset-password        # Linux/macOS
docker compose logs api | findstr reset-password     # Windows PowerShell
```

## 3a. Menjalankan di komputer/server lokal

```bash
docker compose up -d --build
```

Proses pertama memerlukan beberapa menit untuk membangun image. Setelah selesai, buka
<http://localhost:8080>, lalu daftar atau masuk dengan akun Anda.

Agar bisa dibuka dari komputer lain di jaringan kantor/rumah, ubah di `.env`:

```ini
SEMWEB_BIND=0.0.0.0
```

lalu jalankan ulang `docker compose up -d`. Alamatnya menjadi `http://<IP-server>:8080`.

> Tanpa HTTPS, kata sandi dan data dikirim tanpa enkripsi di jaringan. Untuk jaringan
> yang tidak sepenuhnya dipercaya, gunakan cara 3b.

## 3b. Menjalankan di VPS dengan domain dan HTTPS

1. Arahkan nama domain (mis. `semweb.domainanda.id`) ke IP VPS lewat record DNS `A`.
2. Pastikan port 80 dan 443 terbuka di firewall VPS.
3. Di `.env`, isi:

   ```ini
   SEMWEB_ADMIN_EMAIL=admin@domainanda.id
   SEMWEB_ADMIN_PASSWORD=kata-sandi-yang-kuat
   SEMWEB_PUBLIC_URL=https://semweb.domainanda.id
   SEMWEB_DOMAIN=semweb.domainanda.id
   SEMWEB_COOKIE_SECURE=1
   SEMWEB_BIND=127.0.0.1
   ```

4. Jalankan dengan profil `https`:

   ```bash
   docker compose --profile https up -d --build
   ```

Caddy mengurus sertifikat HTTPS (Let's Encrypt) secara otomatis. Buka
`https://semweb.domainanda.id`.

## 4. Pemeliharaan

| Keperluan | Perintah |
|---|---|
| Melihat status | `docker compose ps` |
| Melihat log | `docker compose logs -f api` (bootstrapping: `docker compose logs -f worker`) |
| Menghentikan | `docker compose down` |
| Memperbarui ke versi terbaru | `git pull && docker compose up -d --build` (tambahkan `--profile https` bila memakai HTTPS) |
| Mencadangkan basis data proyek | `docker compose exec db pg_dump -U semweb semweb > cadangan-semweb.sql` |
| Menghapus semua data | `docker compose down -v` (menghapus dataset, proyek, hasil, dan sertifikat Caddy) |

## 5. Data dan privasi

- Setiap pengguna hanya melihat proyek, dataset, dan hasil analisisnya sendiri.
- Saat memperbarui dari versi sebelum ada akun, semua proyek lama otomatis menjadi milik
  akun admin pertama. Tidak ada data yang dihapus. Sebaiknya cadangkan basis data dulu
  (lihat tabel Pemeliharaan).
- Kata sandi disimpan sebagai hash scrypt, bukan teks asli.
- Dataset yang diunggah disimpan di volume Docker `semweb-data`; proyek dan hasil analisis
  disimpan di basis data PostgreSQL (volume `semweb-db`).
- Dataset dan hasil yang **tidak disimpan sebagai proyek** dihapus otomatis bila tidak dibuka
  selama `SEMWEB_RETENTION_DAYS` hari (bawaan 30). Dataset dalam proyek disimpan sampai
  proyeknya dihapus; menghapus proyek juga menghapus datasetnya.
- Tidak ada data yang dikirim ke layanan pihak ketiga; semua aset disajikan dari server sendiri.
- Hapus kolom identitas responden (nama, email, NIK, nomor telepon) sebelum mengunggah.
  SEMWEB juga memberi peringatan bila mendeteksi kolom seperti itu.

## 6. Batas bawaan

| Pengaturan | Bawaan |
|---|---|
| Ukuran file unggahan | 20 MB (`SEMWEB_MAX_UPLOAD_MB`) |
| Resampel bootstrap | maks 2.000 (`SEMWEB_MAX_BOOTSTRAP`) |
| Baris data untuk bootstrap | maks 2.000 |
| Bootstrapping bersamaan | 2 (`SEMWEB_MAX_CONCURRENT_BOOTSTRAPS`); permintaan lain menunggu di antrean |
| Lama sesi login | 12 jam (`SEMWEB_SESSION_HOURS`) |
| Percobaan login gagal | 10 kali per 15 menit per alamat IP |
| Masa berlaku tautan atur ulang sandi | 60 menit (`SEMWEB_RESET_MINUTES`) |

## 7. Masalah umum

- **Halaman menampilkan "Server belum bisa dihubungi"**: periksa `docker compose ps` dan
  `docker compose logs api`.
- **Lupa kata sandi admin dan SMTP belum diatur**: klik "Lupa kata sandi", lalu ambil tautannya
  dari `docker compose logs api` (lihat bagian Email di atas).
- **Tidak bisa masuk di HTTPS lalu kembali ke halaman login**: pastikan membuka lewat
  `https://`, karena `SEMWEB_COOKIE_SECURE=1` membuat cookie hanya terkirim lewat HTTPS.
- **Port 8080 sudah dipakai**: ganti `SEMWEB_PORT` di `.env`.
