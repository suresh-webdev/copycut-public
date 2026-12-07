"""ffprobe-based gate for untrusted media.

Every uploaded file is probed and checked against limits BEFORE any decode/transcode.
Run this only inside sandboxed, network-isolated workers. Never log filenames or paths —
callers log the asset id only.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from .limits import MediaLimits


class MediaRejected(ValueError):
    """Raised when a file fails validation. `code` is safe to log; the message may not be."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class ProbeResult:
    container: str
    kind: str  # "video" | "image" | "audio"
    duration_ms: int | None
    width: int | None
    height: int | None
    fps: float | None
    video_codec: str | None
    audio_codec: str | None
    pix_fmt: str | None
    color_transfer: str | None
    hdr: str  # "none" | "hlg" | "pq"
    size_bytes: int


def run_ffprobe(
    path: Path, ffprobe_bin: str = "ffprobe", timeout_s: float = 30.0
) -> dict[str, Any]:
    cmd = [
        ffprobe_bin,
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]  # fmt: skip
    try:
        out = subprocess.run(cmd, capture_output=True, check=True, timeout=timeout_s)
    except subprocess.TimeoutExpired as e:
        raise MediaRejected("PROBE_TIMEOUT", "ffprobe timed out") from e
    except subprocess.CalledProcessError as e:
        raise MediaRejected("PROBE_FAILED", "ffprobe could not parse file") from e
    data: dict[str, Any] = json.loads(out.stdout)
    return data


def _rotation(stream: dict[str, Any]) -> int:
    """Display rotation in degrees (0..359): display-matrix side data, else the legacy tag."""
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            return round(float(side["rotation"])) % 360
    try:
        return int(stream.get("tags", {}).get("rotate", 0)) % 360
    except ValueError:
        return 0


def _fps(stream: dict[str, Any]) -> float | None:
    rate = stream.get("avg_frame_rate") or stream.get("r_frame_rate")
    if not rate or rate in ("0/0", "0"):
        return None
    try:
        return float(Fraction(rate))
    except (ValueError, ZeroDivisionError):
        return None


def _hdr(transfer: str | None) -> str:
    if transfer == "arib-std-b67":
        return "hlg"
    if transfer == "smpte2084":
        return "pq"
    return "none"


def interpret(raw: dict[str, Any], size_bytes: int, limits: MediaLimits) -> ProbeResult:
    """Pure function: turn ffprobe JSON into a ProbeResult, enforcing limits."""
    if size_bytes > limits.max_size_bytes:
        raise MediaRejected("TOO_LARGE", "file exceeds size limit")

    fmt = raw.get("format", {})
    container = str(fmt.get("format_name", ""))
    if not any(c in limits.allowed_containers for c in container.split(",")):
        raise MediaRejected("CONTAINER", f"container not allowed: {container}")

    streams: list[dict[str, Any]] = raw.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None and audio is None:
        raise MediaRejected("NO_STREAMS", "no audio or video streams")

    vcodec = video.get("codec_name") if video else None
    acodec = audio.get("codec_name") if audio else None
    if vcodec is not None and vcodec not in limits.allowed_video_codecs:
        raise MediaRejected("VIDEO_CODEC", f"video codec not allowed: {vcodec}")
    if acodec is not None and acodec not in limits.allowed_audio_codecs:
        raise MediaRejected("AUDIO_CODEC", f"audio codec not allowed: {acodec}")

    is_image = vcodec in limits.image_codecs
    kind = "image" if is_image else ("video" if video else "audio")

    duration_ms: int | None = None
    if kind != "image":
        try:
            duration_ms = round(float(fmt["duration"]) * 1000)
        except (KeyError, ValueError) as e:
            raise MediaRejected("NO_DURATION", "duration missing") from e
        if duration_ms > limits.max_duration_ms:
            raise MediaRejected("TOO_LONG", "duration exceeds limit")

    width = int(video["width"]) if video and "width" in video else None
    height = int(video["height"]) if video and "height" in video else None
    if width and height and max(width, height) > limits.max_dimension_px:
        raise MediaRejected("TOO_BIG_DIMENSIONS", "resolution exceeds limit")
    # Phones store portrait video as landscape + a rotation flag; players (and the renderer)
    # show it upright, so report the upright size or crops and fits come out sideways.
    if video and _rotation(video) % 180 == 90:
        width, height = height, width

    transfer = video.get("color_transfer") if video else None
    return ProbeResult(
        container=container,
        kind=kind,
        duration_ms=duration_ms,
        width=width,
        height=height,
        fps=_fps(video) if video and not is_image else None,
        video_codec=vcodec,
        audio_codec=acodec,
        pix_fmt=video.get("pix_fmt") if video else None,
        color_transfer=transfer,
        hdr=_hdr(transfer),
        size_bytes=size_bytes,
    )


def probe(path: Path, limits: MediaLimits, ffprobe_bin: str = "ffprobe") -> ProbeResult:
    size = path.stat().st_size
    if size > limits.max_size_bytes:  # reject before handing the file to ffprobe at all
        raise MediaRejected("TOO_LARGE", "file exceeds size limit")
    return interpret(run_ffprobe(path, ffprobe_bin), size, limits)
