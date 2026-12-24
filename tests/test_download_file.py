"""Tests for downloading release assets."""

import gzip
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock, patch

import pytest

from github_backup import github_backup


def _response(chunks, error=None):
    response = MagicMock(length=None)
    pending = list(chunks)

    def read(size):
        if pending:
            return pending.pop(0)
        if error is not None:
            raise error
        return b""

    response.read.side_effect = read
    return response


class TestDownloadFile:
    def _download(self, path, response):
        opener = MagicMock()
        opener.open.return_value = response
        with patch.object(github_backup, "build_opener", return_value=opener):
            github_backup.download_file(
                "https://api.github.com/repos/o/r/releases/assets/1",
                str(path),
                None,
            )

    def test_saves_complete_download(self, tmp_path):
        path = tmp_path / "asset.zip"
        self._download(path, _response([b"abc", b"def"]))

        assert path.read_bytes() == b"abcdef"
        assert list(tmp_path.iterdir()) == [path]

    def test_interrupted_download_leaves_no_partial_file(self, tmp_path):
        path = tmp_path / "asset.zip"
        self._download(
            path, _response([b"abc"], error=socket.error("connection reset"))
        )

        assert list(tmp_path.iterdir()) == []

    def test_interrupted_download_is_retried_on_next_run(self, tmp_path):
        path = tmp_path / "asset.zip"
        self._download(
            path, _response([b"abc"], error=socket.error("connection reset"))
        )
        self._download(path, _response([b"abc", b"def"]))

        assert path.read_bytes() == b"abcdef"


BODY = gzip.compress(b"release file " * 5000)
CUT = len(BODY) // 3
CONTENT_LENGTH = ("Content-Length", str(len(BODY)))
CHUNK_SIZE_LINE = b"%x\r\n" % len(BODY)


@pytest.fixture
def serve():
    """Return a function that serves one fixed response and gives its URL."""
    servers = []

    def _serve(headers, body):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                self.send_response(200)
                for name, value in headers:
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)
                self.close_connection = True

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        ).start()
        servers.append(server)
        return "http://127.0.0.1:{0}/asset".format(server.server_port)

    yield _serve

    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize(
    "headers, body",
    [
        ([CONTENT_LENGTH], BODY[:CUT]),
        ([CONTENT_LENGTH, ("Content-Encoding", "gzip")], BODY[:CUT]),
        ([("Transfer-Encoding", "chunked")], CHUNK_SIZE_LINE + BODY[:CUT]),
    ],
    ids=["content-length", "compressed", "chunked"],
)
class TestConnectionClosedEarly:
    def test_asset_is_not_saved_and_is_retried(self, serve, tmp_path, headers, body):
        path = tmp_path / "asset.zip"

        github_backup.download_file(serve(headers, body), str(path), None)
        assert list(tmp_path.iterdir()) == []

        github_backup.download_file(serve([CONTENT_LENGTH], BODY), str(path), None)
        assert path.read_bytes() == BODY

    def test_attachment_is_not_saved(self, serve, tmp_path, headers, body):
        metadata = github_backup.download_attachment_file(
            serve(headers, body), str(tmp_path / "attachment"), None
        )

        assert metadata["success"] is False
        assert metadata["error"]
        assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "headers, body",
    [
        ([], BODY),
        ([CONTENT_LENGTH, ("Content-Encoding", "gzip")], BODY),
        ([("Transfer-Encoding", "chunked")], CHUNK_SIZE_LINE + BODY + b"\r\n0\r\n\r\n"),
    ],
    ids=["no-content-length", "compressed", "chunked"],
)
def test_complete_responses_are_saved(serve, tmp_path, headers, body):
    url = serve(headers, body)
    asset = tmp_path / "asset.zip"
    attachment = tmp_path / "attachment"

    github_backup.download_file(url, str(asset), None)
    metadata = github_backup.download_attachment_file(url, str(attachment), None)

    assert asset.read_bytes() == BODY
    assert attachment.read_bytes() == BODY
    assert metadata["success"] is True
    assert metadata["size_bytes"] == len(BODY)
