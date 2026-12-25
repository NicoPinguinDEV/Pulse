"""Shared audio selection for the support queue and automatic waiting-room music."""
from pathlib import Path

import discord

import pulse_paths


def _playable(candidate: Path) -> Path | None:
    try:
        candidate = candidate.resolve()
        return candidate if candidate.is_file() and candidate.stat().st_size > 0 else None
    except (OSError, RuntimeError):
        return None


def waiting_music_path(cfg: dict) -> Path | None:
    if not cfg.get("waiting_music_enabled"):
        return None
    raw = str(cfg.get("waiting_music_path") or "").strip()
    custom = _playable(pulse_paths.DATA_DIR / raw) if raw else None
    return custom or _playable(pulse_paths.CODE_DIR / "assets" / "waiting_lounge.mp3")


class WaitingMusicSource(discord.FFmpegOpusAudio):
    """Encode directly into Discord's 20 ms Opus packets in the FFmpeg process."""

    def __init__(self, path: Path, *, loop: bool = True):
        super().__init__(
            str(path),
            before_options="-stream_loop -1" if loop else None,
            options="-map 0:a:0 -vn -frame_duration 20 -page_duration 20000",
            bitrate=96,
        )

    def read(self) -> bytes:
        packet = super().read()
        # FFmpeg's Ogg stream starts with metadata packets, which aren't RTP audio.
        while packet.startswith((b"OpusHead", b"OpusTags")):
            packet = super().read()
        return packet
