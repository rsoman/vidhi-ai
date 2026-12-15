"""GhCli: the harness's only way to reach GitHub for setup and the GitHub health check, through
the owner's own `gh` (spec 003 AC17, AC18, AC20; ADR 0004).

A stand-in `gh` script on PATH records its arguments and stdin and answers like gh does, so these
tests run without gh or a network. POSIX only: the stand-in is a shell script.
"""

import json
import os
import sys
from pathlib import Path

import pytest

from vidhi.adapters.github_cli import GhCli

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the stand-in gh is a sh script")

FAKE_GH = """#!/bin/sh
printf '%s\\n' "$@" > "$GH_LOG.args"
cat > "$GH_LOG.stdin"
case "$*" in
  *missing*) echo "gh: Not Found (HTTP 404)" >&2; exit 1 ;;
  *) echo '{"default_branch": "main"}' ;;
esac
"""


@pytest.fixture
def gh_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put the stand-in gh first on PATH; return the prefix of the files it writes."""
    folder = tmp_path / "bin"
    folder.mkdir()
    script = folder / "gh"
    script.write_text(FAKE_GH, encoding="utf-8")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GH_LOG", str(tmp_path / "log"))
    return tmp_path / "log"


@pytest.mark.spec003_AC17
def test_a_body_goes_on_stdin_and_no_token_is_passed(gh_log: Path) -> None:
    result = GhCli().api("POST", "repos/acme/shop/actions/variables", {"name": "A", "value": "b"})
    assert result.ok
    args = Path(f"{gh_log}.args").read_text("utf-8").split("\n")
    assert args[:3] == ["api", "-X", "POST"]
    assert "--input" in args and "repos/acme/shop/actions/variables" in args
    assert json.loads(Path(f"{gh_log}.stdin").read_text("utf-8")) == {"name": "A", "value": "b"}
    assert not any("token" in arg.lower() for arg in args)


@pytest.mark.spec003_AC18
def test_a_refusal_carries_gh_reason_and_the_http_status(gh_log: Path) -> None:
    result = GhCli().api("GET", "repos/acme/missing")
    assert not result.ok
    assert result.status == 404
    assert result.error == "Not Found (HTTP 404)"


@pytest.mark.spec003_AC18
def test_a_read_returns_the_parsed_json(gh_log: Path) -> None:
    result = GhCli().api("GET", "repos/acme/shop")
    assert result.ok and result.data == {"default_branch": "main"}


@pytest.mark.spec003_AC20
def test_no_gh_on_path_is_a_refusal_not_a_crash(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    result = GhCli().api("GET", "repos/acme/shop")
    assert not result.ok
    assert result.error == "gh is not installed or not on PATH"
