"""Bounded aggregate measurements for SQLite writer-lock contention."""
import threading

_lock = threading.Lock()
_count = 0
_total_ms = 0.0
_max_ms = 0.0
_slow_count = 0


def record_write_wait(milliseconds: float) -> None:
    global _count, _total_ms, _max_ms, _slow_count
    with _lock:
        _count += 1
        _total_ms += milliseconds
        _max_ms = max(_max_ms, milliseconds)
        _slow_count += milliseconds >= 100


def write_wait_snapshot() -> dict:
    with _lock:
        return {"count": _count, "average_ms": round(_total_ms / _count, 2) if _count else 0,
                "max_ms": round(_max_ms, 2), "slow_count": _slow_count}
