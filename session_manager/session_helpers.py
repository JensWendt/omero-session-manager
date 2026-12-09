from omero.clients import BaseClient
from omero.gateway import BlitzGateway, ExperimenterWrapper
from omero.api import ISessionPrx
from omero.model import SessionI

from typing import Any

from .time_helpers import to_iso_datetime

MAX_DESCRIPTION_LENGTH = 100
# ISession has no way to update Session.message, so the description is kept in the
# session input environment under this key.
DESCRIPTION_KEY = "session_manager.description"


def __unwrap(value):
    """Return the raw value of an OMERO rtype, or the value itself."""
    return getattr(value, "val", value)


def __attr(session: SessionI, name: str) -> int | str | None:
    """Read a Session field, unwrapping rtypes."""
    return __unwrap(getattr(session, name, None))


def __get_description(service: ISessionPrx, uuid: str) -> str:
    """Return the description of a session, or an empty string."""
    try:
        return str(__unwrap(service.getInput(uuid, DESCRIPTION_KEY))) or ""
    except Exception:
        return ""


def __set_description(service: ISessionPrx, uuid: str, description: str) -> None:
    """Set the description of a session, or remove it if empty."""
    from omero.rtypes import rstring
    # A null value removes the key.
    service.setInput(uuid, DESCRIPTION_KEY, rstring(description) if description else None)


def get_session_service(conn: BlitzGateway) -> ISessionPrx:
    """Return the ISession service for the given BlitzGateway."""
    return conn.c.sf.getSessionService()


def get_session_uuid(session: SessionI) -> str:
    """Return the UUID of a session, unwrapping rtypes."""
    return str(__attr(session, "uuid"))


def get_session_group(session: SessionI) -> str:
    """Return the group name of a session, unwrapping rtypes."""
    details = __attr(session, "details")
    if details is None:
        return ""
    group = __attr(details, "group")
    if group is None:
        return ""
    return str(__attr(group, "name"))


def get_session_id(session: SessionI) -> str:
    """Return the numeric ID of a session, unwrapping rtypes."""
    return str(__attr(session, "id"))


def is_current_session(session: SessionI, client: BaseClient) -> bool:
    """Return True if the given session is the current session of the given client."""
    return get_session_uuid(session) == client.getSessionId()


def get_session_description(service: ISessionPrx, session: SessionI) -> str:
    """Return the session description, or an empty string."""
    return __get_description(service, get_session_uuid(session))


def set_session_description(service: ISessionPrx, session: SessionI, description: str) -> None:
    """Return the session description, or an empty string."""
    __set_description(service, get_session_uuid(session), description)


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


def set_session_timeouts(client: BaseClient, session: SessionI, time_to_live: int | None, time_to_idle: int | None) -> None:
    """
    Update the timeToLive and/or timeToIdle of an open session.
    time_to_live and time_to_idle are in milliseconds, or None to leave unchanged.
    """
    from omero.cmd import UpdateSessionTimeoutRequest
    from omero.rtypes import rlong

    request = UpdateSessionTimeoutRequest()
    if time_to_live is not None:
        request.timeToLive = rlong(time_to_live)
    if time_to_idle is not None:
        request.timeToIdle = rlong(time_to_idle)
    request.session = get_session_uuid(session)
    # Raises omero.CmdError if the server answers with an error.
    client.submit(request)
    del request


def session_to_row(session: SessionI, current_uuid: str, description: str = "") -> dict[str, Any]:
    """Describe a session for the client. The UUID is deliberately omitted."""
    started = __attr(session, "started")
    return {
        "id": __attr(session, "id"),
        "group": get_session_group(session),
        "timeToLive": __attr(session, "timeToLive"),
        "timeToIdle": __attr(session, "timeToIdle"),
        "description": description or "",
        "userAgent": __attr(session, "userAgent"),
        "started": started,
        "startedIso": to_iso_datetime(started),
        "current": __attr(session, "uuid") == current_uuid,
    }


def sort_rows(rows: list[dict]) -> list[dict[str, Any]]:
    """Most recently started first."""
    return sorted(rows, key=lambda row: row.get("started") or 0, reverse=True)


def find_session(sessions: list[SessionI], session_id: int) -> SessionI | None:
    """Return the session with the given numeric id, or None."""
    for session in sessions:
        if __attr(session, "id") == session_id:
            return session
    return None
