"""Master-password sessions for the browser dashboard."""
import secrets
from hashlib import sha256
from posixpath import normpath
from time import monotonic

from fastapi import Form, Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import HTTPConnection

from config import settings

SESSION_COOKIE = "espet_dashboard_session"
SESSION_SECONDS = 12 * 60 * 60
LOGIN_WINDOW = 60
_sessions: dict[str, float] = {}
_attempts: dict[str, tuple[float, int]] = {}
_dashboard_pages = {"/", "/cloud", "/stt", "/docs", "/redoc"}
_firmware_routes = {
    ("GET", "/api/config"), ("GET", "/api/config/version"),
    ("GET", "/api/skills/sync"), ("GET", "/api/tools"),
    ("POST", "/api/mcp/execute"), ("POST", "/api/voice/tts"),
    ("POST", "/api/voice/transcribe"), ("POST", "/api/camera/vision-query"),
    ("POST", "/api/camera/routed-vision-query"),
}


def same_origin(request: HTTPConnection) -> bool:
    scheme = {"ws": "http", "wss": "https"}.get(request.url.scheme, request.url.scheme)
    origin = request.headers.get("origin")
    return origin is None or origin == f"{scheme}://{request.url.netloc}"


def session_expiry(request: HTTPConnection) -> float:
    if not settings.dashboard_master_password:
        return 0
    return _sessions.get(request.cookies.get(SESSION_COOKIE, ""), 0)


def has_session(request: HTTPConnection) -> bool:
    return session_expiry(request) > monotonic()


def _matches(left: str, right: str) -> bool:
    return secrets.compare_digest(sha256(left.encode()).digest(), sha256(right.encode()).digest())


class DashboardAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path, method = request.url.path, request.method
        request.state.dashboard_authenticated = has_session(request)
        public = (
            method in {"GET", "HEAD"} and (
                path in {"/health", "/login", "/static/brand/espet_logo.png"}
                or normpath(path).startswith("/static/vendor/app/")
            )
        )
        if public:
            return await call_next(request)
        if request.state.dashboard_authenticated or (method == "POST" and path in {"/login", "/logout"}):
            if not same_origin(request):
                return JSONResponse({"detail": "Cross-origin dashboard request denied"}, status_code=403)
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response
        if (method, path) in _firmware_routes:
            scheme, _, token = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() == "bearer" and settings.device_api_key and _matches(token, settings.device_api_key):
                return await call_next(request)
        if method in {"GET", "HEAD"} and (path.rstrip("/") or "/") in _dashboard_pages:
            return RedirectResponse("/login", status_code=303, headers={"Cache-Control": "no-store"})
        return JSONResponse({"detail": "Sign in to ESPET to continue"}, status_code=401)


async def sign_in(request: Request, password: str = Form(default="")):
    master = settings.dashboard_master_password
    if not master:
        return RedirectResponse("/login?error=setup", status_code=303)
    now = monotonic()
    ip = request.client.host if request.client else ""
    for address, (until, _) in list(_attempts.items()):
        if until <= now:
            _attempts.pop(address)
    until, failures = _attempts.get(ip, (now + LOGIN_WINDOW, 0))
    if failures >= 5:
        return RedirectResponse("/login?error=retry", status_code=303)
    if not _matches(password, master):
        _attempts[ip] = (until, failures + 1)
        return RedirectResponse("/login?error=password", status_code=303)

    _attempts.pop(ip, None)
    for token, expiry in list(_sessions.items()):
        if expiry <= now:
            _sessions.pop(token)
    _sessions.pop(request.cookies.get(SESSION_COOKIE, ""), None)
    token = secrets.token_urlsafe(32)
    _sessions[token] = now + SESSION_SECONDS
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
        secure=request.url.scheme == "https", samesite="lax",
    )
    return response


async def sign_out(request: Request):
    _sessions.pop(request.cookies.get(SESSION_COOKIE, ""), None)
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, secure=request.url.scheme == "https", samesite="lax",
    )
    return response
