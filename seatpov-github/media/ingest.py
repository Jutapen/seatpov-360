#!/usr/bin/env python3
"""Modul AKUISISI & PENGOLAHAN: trailer mentah -> diperiksa, dinormalkan, dibuatkan poster.

Pemakaian (WSL, dari folder media/):
    python3 ingest.py src/trailer.mp4 --id bbb --title "Big Buck Bunny"
    python3 ingest.py src/trailer.mp4 --id bbb --title "Big Buck Bunny" --poster-at 12.5

Langkah:
  1. Integritas  : SHA-256 berkas sumber (bukti berkas yang diukur = berkas yang dipakai).
  2. Analisis    : ffprobe -> codec, resolusi, fps, durasi, audio. Validasi aturan masukan.
  3. Normalisasi : audio di-downmix ke stereo (5.1 -> 2.0, untuk web/earphone), lalu
                   loudness EBU R128 dua lintasan (loudnorm) ke -16 LUFS, true peak -1.5 dBTP.
                   Lintasan 1 mengukur, lintasan 2 menerapkan, lintasan 3 memverifikasi hasil.
                   Video disalin apa adanya bila sudah H.264/yuv420p <= 1080p (tanpa kehilangan
                   kualitas), selain itu di-encode ulang ke mezzanine H.264 CRF 16.
                   Metadata sumber (tag encoder, lokasi, dsb.) dibuang (-map_metadata -1).
  4. Poster      : bingkai representatif (filter thumbnail) -> PNG (lossless, acuan),
                   JPEG, dan WebP; ukuran + PSNR/SSIM terhadap PNG dicatat.
  5. Metadata    : semuanya ditulis ke metadata.json (dipakai laporan dan nanti seed database).

Hasil: media/ingest/<id>/{source_norm.mp4, poster.png, poster.jpg, poster.webp, metadata.json}
       + poster WebP disalin ke frontend/assets/posters/<id>.webp
Lanjut: ./make_hls.sh ingest/<id>/source_norm.mp4 && python3 measure.py
        python3 quality.py ingest/<id>/source_norm.mp4
"""
import argparse
import hashlib
import json
import math
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ffutil import (compare, ffmpeg, ffmpeg_version, parse_loudnorm, probe,  # noqa: E402
                    require_tools, summarize_probe)

HERE = Path(__file__).resolve().parent
FRONT_POSTERS = HERE.parent / "frontend" / "assets" / "posters"

TARGET = {"I": -16.0, "TP": -1.5, "LRA": 11.0}   # target umum untuk konten streaming/web (asumsi, lihat laporan)
MIN_DUR, MAX_DUR = 5, 900                        # detik; trailer wajar 30 dtk - 15 menit
MIN_H, MAX_H = 480, 1080                         # di bawah 480p diberi peringatan, di atas 1080p diperkecil
POSTER_W = 640


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def validate(s: dict):
    """Aturan masukan. Mengembalikan (errors, warnings). errors = proses dihentikan."""
    errors, warns = [], []
    v = s.get("video")
    if not v:
        errors.append("Tidak ada stream video")
    else:
        if v["height"] < MIN_H:
            warns.append(f"Resolusi {v['width']}x{v['height']} di bawah {MIN_H}p; rendisi 720p akan hasil upscale")
        if v["fps"] and not 23 <= v["fps"] <= 60:
            warns.append(f"Frame rate tidak lazim: {v['fps']} fps")
    if not MIN_DUR <= s["duration_s"] <= MAX_DUR:
        errors.append(f"Durasi {s['duration_s']} dtk di luar batas {MIN_DUR}-{MAX_DUR} dtk")
    if not s.get("audio"):
        warns.append("Tidak ada audio; normalisasi suara dilewati")
    return errors, warns


def needs_reencode(v: dict) -> bool:
    return v["codec"] != "h264" or v["pix_fmt"] != "yuv420p" or v["height"] > MAX_H


DOWNMIX = "aformat=channel_layouts=stereo"        # 5.1 -> stereo (web/earphone); diukur & dinormalkan setelah downmix


