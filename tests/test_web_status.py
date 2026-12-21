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
