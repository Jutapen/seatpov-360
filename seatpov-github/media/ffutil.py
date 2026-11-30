"""Pembungkus kecil ffmpeg/ffprobe yang dipakai ingest.py dan quality.py.

Semua angka (durasi, loudness, PSNR, SSIM) diambil dari keluaran ffmpeg/ffprobe sungguhan,
lalu di-parse di sini. Fungsi parse_* sengaja dibuat murni (input teks -> dict) supaya bisa diuji.
"""
import json
import os
import re
import shutil
import subprocess

FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE", "ffprobe")


def require_tools() -> None:
    missing = [t for t in (FFMPEG, FFPROBE) if shutil.which(t) is None]
    if missing:
        raise SystemExit(f"Tidak menemukan {', '.join(missing)}. Pasang dulu: sudo apt install -y ffmpeg")


def run(args, check=True) -> subprocess.CompletedProcess:
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"Perintah gagal ({p.returncode}): {' '.join(map(str, args))}\n{p.stderr[-2500:]}")
    return p


def ffmpeg(*args, check=True) -> subprocess.CompletedProcess:
    """ffmpeg selalu menulis log/statistik ke stderr; itulah yang di-parse."""
    return run([FFMPEG, "-hide_banner", "-nostdin", *args], check)


def ffmpeg_version() -> str:
    return run([FFMPEG, "-version"]).stdout.splitlines()[0]


def encoders() -> set:
    """Nama encoder yang tersedia di build ffmpeg ini (mis. libx264, libvpx-vp9)."""
    out = run([FFMPEG, "-hide_banner", "-encoders"]).stdout
    return {m.group(1) for m in re.finditer(r"^\s*[VAS][\w.]{5}\s+(\S+)", out, re.M)}


def probe(path, pre=()) -> dict:
    p = run([FFPROBE, "-v", "error", *pre, "-print_format", "json", "-show_format", "-show_streams", path])
    return json.loads(p.stdout)


def _num(x, cast=float, default=0):
    try:
        return cast(x)
    except (TypeError, ValueError):
        return default


def _fps(rate: str) -> float:
    n, _, d = (rate or "0/1").partition("/")
    den = _num(d or 1)
    return _num(n) / den if den else 0.0


def summarize_probe(info: dict) -> dict:
    """Ringkas JSON ffprobe menjadi metadata yang relevan untuk laporan."""
    fmt = info.get("format", {})
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    out = {
        "container": fmt.get("format_name"),
        "duration_s": round(_num(fmt.get("duration")), 3),
        "size_bytes": _num(fmt.get("size"), int),
        "bitrate_kbps": round(_num(fmt.get("bit_rate"), int) / 1000, 1),
        "video": None,
        "audio": None,
    }
    if v:
        out["video"] = {
            "codec": v.get("codec_name"),
            "profile": v.get("profile"),
            "width": _num(v.get("width"), int),
            "height": _num(v.get("height"), int),
            "fps": round(_fps(v.get("avg_frame_rate") or v.get("r_frame_rate")), 3),
            "pix_fmt": v.get("pix_fmt"),
            "bitrate_kbps": round(_num(v.get("bit_rate"), int) / 1000, 1) or None,
        }
    if a:
        out["audio"] = {
            "codec": a.get("codec_name"),
            "sample_rate": _num(a.get("sample_rate"), int),
            "channels": _num(a.get("channels"), int),
            "channel_layout": a.get("channel_layout"),
            "bitrate_kbps": round(_num(a.get("bit_rate"), int) / 1000, 1) or None,
        }
    return out


# ---- parser keluaran filter ffmpeg ----------------------------------------------------------
_PSNR = re.compile(r"PSNR y:(\S+) u:(\S+) v:(\S+) average:(\S+) min:(\S+) max:(\S+)")
_SSIM = re.compile(r"SSIM Y:(\S+) \(\S+\) U:(\S+) \(\S+\) V:(\S+) \(\S+\) All:(\S+) \((\S+)\)")
_LOUD = re.compile(r"\{\s*\"input_i\".*?\}", re.S)


def parse_psnr(stderr: str) -> dict:
    """Baris ringkasan filter psnr: 'PSNR y:.. u:.. v:.. average:.. min:.. max:..' (dB)."""
    m = _PSNR.findall(stderr)
    if not m:
        raise ValueError("Ringkasan PSNR tidak ditemukan di keluaran ffmpeg")
    y, u, v, avg, mn, mx = (float(x) for x in m[-1])
    return {"psnr_y": y, "psnr_avg": avg, "psnr_min": mn, "psnr_max": mx}


def parse_ssim(stderr: str) -> dict:
    """Baris ringkasan filter ssim: 'SSIM Y:0.97 (15.2) U:.. V:.. All:0.98 (16.9)'."""
    m = _SSIM.findall(stderr)
    if not m:
        raise ValueError("Ringkasan SSIM tidak ditemukan di keluaran ffmpeg")
    y, u, v, all_, db = m[-1]
    return {"ssim_y": float(y), "ssim_all": float(all_), "ssim_db": float(db)}


def parse_loudnorm(stderr: str) -> dict:
    """Blok JSON yang dicetak loudnorm (print_format=json) di akhir stderr."""
    m = _LOUD.findall(stderr)
    if not m:
        raise ValueError("Statistik loudnorm tidak ditemukan di keluaran ffmpeg")
    return json.loads(m[-1])


def compare(dist, ref, size=None, seconds=None, pix="yuv420p", pre=()) -> dict:
    """PSNR + SSIM 'dist' terhadap 'ref'.

    size=(w, h): dist di-upscale (bicubic) ke resolusi referensi dulu, seperti saat pemutar
    menampilkan 240p/480p di layar besar. setpts=PTS-STARTPTS menyamakan titik nol waktu
    (segmen HLS tidak dimulai di t=0). shortest=1: berhenti di video yang lebih pendek.
    pre: opsi untuk input pertama (mis. opsi demuxer HLS).
    """
    sc = f"scale={size[0]}:{size[1]}:flags=bicubic," if size else ""
    graph = (f"[0:v]{sc}format={pix},setpts=PTS-STARTPTS[d];"
             f"[1:v]format={pix},setpts=PTS-STARTPTS[r];"
             "[d]split[d1][d2];[r]split[r1][r2];"
             "[d1][r1]psnr=shortest=1;[d2][r2]ssim=shortest=1")
    args = [*pre, "-i", dist, "-i", ref, "-lavfi", graph, "-an"]
    if seconds:
        args += ["-t", seconds]
    p = ffmpeg(*args, "-f", "null", "-")
    return {**parse_psnr(p.stderr), **parse_ssim(p.stderr)}
