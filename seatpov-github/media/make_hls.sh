#!/usr/bin/env bash
# Membuat HLS terenkripsi AES-128 dengan 3 kualitas (240p, 480p, 720p).
# Pemakaian:  ./make_hls.sh [trailer.mp4]
# Tanpa argumen, skrip membuat video uji 30 detik (pola warna + nada) supaya alur bisa dicoba dulu.
set -euo pipefail
cd "$(dirname "$0")"
FF="${FFMPEG:-ffmpeg}"
IN="${1:-}"
OUT="${2:-out}"

if [ -z "$IN" ]; then
  echo ">> Tidak ada video masukan, membuat video uji 30 detik (raw_test.mp4)"
  $FF -y -loglevel error -f lavfi -i "testsrc2=size=1280x720:rate=30" \
      -f lavfi -i "sine=frequency=440:sample_rate=44100" -t 30 \
      -c:v libx264 -pix_fmt yuv420p -c:a aac raw_test.mp4
  IN=raw_test.mp4
fi

rm -rf "$OUT"; mkdir -p "$OUT"
openssl rand 16 > "$OUT/enc.key"            # kunci AES-128 (JANGAN dipublikasikan/ditaruh di folder statis)
printf '../key\n%s\n%s\n' "$OUT/enc.key" "$(openssl rand -hex 16)" > "$OUT/key.info"   # baris 1 = URI di playlist, 2 = berkas kunci, 3 = IV acak

# nama  tinggi  bitrate-video  bitrate-audio  bandwidth-master(bit/dtk)
RENDITIONS="240p:240:350k:64k:450000 480p:480:900k:96k:1000000 720p:720:2000k:128k:2200000"

echo "#EXTM3U" > "$OUT/master.m3u8"
echo "#EXT-X-VERSION:3" >> "$OUT/master.m3u8"

for R in $RENDITIONS; do
  IFS=: read -r NAME H VB AB BW <<< "$R"
  mkdir -p "$OUT/$NAME"
  echo ">> Encode $NAME (${H}p, video $VB, audio $AB)"
  $FF -y -loglevel error -i "$IN" \
    -vf "scale=-2:$H" -c:v libx264 -preset veryfast -profile:v main \
    -b:v "$VB" -maxrate "$VB" -bufsize "$VB" -g 60 -keyint_min 60 -sc_threshold 0 \
    -c:a aac -b:a "$AB" -ar 44100 \
    -f hls -hls_time 2 -hls_playlist_type vod \
    -hls_key_info_file "$OUT/key.info" \
    -hls_segment_filename "$OUT/$NAME/seg_%03d.ts" "$OUT/$NAME/index.m3u8"
  echo "#EXT-X-STREAM-INF:BANDWIDTH=$BW,NAME=\"$NAME\"" >> "$OUT/master.m3u8"
  echo "$NAME/index.m3u8" >> "$OUT/master.m3u8"
done

rm -f "$OUT/key.info"   # jangan tinggalkan info kunci
echo ">> Selesai. Hasil ada di media/out/ . Jalankan: python3 measure.py"
