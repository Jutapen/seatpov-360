"""Mengukur hasil kompresi tiap kualitas dari playlist HLS yang SUDAH jadi.
Hasilnya (ukuran asli, bitrate rata-rata) dipakai untuk mengganti angka perkiraan di laporan."""
import re
from pathlib import Path

OUT = Path(__file__).parent / "out"
rows = []
for d in sorted(p for p in OUT.iterdir() if p.is_dir()):
    pl = (d / "index.m3u8").read_text()
    dur = sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", pl))
    segs = sorted(d.glob("seg_*.ts"))
    size = sum(s.stat().st_size for s in segs)
    rows.append((d.name, len(segs), dur, size, size * 8 / dur / 1000 if dur else 0))

print("| Kualitas | Segmen | Durasi (dtk) | Ukuran total (KB) | Bitrate rata-rata (kbps) |")
print("|---|---|---|---|---|")
for n, c, dur, size, kbps in rows:
    print(f"| {n} | {c} | {dur:.1f} | {size/1024:.0f} | {kbps:.0f} |")
if rows:
    base = rows[-1][3]
    print()
    for n, _, _, size, _ in rows:
        print(f"{n}: {size/base*100:.0f}% dari ukuran kualitas tertinggi")
