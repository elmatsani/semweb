# Panduan instalasi SEMWEB

Panduan ini untuk menjalankan SEMWEB di **komputer/server lokal** atau di **VPS pribadi**
memakai Docker. Login SSO institusi belum disertakan; sebagai gantinya tersedia login
sederhana dengan satu kata sandi bersama.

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

Buka `.env` dengan editor teks dan isi setidaknya:

```ini
SEMWEB_PASSWORD=kata-sandi-yang-kuat
SEMWEB_SECRET_KEY=hasil-perintah-di-bawah
```

Buat kunci rahasia dengan:

```bash
openssl rand -hex 32
```

Semua pilihan konfigurasi dijelaskan di dalam `.env.example`.

## 3a. Menjalankan di komputer/server lokal

```bash
docker compose up -d --build
```

Proses pertama memerlukan beberapa menit untuk membangun image. Setelah selesai, buka
<http://localhost:8080> dan masuk dengan kata sandi dari `.env`.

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
   SEMWEB_PASSWORD=kata-sandi-yang-kuat
   SEMWEB_SECRET_KEY=hasil-openssl-rand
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

## 7. Masalah umum

- **Halaman menampilkan "Server belum bisa dihubungi"**: periksa `docker compose ps` dan
  `docker compose logs api`.
- **Harus masuk ulang setiap kontainer dijalankan ulang**: isi `SEMWEB_SECRET_KEY` di `.env`.
- **Tidak bisa masuk di HTTPS lalu kembali ke halaman login**: pastikan membuka lewat
  `https://`, karena `SEMWEB_COOKIE_SECURE=1` membuat cookie hanya terkirim lewat HTTPS.
- **Port 8080 sudah dipakai**: ganti `SEMWEB_PORT` di `.env`.
