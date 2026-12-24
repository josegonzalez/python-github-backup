"""Tests for the clone URL of wikis."""

from unittest.mock import patch

import pytest

from github_backup import github_backup


@pytest.mark.parametrize(
    "options, expected",
    [
        ({}, "https://github.com/testuser/testuser.github.io.wiki.git"),
        (
            {"token_classic": "t0ken"},
            "https://t0ken:x-oauth-basic@github.com/testuser/testuser.github.io.wiki.git",
        ),
        ({"prefer_ssh": True}, "git@github.com:testuser/testuser.github.io.wiki.git"),
    ],
)
def test_wiki_url_of_repository_with_git_in_its_name(
    create_args, tmp_path, options, expected
):
    args = create_args(include_wiki=True, **options)
    repository = {
        "name": "testuser.github.io",
        "full_name": "testuser/testuser.github.io",
        "owner": {"login": "testuser"},
        "clone_url": "https://github.com/testuser/testuser.github.io.git",
        "ssh_url": "git@github.com:testuser/testuser.github.io.git",
        "has_wiki": True,
        "has_issues": False,
        "has_discussions": False,
    }

    with patch("github_backup.github_backup.fetch_repository") as fetch:
        github_backup.backup_repositories(args, tmp_path, [repository])

    assert fetch.call_args.args[1] == expected
