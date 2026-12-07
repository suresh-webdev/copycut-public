from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from copycut_media.tone_map import tone_map


# Real FFmpeg run: mocking the conversion hid a filter chain that garbled every HDR clip.
@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
@pytest.mark.parametrize(
    ("hdr", "trc", "levels"),
    [
        # code value → expected 8-bit full-range grey (BT.2408: 203-nit white, 26-nit mid grey)
        ("hlg", "arib-std-b67", {0.38: 108, 0.75: 245, 1.0: 255}),
        ("pq", "smpte2084", {0.51: 190, 0.58: 244, 0.75: 255}),
    ],
)
def test_tone_map_hits_reference_levels(
    tmp_path: Path, hdr: str, trc: str, levels: dict[float, int]
) -> None:
    width = 256
    source = tmp_path / "ramp.mov"
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
         "-i", f"nullsrc=s={width}x16:d=0.1,format=yuv444p10le,geq=lum='64+X/W*876':cb=512:cr=512",
         "-c:v", "libx265", "-x265-params", "lossless=1:log-level=error",
         "-color_primaries", "bt2020", "-color_trc", trc, "-colorspace", "bt2020nc", str(source)],
        check=True,
    )  # fmt: skip
    out = tmp_path / "sdr.mp4"
    tone_map(source, out, hdr)
    gray = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(out), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        check=True, capture_output=True,
    ).stdout  # fmt: skip
    row = gray[8 * width : 9 * width]
    for code, expected in levels.items():
        assert abs(row[round(code * (width - 1))] - expected) <= 4, (code, expected)
