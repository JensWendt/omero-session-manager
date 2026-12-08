import json

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from omeroweb.decorators import login_required

from omero.gateway import BlitzGateway, ExperimenterWrapper
from omero.api import ISessionPrx

from typing import Any, Callable

from .session_helpers import (
    DESCRIPTION_KEY,
    attr,
    clean_description,
    minutes_to_millis,
    timeout_update_millis,
    unwrap,
    find_session,
    session_to_row,
    sort_rows,
)


class BadRequest(Exception):
    pass


def _json(payload: dict[str, Any], status: int = 200) -> JsonResponse:
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"
    return response


def _body(request: HttpRequest) ->  dict[str, Any]:
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        raise BadRequest("Invalid JSON body")
    if not isinstance(data, dict):
        raise BadRequest("Invalid JSON body")
    return data


def _service(conn: BlitzGateway) -> ISessionPrx:
    return conn.c.sf.getSessionService()


def _get_description(service: ISessionPrx, uuid: str) -> str:
    try:
        return str(unwrap(service.getInput(uuid, DESCRIPTION_KEY))) or ""
    except Exception:
        return ""


def _set_description(service: ISessionPrx, uuid: str, description: str) -> None:
    from omero.rtypes import rstring

    # A null value removes the key.
    service.setInput(
        uuid, DESCRIPTION_KEY, rstring(description) if description else None
    )


CMD_ERRORS = {
    "non-admin-disabling": "Only administrators can disable a timeout",
    "no-update-performed": "No change: the values are already set (or capped by the server maximum)",
    "no-session": "Session not found",
}


def _error_text(exc: BaseException) -> str:
    """Ice exceptions stringify to a full server stack trace; keep the message."""
    err = getattr(exc, "err", None)  # omero.CmdError
    if err is not None and getattr(err, "name", None):
        return CMD_ERRORS.get(err.name, err.name)
    return getattr(exc, "message", None) or str(exc).split("\n")[0]


def _guard(func: Callable):
    """Turn exceptions into JSON error responses."""

    def wrapper(request, *args, **kwargs):
        try:
            return func(request, *args, **kwargs)
        except BadRequest as exc:
            return _json({"ok": False, "error": str(exc)}, 400)
        except Exception as exc:
            return _json({"ok": False, "error": _error_text(exc)}, 500)

    wrapper.__name__ = func.__name__
    return wrapper


@login_required()
def index(request: HttpRequest, conn: BlitzGateway, **kwargs) -> HttpResponse:
    user: ExperimenterWrapper = conn.getUser()
    context = {
        "firstName": user.firstName,
        "lastName": user.lastName,
    }
    return render(request, "session_manager/index.html", context)


@login_required()
@require_GET
@_guard
def api_sessions_list(request: HttpRequest, conn: BlitzGateway, **kwargs) -> JsonResponse:
    current_uuid = conn.c.getSessionId()
    service = _service(conn)
    rows = [
        session_to_row(s, current_uuid, _get_description(service, str(attr(s, "uuid"))))
        for s in service.getMyOpenSessions()
    ]
    return _json({"ok": True, "sessions": sort_rows(rows)})


@login_required()
@require_POST
@_guard
def api_session_uuid(request: HttpRequest, session_id: str | int, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Return one session UUID, only when explicitly requested."""
    session = find_session(_service(conn).getMyOpenSessions(), int(session_id))
    if session is None:
        return _json({"ok": False, "error": "Session not found"}, 404)
    return _json({"ok": True, "uuid": attr(session, "uuid")})


@login_required()
@require_POST
@_guard
def api_session_description(request: HttpRequest, session_id: str | int, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Change the description of an open session."""
    try:
        description = clean_description(_body(request).get("description", ""))
    except ValueError as exc:
        raise BadRequest(str(exc))

    service = _service(conn)
    session = find_session(service.getMyOpenSessions(), int(session_id))
    if session is None:
        return _json({"ok": False, "error": "Session not found"}, 404)
    _set_description(service, str(attr(session, "uuid")), description)
    return _json({"ok": True, "id": int(session_id), "description": description})


@login_required()
@require_POST
@_guard
def api_session_timeouts(request: HttpRequest, session_id: str | int, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Change timeToLive and/or timeToIdle of an open session."""
    from omero.cmd import UpdateSessionTimeoutRequest
    from omero.rtypes import rlong

    data = _body(request)
    try:
        time_to_live = timeout_update_millis(data.get("timeToLiveMinutes"))
        time_to_idle = timeout_update_millis(data.get("timeToIdleMinutes"))
    except ValueError as exc:
        raise BadRequest(str(exc))
    if time_to_live is None and time_to_idle is None:
        raise BadRequest("Provide timeToLiveMinutes and/or timeToIdleMinutes")

    session = find_session(_service(conn).getMyOpenSessions(), int(session_id))
    if session is None:
        return _json({"ok": False, "error": "Session not found"}, 404)

    request_cmd = UpdateSessionTimeoutRequest()
    request_cmd.session = attr(session, "uuid")
    if time_to_live is not None:
        request_cmd.timeToLive = rlong(time_to_live)
    if time_to_idle is not None:
        request_cmd.timeToIdle = rlong(time_to_idle)
    # Raises omero.CmdError if the server answers with an error.
    conn.c.submit(request_cmd)
    return _json({"ok": True, "id": int(session_id)})


@login_required()
@require_POST
@_guard
def api_session_create(request: HttpRequest, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Open a new session for the current user, optionally described."""
    data = _body(request)
    try:
        description = clean_description(data.get("description", ""))
        time_to_live = minutes_to_millis(data.get("timeToLiveMinutes"))
        time_to_idle = minutes_to_millis(data.get("timeToIdleMinutes"))
    except ValueError as exc:
        raise BadRequest(str(exc))

    service = _service(conn)
    group = conn.getEventContext().groupName
    # createUserSession needs the "has password" flag. setSecurityPassword
    # accepts the UUID of a live session as credentials, so no password is needed.
    conn.c.sf.setSecurityPassword(conn.c.getSessionId())
    # 0 lets the server apply its default timeouts.
    session = service.createUserSession(time_to_live, time_to_idle, group)
    if description:
        _set_description(service, str(attr(session, "uuid")), description)
    return _json(
        {"ok": True, "id": attr(session, "id"), "description": description}
    )


@login_required()
@require_POST
@_guard
def api_sessions_delete(request: HttpRequest, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Close one or more sessions, except the current one."""
    ids = _body(request).get("ids")
    if not isinstance(ids, list) or not ids or not all(
        isinstance(i, int) and not isinstance(i, bool) for i in ids
    ):
        raise BadRequest("'ids' must be a non-empty list of session ids")

    service: ISessionPrx = _service(conn)
    current_uuid: str = conn.c.getSessionId()
    sessions = list(service.getMyOpenSessions())

    closed, errors = [], []
    for session_id in ids:
        session = find_session(sessions, session_id)
        if session is None:
            errors.append({"id": session_id, "error": "Session not found"})
        elif attr(session, "uuid") == current_uuid:
            errors.append({"id": session_id, "error": "Cannot remove the current session"})
        else:
            try:
                service.closeSession(session)
                closed.append(session_id)
            except Exception as exc:
                errors.append({"id": session_id, "error": _error_text(exc)})
    return _json({"ok": not errors, "closed": closed, "errors": errors})
