from urllib.parse import urlsplit

from starlette.responses import JSONResponse

LOCAL = {"127.0.0.1", "localhost", "[::1]", "testserver"}


class LocalGuard:
    """The API reads and writes local files, so other websites must not be able to call it."""

    def __init__(self, app, allowed_hosts: set[str] = frozenset()):
        self._app = app
        self._allowed = LOCAL | set(allowed_hosts)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = {k.decode("latin1"): v.decode("latin1") for k, v in scope["headers"]}
            host = headers.get("host", "")
            origin = headers.get("origin")
            foreign = origin is not None and urlsplit(origin).netloc != host
            if _name(host) not in self._allowed or foreign or headers.get("sec-fetch-site") == "cross-site":
                return await JSONResponse({"detail": "Bu adrese izin yok."}, 403)(scope, receive, send)
        await self._app(scope, receive, send)


def _name(host: str) -> str:
    return host.rsplit(":", 1)[0] if not host.endswith("]") else host
