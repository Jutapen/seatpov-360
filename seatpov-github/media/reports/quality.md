# Laporan kualitas kompresi SeatPOV 360

- Dibuat: 2026-11-20 21:59:52+0700
- Referensi: `ingest/bbb/source_norm.mp4`, h264 1920x1080 25.0 fps, 33.1 dtk, 7228.6 kbps
- Potongan yang diukur: seluruh durasi
- Alat: ffmpeg version 8.1.2-2+b3 Copyright (c) 2000-2026 the FFmpeg developers; CPU logis: 12

## 1. Rendisi HLS yang dilayani (H.264 + AAC, AES-128)

| Kualitas | Resolusi | Segmen | Ukuran (KB) | Bitrate total (kbps) | PSNR-Y (dB) | PSNR rata2 (dB) | PSNR min (dB) | SSIM |
|---|---|---|---|---|---|---|---|---|
| 240p | 426x240 | 14 | 1566 | 395.0 | 34.33 | 35.40 | 29.00 | 0.9429 |
| 480p | 854x480 | 14 | 3067 | 773.4 | 37.41 | 38.46 | 30.74 | 0.9660 |
| 720p | 1280x720 | 14 | 5849 | 1475.2 | 39.97 | 40.99 | 31.55 | 0.9783 |

## 2. Perbandingan codec (480p, target 900k, 1-pass ABR, tanpa audio)

| Codec | Encoder (opsi) | Bitrate nyata (kbps) | Ukuran (KB) | Waktu encode (dtk) | Kecepatan (x realtime) | PSNR-Y (dB) | SSIM |
|---|---|---|---|---|---|---|---|
| H.264/AVC | libx264 (-preset medium) | 932.3 | 3697 | 4.78 | 6.8 | 38.47 | 0.9750 |
| H.265/HEVC | libx265 (-preset medium -x265-params log-level=error) | 941.8 | 3734 | 14.95 | 2.17 | 38.94 | 0.9783 |
| VP9 | libvpx-vp9 (-deadline good -cpu-used 4 -row-mt 1) | 1086.0 | 4306 | 14.47 | 2.24 | 38.29 | 0.9740 |
| AV1 (SVT) | libsvtav1 (-preset 8) | 627.4 | 2488 | 8.68 | 3.74 | 38.50 | 0.9751 |

## Metode dan batasan (tulis di laporan)

- Referensi = mezzanine hasil `ingest.py`. Bila sumber sudah terkompresi (trailer unduhan), PSNR/SSIM mengukur kehilangan TAMBAHAN akibat kompresi kita, bukan terhadap master asli studio.
- Rendisi kecil di-upscale bicubic ke resolusi referensi sebelum dibandingkan (meniru tampilan layar penuh). Sebagian penurunan skor berasal dari hilangnya resolusi, bukan hanya artefak codec.
- PSNR/SSIM adalah metrik objektif; tidak selalu sama dengan persepsi manusia (VMAF/uji subjektif tidak dilakukan).
- Perbandingan codec memakai 1-pass ABR dan preset di tabel; 2-pass atau preset lain bisa memberi hasil berbeda. Waktu encode bergantung CPU mesin ini.
- Encoder 1-pass tidak selalu tepat target: bandingkan kualitas bersama kolom 'Bitrate nyata'. Codec yang memakai bitrate lebih rendah dengan PSNR/SSIM setara berarti lebih efisien, dan sebaliknya.
- Bitrate rendisi HLS = ukuran semua segmen .ts (video + audio + overhead MPEG-TS) / durasi.
