"""Shared audio selection for the support queue and automatic waiting-room music."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pulse_paths


def _playable(candidate: Path) -> Path | None:
    try:
        candidate = candidate.resolve()
        return candidate if candidate.is_file() and candidate.stat().st_size > 0 else None
    except (OSError, RuntimeError):
        return None


def configured_audio_path(cfg: dict, key: str) -> Path | None:
    raw = str(cfg.get(key) or "").strip()
    if not raw:
        return None
    return _playable(pulse_paths.DATA_DIR / raw)


def waiting_music_path(cfg: dict, *, now: datetime | None = None) -> Path | None:
    if not cfg.get("waiting_music_enabled"):
        return None

    berlin = ZoneInfo("Europe/Berlin")
    local = now.astimezone(berlin) if now is not None else datetime.now(berlin)
    date = (local.month, local.day)
    assets = pulse_paths.CODE_DIR / "assets"
    seasonal = None
    if (12, 24) <= date <= (12, 30):
        seasonal = _playable(assets / "waiting_christmas.mp3")
    elif date in {(12, 31), (1, 1), (1, 2)}:
        seasonal = _playable(assets / "waiting_new_year.mp3")
    return (
        seasonal or configured_audio_path(cfg, "waiting_music_path")
        or _playable(assets / "waiting_lounge.mp3")
    )
