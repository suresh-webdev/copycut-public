from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from copycut_media import MediaLimits, MediaRejected, interpret, probe

LIMITS = MediaLimits.load()


def _raw(**video: Any) -> dict[str, Any]:
    v = {
        "codec_type": "video",
        "codec_name": "hevc",
        "width": 1080,
        "height": 1920,
        "avg_frame_rate": "30000/1001",
        "pix_fmt": "yuv420p10le",
        "color_transfer": "arib-std-b67",
    }
    v.update(video)
    return {
        "format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2", "duration": "12.345"},
        "streams": [v, {"codec_type": "audio", "codec_name": "aac"}],
    }


def test_phone_hlg_clip_accepted() -> None:
    r = interpret(_raw(), 10_000_000, LIMITS)
    assert r.kind == "video"
    assert r.duration_ms == 12_345
    assert r.hdr == "hlg"
    assert r.fps is not None and abs(r.fps - 29.97) < 0.01


@pytest.mark.parametrize(
    ("video", "size"),
    [
        ({"side_data_list": [{"rotation": 90}], "width": 1920, "height": 1080}, (1080, 1920)),
        ({"side_data_list": [{"rotation": -90}], "width": 1920, "height": 1080}, (1080, 1920)),
        ({"tags": {"rotate": "270"}, "width": 1920, "height": 1080}, (1080, 1920)),
        ({"side_data_list": [{"rotation": 180}], "width": 1920, "height": 1080}, (1920, 1080)),
    ],
)
def test_rotated_phone_video_reports_upright_size(
    video: dict[str, Any], size: tuple[int, int]
) -> None:
    r = interpret(_raw(**video), 1, LIMITS)
    assert (r.width, r.height) == size


@pytest.mark.parametrize(
    ("raw", "size", "code"),
    [
        (_raw(), LIMITS.max_size_bytes + 1, "TOO_LARGE"),
        (_raw(codec_name="rawvideo"), 1, "VIDEO_CODEC"),
        (_raw(width=8000), 1, "TOO_BIG_DIMENSIONS"),
        ({"format": {"format_name": "avi", "duration": "1"}, "streams": []}, 1, "CONTAINER"),
        ({"format": {"format_name": "mp4", "duration": "1"}, "streams": []}, 1, "NO_STREAMS"),
    ],
)
def test_rejections(raw: dict[str, Any], size: int, code: str) -> None:
    with pytest.raises(MediaRejected) as exc:
        interpret(raw, size, LIMITS)
    assert exc.value.code == code


def test_too_long() -> None:
    raw = _raw()
    raw["format"]["duration"] = str(LIMITS.max_duration_ms / 1000 + 1)
    with pytest.raises(MediaRejected) as exc:
        interpret(raw, 1, LIMITS)
    assert exc.value.code == "TOO_LONG"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_probe_real_file(tmp_path: Path) -> None:
    out = tmp_path / "clip.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=1",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)],
        check=True,
    )  # fmt: skip
    r = probe(out, LIMITS)
    assert (r.kind, r.width, r.height, r.video_codec) == ("video", 320, 240, "h264")
    assert r.duration_ms is not None and 900 <= r.duration_ms <= 1100


def test_garbage_file_rejected(tmp_path: Path) -> None:
    if shutil.which("ffprobe") is None:
        pytest.skip("ffprobe not installed")
    bad = tmp_path / "x.mp4"
    bad.write_bytes(b"not a video at all")
    with pytest.raises(MediaRejected):
        probe(bad, LIMITS)
