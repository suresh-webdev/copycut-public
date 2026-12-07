"""Convert HDR (HLG or PQ) video to SDR BT.709 with FFmpeg."""

from __future__ import annotations

import subprocess
from pathlib import Path

TRANSCODE_TIMEOUT_S = 1800


# HDR → SDR (BT.2408 display-light method). Built only from filters every FFmpeg build has:
# lutrgb works on integer pixels only (a float format is silently converted, which garbled the
# picture), so linear light is carried in 16-bit, scaled to HDR_PEAK_NITS.
HDR_PEAK_NITS = 1000  # PQ above this clips; HLG's nominal peak
SDR_WHITE_NITS = 203  # HDR reference white → SDR 100% (BT.2408)
TONE_KNEE = 0.75  # SDR level where the highlight roll-off starts; below it is untouched
# BT.2020 → BT.709 primaries, linear light.
_BT2020_TO_BT709 = (
    "rr=1.6605:rg=-0.5876:rb=-0.0728:"
    "gr=-0.1246:gg=1.1329:gb=-0.0083:"
    "br=-0.0182:bg=-0.1006:bb=1.1187"
)


def _tone_map_filters(hdr: str) -> str:
    e = "(val/maxval)"
    if hdr == "hlg":
        # Inverse OETF, then the OOTF (system gamma 1.2 at 1000 nits) per channel.
        scene = f"if(lte({e}\\,0.5)\\,{e}*{e}/3\\,(exp(({e}-0.55991073)/0.17883277)+0.28466892)/12)"
        relative = f"pow({scene}\\,1.2)"
    else:
        p = f"pow({e}\\,1/78.84375)"
        nits = f"10000*pow(max({p}-0.8359375\\,0)/(18.8515625-18.6875*{p})\\,1/0.1593017578125)"
        relative = f"min({nits}/{HDR_PEAK_NITS}\\,1)"
    x = f"(val/maxval*{HDR_PEAK_NITS / SDR_WHITE_NITS})"
    k = TONE_KNEE
    rolled = f"if(lte({x}\\,{k})\\,{x}\\,{k}+{1 - k}*(1-exp(-({x}-{k})/{1 - k})))"
    to_linear = f"clip({relative}*maxval\\,0\\,maxval)"
    to_sdr = f"clip(pow({rolled}\\,1/2.4)*maxval\\,0\\,maxval)"  # BT.1886 display gamma
    return (
        "scale=in_color_matrix=bt2020:in_range=auto:out_range=pc,format=gbrp16le,"
        f"lutrgb=r={to_linear}:g={to_linear}:b={to_linear},"
        f"colorchannelmixer={_BT2020_TO_BT709},"
        f"lutrgb=r={to_sdr}:g={to_sdr}:b={to_sdr},"
        "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
    )


def tone_map(source: Path, destination: Path, hdr: str) -> None:
    filters = _tone_map_filters(hdr)
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-an",
            "-vf",
            filters,
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "12",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
            str(destination),
        ],
        check=True,
        timeout=TRANSCODE_TIMEOUT_S,
        capture_output=True,
    )
