from datetime import datetime, timezone
from typing import Any


def to_iso_datetime(epoch_millis: int | str | None) -> str | None:
    """Convert epoch milliseconds to a UTC ISO-8601 string, or None."""
    if epoch_millis in (None, ""):
        return None
    try:
        dt = datetime.fromtimestamp(int(epoch_millis) / 1000.0, tz=timezone.utc)
    except (TypeError, ValueError, OSError, OverflowError):
        return None
    return dt.isoformat()


def minutes_to_millis(value: Any) -> int:
    """Convert an optional number of minutes to milliseconds (0 = server default)."""
    if value in (None, ""):
        return 0
    try:
        minutes = float(value)
    except (TypeError, ValueError):
        raise ValueError("Timeouts must be numbers of minutes")
    return int(minutes * 60000)


def timeout_update_millis(value: Any) -> int | None:
    """
    Like minutes_to_millis, but None means "leave unchanged".
    """
    if value in (None, ""):
        return None
    millis = minutes_to_millis(value)
    return millis
