"""Tests for downloading release assets."""

import socket
from unittest.mock import MagicMock, patch

from github_backup import github_backup


def _response(chunks, error=None):
    response = MagicMock()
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
