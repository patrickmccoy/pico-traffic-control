import asyncio
import json

import pytest

import web_status
from web_status import StatusServer, route


def status(since=None):
    return {"phase": {"name": "all red"}, "fault": {"active": False}, "since": since}


@pytest.mark.parametrize("line, code", [
    ("GET / HTTP/1.1", 200),
    ("GET /index.html HTTP/1.1", 200),
    ("HEAD / HTTP/1.1", 200),
    ("GET /api/status HTTP/1.1", 200),
    ("GET /api/status?t=123 HTTP/1.1", 200),
    ("GET /nope HTTP/1.1", 404),
    ("POST /api/status HTTP/1.1", 405),
    ("PUT / HTTP/1.1", 405),
    ("garbage", 400),
    ("", 400),
    ("GET / FTP/1.0", 400),
])
def test_routing(line, code):
    assert route(line, status)[0] == code


def test_status_is_json():
    _code, ctype, body = route("GET /api/status HTTP/1.1", status)
    assert ctype == "application/json"
    assert json.loads(body) == status()


@pytest.mark.parametrize("target, since", [
    ("/api/status", None),
    ("/api/status?since=12", 12),
    ("/api/status?x=1&since=7", 7),
    ("/api/status?since=abc", None),
])
def test_since_is_passed_through(target, since):
    _code, _ctype, body = route(f"GET {target} HTTP/1.1", status)
    assert json.loads(body)["since"] == since


def test_page_is_served_from_file():
    _code, ctype, body = route("GET / HTTP/1.1", status)
    assert ctype.startswith("text/html") and body == web_status.PAGE_PATH


async def fetch(port, request):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(request)
    await writer.drain()
    data = await reader.read()
    writer.close()
    return data


def test_server_round_trip(tmp_path, monkeypatch):
    page = tmp_path / "index.html"
    page.write_text("<html>cabinet</html>")
    monkeypatch.setattr(web_status, "PAGE_PATH", str(page))

    def boom(since=None):
        raise RuntimeError("snapshot broke")

    async def scenario():
        srv = StatusServer(status, port=0, log=lambda m: None)
        server = await srv.start(host="127.0.0.1")
        port = server.sockets[0].getsockname()[1]
        api = await fetch(port, b"GET /api/status HTTP/1.1\r\nHost: x\r\n\r\n")
        html = await fetch(port, b"GET / HTTP/1.1\r\n\r\n")
        post = await fetch(port, b"POST /api/status HTTP/1.1\r\n\r\n")
        srv._status_fn = boom
        broken = await fetch(port, b"GET /api/status HTTP/1.1\r\n\r\n")
        server.close()
        return srv, api, html, post, broken

    srv, api, html, post, broken = asyncio.run(scenario())
    head, body = api.split(b"\r\n\r\n", 1)
    assert head.startswith(b"HTTP/1.0 200") and json.loads(body) == status()
    assert html.startswith(b"HTTP/1.0 200") and html.endswith(b"<html>cabinet</html>")
    assert post.startswith(b"HTTP/1.0 405")
    assert broken == b""  # connection closed, error contained
    assert srv.requests == 4 and srv.errors == 1


def test_real_page_exists_and_polls_the_api():
    import pathlib

    page = pathlib.Path(__file__).parent.parent / "src" / web_status.PAGE_PATH
    text = page.read_text()
    assert "/api/status" in text
    assert "http://" not in text and "https://" not in text  # no external resources


class ChunkReader:
    """A stream reader that hands back the request in fixed-size pieces."""

    def __init__(self, data, size):
        self._pieces = [data[i : i + size] for i in range(0, len(data), size)]
        self.reads = 0

    async def read(self, _n):
        self.reads += 1
        return self._pieces.pop(0) if self._pieces else b""


@pytest.mark.parametrize("size", [1, 2, 3, 5, 256])
def test_request_line_read_across_any_split(size):
    data = b"GET /api/status?since=4 HTTP/1.1\r\nHost: x\r\nAccept: */*\r\n\r\n"
    line = asyncio.run(web_status.read_request_line(ChunkReader(data, size)))
    assert line == b"GET /api/status?since=4 HTTP/1.1\r\n"


def test_request_head_is_read_to_the_end_then_stops():
    data = b"GET / HTTP/1.1\r\nHost: x\r\n\r\n"
    reader = ChunkReader(data + b"trailing body", 4)
    asyncio.run(web_status.read_request_line(reader))
    assert reader._pieces  # the blank line ended the head; nothing more read


def test_client_closing_early_gives_empty_line():
    assert asyncio.run(web_status.read_request_line(ChunkReader(b"GET / HT", 4))) == b""
    assert asyncio.run(web_status.read_request_line(ChunkReader(b"", 4))) == b""


def test_oversized_request_head_is_refused():
    data = b"GET / HTTP/1.1\r\n" + b"X-Pad: " + b"a" * web_status.MAX_REQUEST_BYTES + b"\r\n\r\n"
    with pytest.raises(ValueError):
        asyncio.run(web_status.read_request_line(ChunkReader(data, 256)))


