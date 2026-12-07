"""Media limits. Values come from config (media_limits.toml), never hard-coded at call sites."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path


@dataclass(frozen=True, slots=True)
class MediaLimits:
    max_size_bytes: int
    max_duration_ms: int
    max_dimension_px: int
    allowed_containers: frozenset[str]
    allowed_video_codecs: frozenset[str]
    allowed_audio_codecs: frozenset[str]
    image_codecs: frozenset[str]

    @classmethod
    def load(cls, path: Path | None = None) -> MediaLimits:
        if path is None:
            text = resources.files("copycut_media").joinpath("media_limits.toml").read_text("utf-8")
        else:
            text = path.read_text("utf-8")
        c = tomllib.loads(text)
        return cls(
            max_size_bytes=int(c["max_size_mb"]) * 1024 * 1024,
            max_duration_ms=int(c["max_duration_s"]) * 1000,
            max_dimension_px=int(c["max_dimension_px"]),
            allowed_containers=frozenset(c["allowed_containers"]),
            allowed_video_codecs=frozenset(c["allowed_video_codecs"]),
            allowed_audio_codecs=frozenset(c["allowed_audio_codecs"]),
            image_codecs=frozenset(c["image_codecs"]),
        )
