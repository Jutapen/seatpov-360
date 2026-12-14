[README.md](https://github.com/user-attachments/files/36327129/README.md)
# SeatPOV 360 — Sistem Multimedia (CBK2CAB3)

Website pratinjau pandangan 3D dari kursi bioskop (POV) sebelum membeli tiket, dilengkapi **pipeline ingest media**, **kompresi multi-rendisi H.264 + poster WebP**, **streaming adaptif HLS terenkripsi AES-128**, **token JWT berumur pendek + watermark ID penonton**, serta **alur pemesanan kursi anti double-booking**.

Alur 4 layar di browser (`http://localhost:8000`):
1. **Browse Film & Jam Tayang (`#/browse`)** — pilih tanggal (7 hari WIB), film berlisensi terbuka (CC BY 3.0), dan jam tayang, atau cek kode tiket.
2. **Pilih Kursi 2D (`#/seats`)** — denah 138 kursi (baris J terdekat layar sampai A) dengan status *tersedia*, *ditahan (5 menit)*, dan *terjual/tidak tersedia*.
3. **POV 3D & Trailer (`#/pov`)** — studio bioskop 3D (Three.js r128), jarak & sudut layar, indikator kenyamanan, mode film, pemutar HLS adaptif (`hls.js`), dan watermark ID penonton.
4. **Konfirmasi & Tiket Tersimpan (`#/ticket`)** — kunci kursi sementara (`hold`), isi data pemesan, pembayaran simulasi, dan tiket berkode unik (`SP...`).

---

## 1. Menjalankan di Lokal (Linux / WSL)

```bash
# 1) Kebutuhan sistem (sekali saja)
sudo apt install -y ffmpeg openssl python3-venv curl

# 2) Lingkungan Python
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3) Pipeline media dengan trailer asli (Big Buck Bunny, © Blender Foundation, CC BY 3.0)
cd media
mkdir -p src reports
curl -fL -o src/bbb_trailer_1080p.mov https://download.blender.org/peach/trailer/trailer_1080p.mov
python3 ingest.py src/bbb_trailer_1080p.mov --id bbb --title "Big Buck Bunny" | tee reports/ingest_bbb.md
bash make_hls.sh ingest/bbb/source_norm.mp4
python3 measure.py | tee reports/measure.md
python3 quality.py ingest/bbb/source_norm.mp4 --seconds 0
cd ..

# 4) Jalankan server (API + database SQLite + 4 layar frontend)
export SEATPOV_SECRET="ganti-dengan-kata-acak-panjang-minimal-32-karakter"
uvicorn backend.main:app --reload
# Buka http://localhost:8000
```

## 2. Pengujian Otomatis (42 Uji)

```bash
python -m pytest -v
```
- `tests/test_security.py` (**19 uji**): token palsu/kedaluwarsa/dimodifikasi, kunci AES 16 byte, batas laju sesi & kunci, blokir unduh `enc.key`, anti path traversal.
- `tests/test_media.py` (**16 uji**): parser PSNR/SSIM/loudnorm, ffprobe, aturan validasi ingest, dan uji ingest ujung-ke-ujung dengan ffmpeg.
- `tests/test_booking.py` (**7 uji**): header keamanan HTTP, katalog film & jadwal, alur `hold -> confirm -> pay -> ticket`, kedaluwarsa hold, dan **uji balapan 10 thread memesan kursi yang sama secara bersamaan** (tepat 1 menang `200`, 9 ditolak `409`).

---

## 3. Struktur Proyek

```
seatpov/
├─ backend/
│  ├─ main.py                 FastAPI utama, security headers, static mount, /api/health
│  ├─ config.py               Konfigurasi & variabel lingkungan (.env.example)
│  ├─ db.py                   SQLite (WAL, BEGIN IMMEDIATE) & PostgreSQL, skema anti double-booking
│  ├─ layout.py               Geometri & aturan 138 kursi studio
│  ├─ seed.py                 Isi otomatis katalog film CC BY 3.0 + jadwal 7 hari WIB
│  ├─ booking.py              Logika hold, kedaluwarsa malas, confirm, bayar simulasi, tiket
│  └─ routes/{movies,bookings,stream}.py
├─ media/
│  ├─ ingest.py               Akuisisi: SHA-256, ffprobe, downmix stereo, EBU R128 (-16 LUFS), poster WebP
│  ├─ make_hls.sh             Kompresi & Keamanan: 3 rendisi H.264 + HLS + enkripsi AES-128
│  ├─ measure.py              Ukuran & bitrate nyata tiap rendisi HLS
│  ├─ quality.py              PSNR/SSIM tiap rendisi HLS + perbandingan codec H.264/H.265/VP9/AV1
│  ├─ ffutil.py               Pembungkus ffmpeg/ffprobe & parser statistik
│  └─ reports/                Bukti hasil ukur nyata untuk laporan
├─ frontend/
│  ├─ index.html              Kerangka 4 layar (#/browse, #/seats, #/pov, #/ticket)
│  ├─ css/style.css           Gaya responsif untuk 4 layar & studio 3D
│  ├─ js/{api,browse,seats,pov,ticket,app}.js
│  ├─ assets/posters/         Poster WebP hasil ingest.py
│  └─ vendor/                 three.min.js (r128), hls.min.js (1.5.20) tanpa CDN
├─ tests/                     test_security.py, test_media.py, test_booking.py
├─ Dockerfile, .dockerignore, render.yaml, .env.example, requirements.txt, pytest.ini
```

---

## 4. Deploy supaya Bisa Diakses Semua Orang (HTTPS)

Aplikasi sudah dilengkapi `Dockerfile` (otomatis menjalankan `ingest.py` + `make_hls.sh` saat build sehingga kunci AES-128 dibuat segar di server dan tidak pernah masuk ke Git) serta `render.yaml`.

### Langkah Deploy (contoh di Render / Railway / Fly.io):
1. Buat repositori GitHub baru dan push seluruh folder `seatpov` ini (`media/out/` dan `enc.key` sudah diabaikan oleh `.gitignore`).
2. Di dashboard hosting (misalnya **Render.com** -> *New* -> *Web Service* atau *Blueprint*):
   - Hubungkan ke repositori GitHub tersebut (runtime **Docker**).
   - Pastikan variabel lingkungan `SEATPOV_SECRET` terisi string acak panjang (di `render.yaml` sudah otomatis `generateValue: true`).
   - *(Opsional, agar tiket tidak hilang saat container restart)*: buat database PostgreSQL gratis (mis. Neon.tech / Supabase) dan isi `DATABASE_URL=postgresql://...` serta tambahkan `psycopg[binary]` ke `requirements.txt`. Tanpa ini, aplikasi memakai SQLite lokal dan otomatis mengisi ulang katalog film & jadwal (`seed.py`) setiap kali server menyala.
3. Setelah status deploy *Live*, bagikan link `https://....onrender.com` ke penguji/responden.

---

## 5. Batasan & Kejujuran Akademik (Wajib Dicantumkan di Laporan)

- **Enkripsi HLS AES-128 bukan DRM**: menyulitkan pengunduhan segmen `.ts` secara langsung tanpa token, tetapi pengguna sah tetap dapat merekam layar.
- **Watermark ID penonton di sisi klien**: digambar pada kanvas WebGL sebagai alat pelacak/penjera (*deterrent*), bukan pembakaran (*burn-in*) di server per sesi.
- **IV AES-128**: dibuat acak setiap eksekusi `make_hls.sh` dan dipakai untuk seluruh segmen dalam satu playlist.
- **Metrik kualitas (PSNR/SSIM)**: dihitung terhadap mezzanine trailer unduhan (`source_norm.mp4`), sehingga mengukur penurunan kualitas *tambahan* akibat transcoding kita.
- **Heuristik geometri & harga**: ambang sudut nyaman 35–70°, peringatan kursi pinggir (>28°), posisi speaker, skor kursi terbaik, serta harga Rp50.000/Rp60.000 adalah asumsi model, bukan standar resmi jaringan bioskop.
- **Pembayaran**: disimulasikan penuh (tanpa *payment gateway*).
