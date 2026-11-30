>> 1/5 SHA-256 dan ffprobe
>> 2/5 Ukur loudness (lintasan 1)
>> 3/5 Buat mezzanine (video disalin tanpa ubah)
>> 3b   Verifikasi loudness hasil (lintasan 3)
>> 4/5 Poster (PNG/JPEG/WebP)
>> 5/5 metadata.json ditulis

### Ingest: Big Buck Bunny (bbb_trailer_1080p.mov)
SHA-256 sumber: `67a3abdfd142e6c32a1994960077a5669b59a5745adceac41de8de540736dc9f`

| Properti | Sumber | Mezzanine |
|---|---|---|
| Container | mov,mp4,m4a,3gp,3g2,mj2 | mov,mp4,m4a,3gp,3g2,mj2 |
| Durasi (dtk) | 32.995 | 33.1 |
| Video | h264 1920x1080 25.0 fps yuv420p | h264 1920x1080 25.0 fps |
| Audio | aac 48000 Hz 6 ch | aac 48000 Hz 2 ch |
| Ukuran (KB) | 30150 | 29207 |
| Bitrate total (kbps) | 7485.8 | 7228.6 |

| Loudness | Sebelum | Sesudah | Target |
|---|---|---|---|
| Integrated (LUFS) | -14.52 | -16.91 | -16.0 |
| True peak (dBTP) | 3.07 | -1.37 | <= -1.5 |
| LRA (LU) | 17.6 | 15.5 | 11.0 |
Jenis normalisasi: dynamic

| Poster (640 px, detik 8.28) | Ukuran (KB) | % dari PNG | PSNR (dB) | SSIM |
|---|---|---|---|---|
| poster.png (lossless) | 282.1 | 100.0 | - | - |
| poster.jpg (q:v 4) | 34.9 | 12.4 | 43.27 | 0.9803 |
| poster.webp (quality 80) | 22.8 | 8.1 | 42.71 | 0.9735 |

Lanjut: ./make_hls.sh ingest/bbb/source_norm.mp4
