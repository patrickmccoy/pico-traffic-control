# web_status.py — read-only status web server for the traffic controller.
#
# GET /             the status page (www/index.html)
# GET /api/status   a JSON snapshot of the system
#
# Nothing here can change the signals. Each request is handled quickly and
# every error is contained, so the controller task is never held up or broken.
#
# The Pico's heap is small, so the request path keeps allocations down: the
# request is read in a few chunks under a single timeout (not a task per header
# line), the response goes out in one write, and the heap is collected after
# every request so garbage never builds up between polls.
import asyncio
import gc
import json

PAGE_PATH = "www/index.html"
REQUEST_TIMEOUT_S = 5
MAX_REQUEST_BYTES = 4096
READ_CHUNK = 256
FILE_CHUNK = 1024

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


async def read_request_line(reader):
    """Read a request's head and return its first line (bytes).

    The headers are read and discarded: closing a socket with unread data
    makes lwIP send a reset, which can arrive before the client reads the
    response. Returns b"" if the client closes before sending a line.
    """
    data = b""
    line = None
    total = 0
    while True:
        chunk = await reader.read(READ_CHUNK)
        if not chunk:
            return line or b""
        total += len(chunk)
        if total > MAX_REQUEST_BYTES:
            raise ValueError("request head too large")
        data += chunk
        if line is None:
            end = data.find(b"\n")
            if end < 0:
                continue
            line = data[: end + 1]
        if b"\r\n\r\n" in data or b"\n\n" in data:
            return line
        data = data[-3:]  # enough to spot an end marker split across reads


def heap_free():
    """Collect garbage and return the free heap, or None off the Pico."""
    gc.collect()
    mem_free = getattr(gc, "mem_free", None)
    return mem_free() if mem_free else None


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
    def __init__(self, status_fn, port=80, log=print, busy=None):
        self._status_fn = status_fn
        self._port = port
        self._log = log
        # busy(True) / busy(False) around the synchronous work of a request
        # (building and writing the response, collecting garbage); the watchdog
        # uses it to record what the board was doing if it hangs.
        self._busy = busy or (lambda flag: None)
        self.requests = 0
        self.errors = 0
        # Connections closed for sending no request in time. Browsers open
        # spare connections ahead of need and often never use them, so these
        # are normal and not counted as errors.
        self.timeouts = 0
        self.heap_free = heap_free()  # as of the end of the last request

    async def start(self, host="0.0.0.0"):
        server = await asyncio.start_server(self._handle, host, self._port)
        self._log(f"web: status page on port {self._port}")
        return server

    async def _handle(self, reader, writer):
        self.requests += 1
        try:
            line = await asyncio.wait_for(read_request_line(reader), REQUEST_TIMEOUT_S)
            request = line.decode("utf-8", "replace")
            self._busy(True)
            code, content_type, body = route(request, self._status_fn)
            head_only = request.startswith("HEAD ")
            if isinstance(body, str):
                await self._send_file(writer, code, content_type, body, head_only)
            else:
                # One write, so the response leaves as one segment rather than
                # a header segment that waits on the client's delayed ACK.
                head = response_head(code, content_type, len(body))
                writer.write(head if head_only else head + body)
                self._busy(False)
                await writer.drain()
        except asyncio.TimeoutError:
            self._busy(False)
            self.timeouts += 1
        except Exception as e:  # noqa: BLE001 — never let a bad request reach the controller
            self._busy(False)
            self.errors += 1
            self._log("web: request failed: " + repr(e))
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:  # noqa: BLE001, S110 — client already gone; nothing to do
                pass
            self._busy(True)
            self.heap_free = heap_free()
            self._busy(False)

    async def _send_file(self, writer, code, content_type, path, head_only):
        try:
            # MicroPython has no async file I/O; reads below are small chunks.
            f = open(path, "rb")  # noqa: ASYNC230, SIM115 — closed by the with block below
        except OSError:
            writer.write(response_head(404, "text/plain") + b"status page file missing\n")
            await writer.drain()
            return
        with f:
            head = response_head(code, content_type)
            if head_only:
                writer.write(head)
            else:
                chunk = f.read(FILE_CHUNK)
                writer.write(head + chunk)
                while chunk:
                    await writer.drain()
                    chunk = f.read(FILE_CHUNK)
                    if chunk:
                        writer.write(chunk)
            await writer.drain()