def test_response_is_one_write():
    class Writer:
        def __init__(self):
            self.writes = []

        def write(self, b):
            self.writes.append(b)

        async def drain(self):
            pass

        def close(self):
            pass

        async def wait_closed(self):
            pass

    busy = []
    srv = StatusServer(status, log=lambda m: None, busy=busy.append)
    writer = Writer()
    reader = ChunkReader(b"GET /api/status HTTP/1.1\r\nHost: x\r\n\r\n", 7)
    asyncio.run(srv._handle(reader, writer))
    assert len(writer.writes) == 1
    head, body = writer.writes[0].split(b"\r\n\r\n", 1)
    assert head.startswith(b"HTTP/1.0 200") and json.loads(body) == status()
    assert busy and busy[-1] is False  # never left marked busy


class RecordingWriter:
    def __init__(self, close_fails=False):
        self.data = b""
        self.writes = 0
        self.closed = False
        self._close_fails = close_fails

    def write(self, b):
        self.writes += 1
        self.data += b

    async def drain(self):
        pass

    def close(self):
        self.closed = True
        if self._close_fails:
            raise OSError(104, "ECONNRESET")

    async def wait_closed(self):
        pass


def serve(request, status_fn=status, **writer_args):
    srv = StatusServer(status_fn, log=lambda m: None)
    writer = RecordingWriter(**writer_args)
    asyncio.run(srv._handle(ChunkReader(request, 64), writer))
    return srv, writer


def test_missing_page_file_is_a_404(monkeypatch):
    monkeypatch.setattr(web_status, "PAGE_PATH", "/nonexistent/index.html")
    srv, writer = serve(b"GET / HTTP/1.1\r\n\r\n")
    assert writer.data.startswith(b"HTTP/1.0 404") and b"status page file missing" in writer.data
    assert srv.errors == 0 and writer.closed


def test_page_larger_than_one_chunk_arrives_whole(tmp_path, monkeypatch):
    page = tmp_path / "index.html"
    content = bytes(range(256)) * (3 * web_status.FILE_CHUNK // 256 + 7)  # not a multiple of the chunk
    page.write_bytes(content)
    monkeypatch.setattr(web_status, "PAGE_PATH", str(page))
    _srv, writer = serve(b"GET / HTTP/1.1\r\n\r\n")
    head, body = writer.data.split(b"\r\n\r\n", 1)
    assert head.startswith(b"HTTP/1.0 200") and body == content
    # The head goes out with the first chunk, not on its own.
    assert writer.writes == -(-len(content) // web_status.FILE_CHUNK)


@pytest.mark.parametrize("target", [b"/", b"/api/status"])
def test_head_sends_headers_only(tmp_path, monkeypatch, target):
    page = tmp_path / "index.html"
    page.write_text("<html>cabinet</html>")
    monkeypatch.setattr(web_status, "PAGE_PATH", str(page))
    _srv, writer = serve(b"HEAD " + target + b" HTTP/1.1\r\n\r\n")
    head, body = writer.data.split(b"\r\n\r\n", 1)
    assert head.startswith(b"HTTP/1.0 200") and body == b""


def test_responses_close_the_connection_and_are_not_cached():
    _srv, writer = serve(b"GET /api/status HTTP/1.1\r\n\r\n")
    head = writer.data.split(b"\r\n\r\n", 1)[0]
    assert b"Connection: close" in head and b"Cache-Control: no-store" in head
    assert b"Content-Length: " in head


def test_idle_connection_times_out_quietly(monkeypatch):
    """Browsers open spare connections and may never send on them."""
    monkeypatch.setattr(web_status, "REQUEST_TIMEOUT_S", 0.05)
    logs = []

    class SilentReader:
        async def read(self, _n):
            await asyncio.sleep(10)

    srv = StatusServer(status, log=logs.append)
    writer = RecordingWriter()
    asyncio.run(srv._handle(SilentReader(), writer))
    assert srv.timeouts == 1 and srv.errors == 0 and logs == []
    assert writer.closed and writer.data == b""


def test_status_failure_is_an_error_but_the_connection_still_closes():
    def broken(since=None):
        raise RuntimeError("snapshot broke")

    srv, writer = serve(b"GET /api/status HTTP/1.1\r\n\r\n", status_fn=broken)
    assert srv.errors == 1 and writer.closed and writer.data == b""


def test_client_vanishing_at_close_is_harmless():
    srv, writer = serve(b"GET /api/status HTTP/1.1\r\n\r\n", close_fails=True)
    assert srv.errors == 0 and writer.data.startswith(b"HTTP/1.0 200")


def test_heap_is_collected_after_every_request(monkeypatch):
    calls = []
    monkeypatch.setattr(web_status, "heap_free", lambda: calls.append(1) or 123)
    srv, _writer = serve(b"GET /api/status HTTP/1.1\r\n\r\n")
    serve(b"garbage\r\n\r\n")
    assert len(calls) >= 2 and srv.heap_free == 123
