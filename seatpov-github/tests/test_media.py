"""Uji pipeline media (ingest.py, ffutil.py). Jalankan:  python -m pytest -v tests/test_media.py
Uji parser berjalan di mana saja; uji integrasi otomatis dilewati bila ffmpeg tidak terpasang."""
import json
import shutil

import pytest

from media import ingest
from media.ffutil import FFMPEG, ffmpeg, parse_loudnorm, parse_psnr, parse_ssim, summarize_probe

PSNR_LINE = "[Parsed_psnr_4 @ 0x55] PSNR y:38.123456 u:44.10 v:44.90 average:39.512 min:34.20 max:45.01\n"
SSIM_LINE = "[Parsed_ssim_5 @ 0x56] SSIM Y:0.976543 (16.2) U:0.981 (17.1) V:0.983 (17.6) All:0.978901 (16.766)\n"
LOUD_BLOCK = """[Parsed_loudnorm_0 @ 0x57]
{
\t"input_i" : "-27.61",
\t"input_tp" : "-4.47",
\t"input_lra" : "18.06",
\t"input_thresh" : "-39.20",
\t"output_i" : "-16.58",
\t"output_tp" : "-1.50",
\t"output_lra" : "14.78",
\t"output_thresh" : "-27.71",
\t"normalization_type" : "dynamic",
\t"target_offset" : "0.58"
}
"""


def test_parse_psnr():
    r = parse_psnr("frame=100\n" + PSNR_LINE)
    assert r == {"psnr_y": 38.123456, "psnr_avg": 39.512, "psnr_min": 34.2, "psnr_max": 45.01}


def test_parse_psnr_identical_is_inf():
    r = parse_psnr("PSNR y:inf u:inf v:inf average:inf min:inf max:inf\n")
    assert r["psnr_avg"] == float("inf")


def test_parse_ssim():
    r = parse_ssim(SSIM_LINE)
    assert r == {"ssim_y": 0.976543, "ssim_all": 0.978901, "ssim_db": 16.766}


def test_parse_loudnorm():
    r = parse_loudnorm("size=N/A\n" + LOUD_BLOCK)
    assert r["input_i"] == "-27.61" and r["target_offset"] == "0.58"


@pytest.mark.parametrize("fn", [parse_psnr, parse_ssim, parse_loudnorm])
def test_parsers_fail_loudly_on_missing_output(fn):
    with pytest.raises(ValueError):
        fn("tidak ada ringkasan di sini")


def test_summarize_probe_skips_cover_art_and_reads_fps():
    info = {"format": {"format_name": "mov,mp4", "duration": "33.0", "size": "1000", "bit_rate": "8000"},
            "streams": [
                {"codec_type": "video", "codec_name": "mjpeg", "width": 300, "height": 300,
                 "disposition": {"attached_pic": 1}},
                {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                 "avg_frame_rate": "24000/1001", "pix_fmt": "yuv420p", "disposition": {"attached_pic": 0}},
                {"codec_type": "audio", "codec_name": "aac", "sample_rate": "48000", "channels": 2}]}
    s = summarize_probe(info)
    assert s["video"]["codec"] == "h264" and s["video"]["fps"] == 23.976
    assert s["audio"]["sample_rate"] == 48000 and s["bitrate_kbps"] == 8.0


def _summary(h=1080, dur=60, audio=True, fps=24):
    return {"duration_s": dur, "video": {"codec": "h264", "pix_fmt": "yuv420p", "width": h * 16 // 9,
                                         "height": h, "fps": fps},
            "audio": {"codec": "aac"} if audio else None}


def test_validate_ok():
    assert ingest.validate(_summary()) == ([], [])


def test_validate_rejects_no_video_and_bad_duration():
    s = _summary(dur=2)
    s["video"] = None
    errors, _ = ingest.validate(s)
    assert len(errors) == 2


def test_validate_warns_low_res_and_no_audio():
    _, warns = ingest.validate(_summary(h=360, audio=False))
    assert len(warns) == 2


@pytest.mark.parametrize("change,expected", [({}, False), ({"codec": "hevc"}, True),
                                             ({"pix_fmt": "yuv420p10le"}, True), ({"height": 2160}, True)])
def test_needs_reencode(change, expected):
    v = {"codec": "h264", "pix_fmt": "yuv420p", "height": 1080, **change}
    assert ingest.needs_reencode(v) is expected


@pytest.mark.skipif(shutil.which(FFMPEG) is None, reason="ffmpeg tidak terpasang")
def test_ingest_end_to_end(tmp_path):
    """Video uji 8 dtk dengan suara pelan (-30 dB) harus dinormalkan ke sekitar -16 LUFS."""
    src = tmp_path / "in.mp4"
    ffmpeg("-y", "-f", "lavfi", "-i", "testsrc2=size=854x480:rate=24", "-f", "lavfi",
           "-i", "sine=frequency=440:sample_rate=48000", "-t", 8, "-af", "volume=-30dB",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", src)
    assert ingest.main([str(src), "--id", "uji", "--out", str(tmp_path), "--no-publish"]) == 0
    meta = json.loads((tmp_path / "uji" / "metadata.json").read_text(encoding="utf-8"))
    assert meta["video_reencoded"] is False
    assert meta["loudness"]["before"]["integrated_lufs"] < -35
    assert abs(meta["loudness"]["after"]["integrated_lufs"] - ingest.TARGET["I"]) < 1.0
    files = meta["poster"]["files"]
    assert files["poster.webp"]["bytes"] < files["poster.png"]["bytes"]
    assert 0 < files["poster.webp"]["ssim"] <= 1
