#!/usr/bin/env python3
"""Modul KOMPRESI: mengukur kualitas objektif (PSNR, SSIM) hasil kompresi.

Pemakaian (WSL, dari folder media/, setelah make_hls.sh):
    python3 quality.py ingest/bbb/source_norm.mp4
    python3 quality.py ingest/bbb/source_norm.mp4 --seconds 20 --skip-codecs

Bagian 1 - Rendisi HLS: tiap rendisi di media/out (berkas yang BENAR-BENAR dilayani server)
           didekripsi lokal memakai enc.key, di-upscale ke resolusi referensi, lalu dibandingkan.
Bagian 2 - Perbandingan codec: potongan referensi yang sama di-encode dengan H.264, H.265,
           VP9, AV1 (yang tersedia di ffmpeg) pada resolusi dan target bitrate SAMA.
Hasil: media/reports/quality.md dan quality.json
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ffutil import compare, encoders, ffmpeg, ffmpeg_version, probe, require_tools, summarize_probe  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
REPORTS = HERE / "reports"
HLS_IN = ["-allowed_extensions", "ALL", "-protocol_whitelist", "file,crypto"]

# nama, encoder ffmpeg, opsi, ekstensi. Preset = kompromi kecepatan/efisiensi yang umum (asumsi, dicatat di laporan).
CODECS = [
    ("H.264/AVC", "libx264", ["-preset", "medium"], "mp4"),
    ("H.265/HEVC", "libx265", ["-preset", "medium", "-x265-params", "log-level=error"], "mp4"),
    ("VP9", "libvpx-vp9", ["-deadline", "good", "-cpu-used", "4", "-row-mt", "1"], "webm"),
    ("AV1 (SVT)", "libsvtav1", ["-preset", "8"], "mp4"),
]


def rendition_dirs():
    dirs = [d for d in OUT.iterdir() if (d / "index.m3u8").is_file()] if OUT.is_dir() else []
    return sorted(dirs, key=lambda d: int(re.sub(r"\D", "", d.name) or 0))


def measure_rendition(d: Path, ref: Path, size, seconds):
    """Buat salinan playlist yang menunjuk kunci lokal, ukur, lalu hapus salinannya."""
    pl_text = (d / "index.m3u8").read_text()
    dur = sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", pl_text))
    seg_bytes = sum(s.stat().st_size for s in d.glob("seg_*.ts"))
    local_pl, local_key = d / "_local.m3u8", d / "_local.key"
    try:
        shutil.copy(OUT / "enc.key", local_key)
        local_pl.write_text(pl_text.replace('URI="../key"', 'URI="_local.key"'))
        v = summarize_probe(probe(local_pl, pre=HLS_IN))["video"]
        q = compare(local_pl, ref, size=size, seconds=seconds, pre=HLS_IN)
    finally:
        local_pl.unlink(missing_ok=True)
        local_key.unlink(missing_ok=True)
    return {"name": d.name, "resolution": f"{v['width']}x{v['height']}", "segments": len(list(d.glob("seg_*.ts"))),
            "duration_s": round(dur, 2), "bytes": seg_bytes, "kbps_total": round(seg_bytes * 8 / dur / 1000, 1),
            **{k: round(x, 4) for k, x in q.items()}}


def codec_compare(ref: Path, size, seconds: float, height: int, bitrate: str, tmp: Path):
    have = encoders()
    rows = []
    for name, enc, opts, ext in CODECS:
        if enc not in have:
            rows.append({"codec": name, "encoder": enc, "skipped": "encoder tidak tersedia di build ffmpeg ini"})
            continue
        out = tmp / f"cmp_{enc}.{ext}"
        print(f"   encode {name} ({enc}) {height}p @ {bitrate} ...", flush=True)
        t0 = time.time()
        ffmpeg("-y", "-i", ref, "-t", seconds, "-an", "-vf", f"scale=-2:{height}", "-pix_fmt", "yuv420p",
               "-c:v", enc, *opts, "-b:v", bitrate, out)
        enc_s = time.time() - t0
        dur = summarize_probe(probe(out))["duration_s"]
        q = compare(out, ref, size=size, seconds=seconds)
        rows.append({"codec": name, "encoder": enc, "options": " ".join(opts), "target": bitrate,
                     "bytes": out.stat().st_size, "kbps_actual": round(out.stat().st_size * 8 / dur / 1000, 1),
                     "encode_s": round(enc_s, 2), "speed_x_realtime": round(dur / enc_s, 2),
                     **{k: round(x, 4) for k, x in q.items()}})
    return rows


def write_report(data: dict) -> str:
    r = data["reference"]
    rv = r["video"]
    L = [f"# Laporan kualitas kompresi SeatPOV 360", "",
         f"- Dibuat: {data['generated_at']}",
         f"- Referensi: `{data['reference_file']}`, {rv['codec']} {rv['width']}x{rv['height']} "
         f"{rv['fps']} fps, {r['duration_s']} dtk, {r['bitrate_kbps']} kbps",
         f"- Potongan yang diukur: {str(data['seconds']) + ' detik pertama' if data['seconds'] else 'seluruh durasi'}",
         f"- Alat: {data['ffmpeg']}; CPU logis: {data['cpus']}", ""]
    if data["renditions"]:
        L += ["## 1. Rendisi HLS yang dilayani (H.264 + AAC, AES-128)", "",
              "| Kualitas | Resolusi | Segmen | Ukuran (KB) | Bitrate total (kbps) | PSNR-Y (dB) | PSNR rata2 (dB) | PSNR min (dB) | SSIM |",
              "|---|---|---|---|---|---|---|---|---|"]
        for x in data["renditions"]:
            L.append(f"| {x['name']} | {x['resolution']} | {x['segments']} | {x['bytes'] / 1024:.0f} | "
                     f"{x['kbps_total']} | {x['psnr_y']:.2f} | {x['psnr_avg']:.2f} | {x['psnr_min']:.2f} | {x['ssim_all']:.4f} |")
        L.append("")
    if data["codecs"]:
        c = data["codec_setup"]
        L += [f"## 2. Perbandingan codec ({c['height']}p, target {c['bitrate']}, 1-pass ABR, tanpa audio)", "",
              "| Codec | Encoder (opsi) | Bitrate nyata (kbps) | Ukuran (KB) | Waktu encode (dtk) | Kecepatan (x realtime) | PSNR-Y (dB) | SSIM |",
              "|---|---|---|---|---|---|---|---|"]
        for x in data["codecs"]:
            if "skipped" in x:
                L.append(f"| {x['codec']} | {x['encoder']} | - | - | - | - | - | {x['skipped']} |")
            else:
                L.append(f"| {x['codec']} | {x['encoder']} ({x['options']}) | {x['kbps_actual']} | {x['bytes'] / 1024:.0f} | "
                         f"{x['encode_s']} | {x['speed_x_realtime']} | {x['psnr_y']:.2f} | {x['ssim_all']:.4f} |")
        L.append("")
    L += ["## Metode dan batasan (tulis di laporan)", "",
          "- Referensi = mezzanine hasil `ingest.py`. Bila sumber sudah terkompresi (trailer unduhan), PSNR/SSIM "
          "mengukur kehilangan TAMBAHAN akibat kompresi kita, bukan terhadap master asli studio.",
          "- Rendisi kecil di-upscale bicubic ke resolusi referensi sebelum dibandingkan (meniru tampilan layar penuh). "
          "Sebagian penurunan skor berasal dari hilangnya resolusi, bukan hanya artefak codec.",
          "- PSNR/SSIM adalah metrik objektif; tidak selalu sama dengan persepsi manusia (VMAF/uji subjektif tidak dilakukan).",
          "- Perbandingan codec memakai 1-pass ABR dan preset di tabel; 2-pass atau preset lain bisa memberi hasil berbeda. "
          "Waktu encode bergantung CPU mesin ini.",
          "- Encoder 1-pass tidak selalu tepat target: bandingkan kualitas bersama kolom 'Bitrate nyata'. "
          "Codec yang memakai bitrate lebih rendah dengan PSNR/SSIM setara berarti lebih efisien, dan sebaliknya.",
          "- Bitrate rendisi HLS = ukuran semua segmen .ts (video + audio + overhead MPEG-TS) / durasi."]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ukur PSNR/SSIM rendisi HLS dan bandingkan codec")
    ap.add_argument("reference", type=Path, help="video acuan, biasanya ingest/<id>/source_norm.mp4")
    ap.add_argument("--seconds", type=float, default=30, help="ukur N detik pertama (0 = semua). Default 30")
    ap.add_argument("--height", type=int, default=480, help="resolusi perbandingan codec. Default 480")
    ap.add_argument("--bitrate", default="900k", help="target bitrate perbandingan codec. Default 900k")
    ap.add_argument("--skip-codecs", action="store_true")
    ap.add_argument("--skip-hls", action="store_true")
    a = ap.parse_args(argv)

    require_tools()
    if not a.reference.is_file():
        raise SystemExit(f"Referensi tidak ada: {a.reference}")
    ref_info = summarize_probe(probe(a.reference))
    size = (ref_info["video"]["width"], ref_info["video"]["height"])
    seconds = a.seconds or None
    REPORTS.mkdir(exist_ok=True)
    data = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S%z"), "reference_file": a.reference.as_posix(),
            "reference": ref_info, "seconds": seconds, "ffmpeg": ffmpeg_version(), "cpus": os.cpu_count(),
            "renditions": [], "codecs": [], "codec_setup": {"height": a.height, "bitrate": a.bitrate}}

    if not a.skip_hls:
        dirs = rendition_dirs()
        if not dirs or not (OUT / "enc.key").is_file():
            print("!! media/out belum ada/tidak lengkap, bagian HLS dilewati (jalankan make_hls.sh)")
        for d in dirs:
            print(f">> PSNR/SSIM rendisi {d.name} ...", flush=True)
            data["renditions"].append(measure_rendition(d, a.reference, size, seconds))

    if not a.skip_codecs:
        print(">> Perbandingan codec")
        tmp = REPORTS / "_tmp"
        tmp.mkdir(exist_ok=True)
        try:
            data["codecs"] = codec_compare(a.reference, size, seconds or ref_info["duration_s"], a.height, a.bitrate, tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    (REPORTS / "quality.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    md = write_report(data)
    (REPORTS / "quality.md").write_text(md, encoding="utf-8")
    print("\n" + md)
    print("Disimpan: media/reports/quality.md dan quality.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