def loudnorm_filter(measured: dict | None = None) -> str:
    f = f"{DOWNMIX},loudnorm=I={TARGET['I']}:TP={TARGET['TP']}:LRA={TARGET['LRA']}"
    if measured:   # lintasan 2: pakai hasil ukur lintasan 1 supaya penguatan linear (tidak "memompa")
        f += (f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
              f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
              f":offset={measured['target_offset']}:linear=true")
    return f + ":print_format=json"


def measure_loudness(path: Path) -> dict:
    return parse_loudnorm(ffmpeg("-i", path, "-vn", "-af", loudnorm_filter(), "-f", "null", "-").stderr)


def loud_summary(stats: dict) -> dict:
    return {"integrated_lufs": float(stats["input_i"]), "true_peak_dbtp": float(stats["input_tp"]),
            "lra_lu": float(stats["input_lra"])}


def make_poster(src: Path, out_dir: Path, at: float) -> dict:
    png, jpg, webp = out_dir / "poster.png", out_dir / "poster.jpg", out_dir / "poster.webp"
    # thumbnail=48: dari 48 bingkai mulai detik 'at', pilih yang paling mewakili (menghindari bingkai hitam/transisi)
    ffmpeg("-y", "-ss", at, "-i", src, "-vf", f"thumbnail=48,scale={POSTER_W}:-2", "-frames:v", 1, png)
    ffmpeg("-y", "-i", png, "-q:v", 4, jpg)                               # JPEG, skala q 2 (terbaik)-31
    ffmpeg("-y", "-i", png, "-c:v", "libwebp", "-quality", 80, webp)     # WebP lossy, kualitas 80/100
    base = png.stat().st_size
    res = {"time_s": at, "width": POSTER_W, "files": {}}
    for f, setting in ((png, "lossless"), (jpg, "q:v 4"), (webp, "quality 80")):
        row = {"bytes": f.stat().st_size, "setting": setting, "pct_of_png": round(f.stat().st_size / base * 100, 1)}
        if f is not png:   # kualitas dibanding PNG, dihitung di ruang warna YUV 4:4:4
            q = compare(f, png, pix="yuv444p")
            row.update(psnr_db=round(q["psnr_avg"], 2), ssim=round(q["ssim_all"], 4))
        res["files"][f.name] = row
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ingest trailer: validasi, normalisasi suara, poster, metadata")
    ap.add_argument("src", type=Path)
    ap.add_argument("--id", required=True, help="slug film, mis. bbb")
    ap.add_argument("--title", default=None)
    ap.add_argument("--poster-at", type=float, default=None, help="detik bingkai poster (default 25%% durasi)")
    ap.add_argument("--out", type=Path, default=HERE / "ingest", help="folder keluaran")
    ap.add_argument("--no-publish", action="store_true", help="jangan salin poster ke frontend/assets/posters")
    a = ap.parse_args(argv)

    require_tools()
    if not a.src.is_file():
        raise SystemExit(f"Berkas tidak ada: {a.src}")
    out = a.out / a.id
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    print(">> 1/5 SHA-256 dan ffprobe")
    src_info = summarize_probe(probe(a.src))
    errors, warns = validate(src_info)
    for w in warns:
        print("   PERINGATAN:", w)
    if errors:
        for e in errors:
            print("   GALAT:", e)
        return 1
    meta = {"id": a.id, "title": a.title or a.id, "source_file": a.src.name, "source_sha256": sha256(a.src),
            "source": src_info, "warnings": warns, "ffmpeg": ffmpeg_version(),
            "ingested_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}

    loud_before = None
    if src_info["audio"]:
        print(">> 2/5 Ukur loudness (lintasan 1)")
        loud_before = measure_loudness(a.src)
        if not math.isfinite(float(loud_before["input_i"])):
            warns.append("Audio sunyi total; normalisasi dilewati")
            loud_before = None

    reencode = needs_reencode(src_info["video"])
    print(f">> 3/5 Buat mezzanine (video {'encode ulang H.264 CRF 16' if reencode else 'disalin tanpa ubah'})")
    norm = out / "source_norm.mp4"
    args = ["-y", "-i", a.src, "-map", "0:v:0", "-map_metadata", "-1", "-map_chapters", "-1"]
    if reencode:
        args += ["-vf", f"scale=-2:'min({MAX_H},ih)'", "-c:v", "libx264", "-preset", "slow", "-crf", 16,
                 "-pix_fmt", "yuv420p"]
    else:
        args += ["-c:v", "copy"]
    if src_info["audio"]:
        args += ["-map", "0:a:0", "-c:a", "aac", "-b:a", "192k", "-ar", 48000]
        args += ["-af", loudnorm_filter(loud_before) if loud_before else DOWNMIX]
    p = ffmpeg(*args, "-movflags", "+faststart", norm)
    norm_type = parse_loudnorm(p.stderr).get("normalization_type") if loud_before else None

    loud = None
    if loud_before:
        print(">> 3b   Verifikasi loudness hasil (lintasan 3)")
        loud = {"target": TARGET, "before": loud_summary(loud_before),
                "after": loud_summary(measure_loudness(norm)), "normalization_type": norm_type}
    meta.update(video_reencoded=reencode, loudness=loud, output=summarize_probe(probe(norm)),
                output_file=norm.name)

    print(">> 4/5 Poster (PNG/JPEG/WebP)")
    dur = meta["output"]["duration_s"]
    at = a.poster_at if a.poster_at is not None else round(dur * 0.25, 2)
    meta["poster"] = make_poster(norm, out, min(at, max(dur - 3, 0)))
    if not a.no_publish:
        FRONT_POSTERS.mkdir(parents=True, exist_ok=True)
        shutil.copy(out / "poster.webp", FRONT_POSTERS / f"{a.id}.webp")
        meta["poster"]["published"] = f"assets/posters/{a.id}.webp"

    meta["processing_s"] = round(time.time() - t0, 1)
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(">> 5/5 metadata.json ditulis\n")
    print_report(meta)
    print(f"\nLanjut: ./make_hls.sh {norm.relative_to(HERE) if norm.is_relative_to(HERE) else norm}")
    return 0


def print_report(m: dict) -> None:
    s, o = m["source"], m["output"]
    sv = s["video"]
    print(f"### Ingest: {m['title']} ({m['source_file']})")
    print(f"SHA-256 sumber: `{m['source_sha256']}`\n")
    print("| Properti | Sumber | Mezzanine |\n|---|---|---|")
    print(f"| Container | {s['container']} | {o['container']} |")
    print(f"| Durasi (dtk) | {s['duration_s']} | {o['duration_s']} |")
    print(f"| Video | {sv['codec']} {sv['width']}x{sv['height']} {sv['fps']} fps {sv['pix_fmt']} | "
          f"{o['video']['codec']} {o['video']['width']}x{o['video']['height']} {o['video']['fps']} fps |")
    if s["audio"]:
        sa, oa = s["audio"], o["audio"]
        print(f"| Audio | {sa['codec']} {sa['sample_rate']} Hz {sa['channels']} ch | "
              f"{oa['codec']} {oa['sample_rate']} Hz {oa['channels']} ch |")
    print(f"| Ukuran (KB) | {s['size_bytes'] / 1024:.0f} | {o['size_bytes'] / 1024:.0f} |")
    print(f"| Bitrate total (kbps) | {s['bitrate_kbps']} | {o['bitrate_kbps']} |")
    if m["loudness"]:
        b, af = m["loudness"]["before"], m["loudness"]["after"]
        print(f"\n| Loudness | Sebelum | Sesudah | Target |\n|---|---|---|---|")
        print(f"| Integrated (LUFS) | {b['integrated_lufs']} | {af['integrated_lufs']} | {TARGET['I']} |")
        print(f"| True peak (dBTP) | {b['true_peak_dbtp']} | {af['true_peak_dbtp']} | <= {TARGET['TP']} |")
        print(f"| LRA (LU) | {b['lra_lu']} | {af['lra_lu']} | {TARGET['LRA']} |")
        print(f"Jenis normalisasi: {m['loudness']['normalization_type']}")
    print(f"\n| Poster ({m['poster']['width']} px, detik {m['poster']['time_s']}) | Ukuran (KB) | % dari PNG | PSNR (dB) | SSIM |")
    print("|---|---|---|---|---|")
    for name, r in m["poster"]["files"].items():
        print(f"| {name} ({r['setting']}) | {r['bytes'] / 1024:.1f} | {r['pct_of_png']} | "
              f"{r.get('psnr_db', '-')} | {r.get('ssim', '-')} |")


if __name__ == "__main__":
    sys.exit(main())
