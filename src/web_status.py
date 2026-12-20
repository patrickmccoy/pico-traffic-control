# web_status.py — read-only status web server for the traffic controller.
#
# GET /             the status page (www/index.html)
# GET /api/status   a JSON snapshot of the system
#
# Nothing here can change the signals. Each request is handled quickly and
# every error is contained, so the controller task is never held up or broken.
import asyncio
import json

PAGE_PATH = "www/index.html"
REQUEST_TIMEOUT_S = 5
MAX_HEADER_LINES = 50
CHUNK = 512

_REASONS = {200: "OK", 400: "Bad Request", 404: "Not Found", 405: "Method Not Allowed"}


def route(request_line, status_fn):
    """Decide the response to an HTTP request line.

    Returns (code, content_type, body), where body is bytes, or a str path to
    a file to stream. status_fn(since) returns the status snapshot as a dict;
    since is the ?since= event sequence number, or None.
    """
    parts = request_line.split()
    if len(parts) != 3 or not parts[2].startswith("HTTP/"):
        return 400, "text/plain", b"bad request\n"
    method, target, _ = parts
    if method not in ("GET", "HEAD"):
        return 405, "text/plain", b"read-only: only GET is supported\n"
    path, _, query = target.partition("?")
    if path in ("/", "/index.html"):
        return 200, "text/html; charset=utf-8", PAGE_PATH
    if path == "/api/status":
        return 200, "application/json", json.dumps(status_fn(_since(query))).encode()
    return 404, "text/plain", b"not found\n"


def _since(query):
    for pair in query.split("&"):
        key, _, value = pair.partition("=")
        if key == "since":
            try:
                return int(value)
            except ValueError:
                return None
    return None


def response_head(code, content_type, length=None):
    lines = [
        f"HTTP/1.0 {code} {_REASONS.get(code, '')}",
        f"Content-Type: {content_type}",
        "Cache-Control: no-store",
        "Connection: close",
    ]
    if length is not None:
        lines.append(f"Content-Length: {length}")
    return ("\r\n".join(lines) + "\r\n\r\n").encode()


class StatusServer:
    def __init__(self, status_fn, port=80, log=print):
        self._status_fn = status_fn
        self._port = port
        self._log = log
        self.requests = 0
        self.errors = 0

    async def start(self, host="0.0.0.0"):
        server = await asyncio.start_server(self._handle, host, self._port)
        self._log(f"web: status page on port {self._port}")
        return server

    async def _handle(self, reader, writer):
        self.requests += 1
        try:
            line = await asyncio.wait_for(reader.readline(), REQUEST_TIMEOUT_S)
            # Read and ignore the headers.
            for _ in range(MAX_HEADER_LINES):
                header = await asyncio.wait_for(reader.readline(), REQUEST_TIMEOUT_S)
                if not header or header in (b"\r\n", b"\n"):
                    break
            request = line.decode("utf-8", "replace") if line else ""
            code, content_type, body = route(request, self._status_fn)
            head_only = request.startswith("HEAD ")
            if isinstance(body, str):
                await self._send_file(writer, code, content_type, body, head_only)
            else:
                writer.write(response_head(code, content_type, len(body)))
                if not head_only:
                    writer.write(body)
                await writer.drain()
        except Exception as e:  # noqa: BLE001 — never let a bad request reach the controller
            self.errors += 1
            self._log("web: request failed: " + repr(e))
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:  # noqa: BLE001, S110 — client already gone; nothing to do
                pass

    async def _send_file(self, writer, code, content_type, path, head_only):
        try:
            # MicroPython has no async file I/O; reads below are small chunks.
            f = open(path, "rb")  # noqa: ASYNC230, SIM115 — closed by the with block below
        except OSError:
            writer.write(response_head(404, "text/plain"))
            writer.write(b"status page file missing\n")
            await writer.drain()
            return
        with f:
            writer.write(response_head(code, content_type))
            if not head_only:
                while True:
                    chunk = f.read(CHUNK)
                    if not chunk:
                        break
                    writer.write(chunk)
                    await writer.drain()
            await writer.drain()
