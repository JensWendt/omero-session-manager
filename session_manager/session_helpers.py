from datetime import datetime, timezone
from omero.model import SessionI

from typing import Any

MAX_DESCRIPTION_LENGTH = 100
# ISession has no way to update Session.message, so the description is kept in the
# session input environment under this key.
DESCRIPTION_KEY = "session_manager.description"


def unwrap(value):
    """Return the raw value of an OMERO rtype, or the value itself."""
    return getattr(value, "val", value)


def attr(session: SessionI, name: str) -> int | str | None:
    """Read a Session field, unwrapping rtypes."""
    return unwrap(getattr(session, name, None))


def to_iso_datetime(epoch_millis: int | str | None) -> str | None:
    """Convert epoch milliseconds to a UTC ISO-8601 string, or None."""
    if epoch_millis in (None, ""):
        return None
    try:
        dt = datetime.fromtimestamp(int(epoch_millis) / 1000.0, tz=timezone.utc)
    except (TypeError, ValueError, OSError, OverflowError):
        return None
    return dt.isoformat()


def clean_description(description: Any) -> str:
    """Validate and normalise a session description. Raises ValueError if invalid."""
    if not isinstance(description, str):
        raise ValueError("Description must be a string")
    description = description.strip()
    if len(description) > MAX_DESCRIPTION_LENGTH:
        raise ValueError(
            "Description is too long (max %d characters)" % MAX_DESCRIPTION_LENGTH
        )
    return description


def minutes_to_millis(value: Any) -> int:
    """Convert an optional number of minutes to milliseconds (0 = server default)."""
    if value in (None, ""):
        return 0
    try:
        minutes = float(value)
    except (TypeError, ValueError):
        raise ValueError("Timeouts must be numbers of minutes")
    if isinstance(value, bool) or minutes < 0 or minutes != minutes or minutes > 525600:
        raise ValueError("Timeouts must be between 0 and 525600 minutes")
    return int(minutes * 60000)


def timeout_update_millis(value: Any) -> int | None:
    """
    Like minutes_to_millis, but None means "leave unchanged" and 0 is refused.
    Non-admin users cannot disable a timeout on an existing session.
    """
    if value in (None, ""):
        return None
    millis = minutes_to_millis(value)
    if millis <= 0:
        raise ValueError("A timeout must be greater than 0 minutes")
    return millis


def session_to_row(session: SessionI, current_uuid: str, description: str = "") -> dict[str, Any]:
    """Describe a session for the client. The UUID is deliberately omitted."""
    started = attr(session, "started")
    return {
        "id": attr(session, "id"),
        "timeToLive": attr(session, "timeToLive"),
        "timeToIdle": attr(session, "timeToIdle"),
        "description": description or "",
        "userAgent": attr(session, "userAgent"),
        "userIP": attr(session, "userIP"),
        "started": started,
        "startedIso": to_iso_datetime(started),
        "current": attr(session, "uuid") == current_uuid,
    }


def sort_rows(rows: list[dict]) -> list[dict[str, Any]]:
    """Most recently started first."""
    return sorted(rows, key=lambda row: row.get("started") or 0, reverse=True)


def find_session(sessions: list[SessionI], session_id: int) -> SessionI | None:
    """Return the session with the given numeric id, or None."""
    for session in sessions:
        if attr(session, "id") == session_id:
            return session
    return None
