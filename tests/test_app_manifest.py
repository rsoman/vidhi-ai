"""Creating an App from a filled-in description: the local page, GitHub's answer and the key on
this computer. The browser and GitHub are pretended; the local listener is real."""

import os
import re
import stat
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from vidhi.adapters.app_manifest import CreatedApp, NotCreated, create_app
from vidhi.adapters.app_token import AppKeyRefused, app_info, installation_permissions
from vidhi.adapters.computer import this_computer

PEM = "-----BEGIN RSA PRIVATE KEY-----\nsecret-part\n"
ANSWER = {"id": 7, "slug": "my-app", "pem": PEM, "webhook_secret": "hush", "client_secret": "hush"}


def _github(status: int = 201) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(status, json=ANSWER))


def _browser(
    seen: dict[str, str], *, code: str = "abc123", state: str | None = None
) -> Callable[[str], bool]:
    """A pretend browser: reads the page, then comes back as GitHub would."""

    def visit(url: str) -> None:
        page = httpx.get(url).text
        seen["page"] = page
        real = re.search(r"state=([^\"&]+)", page)
        assert real
        base = url.rsplit("/", 1)[0]
        seen["again"] = str(httpx.get(url).status_code)
        if state is not None:
            seen["wrong"] = str(httpx.get(f"{base}/done?code={code}&state={state}").status_code)
        seen["answer"] = httpx.get(f"{base}/done?code={code}&state={real.group(1)}").text

    def open_page(url: str) -> bool:
        seen["url"] = url
        threading.Thread(target=visit, args=(url,), daemon=True).start()
        return True

    return open_page


def _create(open_page: Callable[[str], bool], **more: Any) -> CreatedApp:
    return create_app({"name": "x"}, "", open_page=open_page, transport=_github(), **more)


@pytest.mark.spec079_AC1
@pytest.mark.parametrize(
    ("organization", "action"),
    [
        ("", "https://github.com/settings/apps/new"),
        ("acme", "https://github.com/organizations/acme/settings/apps/new"),
    ],
)
def test_the_page_sends_the_description_to_the_right_account(
    organization: str, action: str
) -> None:
    seen: dict[str, str] = {}
    made = create_app({"name": "x"}, organization, open_page=_browser(seen), transport=_github())
    assert made.id == 7 and made.slug == "my-app" and made.pem == PEM
    assert seen["url"].startswith("http://127.0.0.1:")
    assert action in seen["page"] and "redirect_url" in seen["page"]


@pytest.mark.spec079_AC3
def test_only_the_id_name_and_key_are_kept_and_the_key_is_never_printed() -> None:
    made = _create(_browser({}))
    assert "secret-part" not in repr(made) and "hush" not in repr(made)
    assert not hasattr(made, "webhook_secret")


@pytest.mark.spec079_AC3
def test_an_answer_with_the_wrong_check_word_is_refused() -> None:
    seen: dict[str, str] = {}
    assert _create(_browser(seen, state="guess")).id == 7
    assert seen["wrong"] == "400"


@pytest.mark.spec079_AC7
def test_no_answer_in_time_means_not_created() -> None:
    with pytest.raises(NotCreated, match="in time"):
        _create(lambda url: True, wait_seconds=0.2)


@pytest.mark.spec079_AC7
def test_a_computer_that_cannot_open_a_browser_stops_at_once() -> None:
    with pytest.raises(NotCreated, match="browser"):
        _create(lambda url: False, wait_seconds=600)


@pytest.mark.spec079_AC7
def test_a_code_github_refuses_means_not_created() -> None:
    with pytest.raises(NotCreated, match="422"):
        create_app({"name": "x"}, "", open_page=_browser({}), transport=_github(422))


@pytest.mark.spec079_AC3
def test_the_key_file_is_private_and_never_overwritten(tmp_path: Path) -> None:
    computer = this_computer(home=tmp_path, system="Linux")
    path = computer.save_key(7, PEM)
    assert path == computer.key_path(7) == tmp_path / ".vidhi" / "agent-app-7.pem"
    assert computer.save_key(7, PEM) == path
    with pytest.raises(OSError, match="already"):
        computer.save_key(7, PEM + "other")
    assert path.read_text("utf-8") == PEM
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


@pytest.fixture
def signed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    monkeypatch.setattr("vidhi.adapters.app_token.app_jwt", lambda *a, **k: "jwt")
    key = tmp_path / "k.pem"
    key.write_text(PEM, "utf-8")
    return {"VIDHI_AGENT_APP_ID": "7", "VIDHI_AGENT_KEY_FILE": str(key)}


@pytest.mark.spec079_AC8
def test_github_says_who_the_key_belongs_to(signed: dict[str, str]) -> None:
    facts = {"id": 7, "slug": "my-app", "owner": {"login": "acme"}}
    found = app_info(
        signed, transport=httpx.MockTransport(lambda r: httpx.Response(200, json=facts))
    )
    assert (found.id, found.slug, found.owner) == (7, "my-app", "acme")
    with pytest.raises(AppKeyRefused):
        app_info(signed, transport=httpx.MockTransport(lambda r: httpx.Response(401, json={})))


@pytest.mark.spec079_AC6
def test_the_installation_says_what_was_accepted(signed: dict[str, str]) -> None:
    accepted = {"id": 1, "permissions": {"issues": "read"}}
    reply = httpx.MockTransport(lambda r: httpx.Response(200, json=accepted))
    assert installation_permissions(signed, "acme/shop", transport=reply) == {"issues": "read"}
    missing = httpx.MockTransport(lambda r: httpx.Response(404, json={}))
    assert installation_permissions(signed, "acme/shop", transport=missing) is None


@pytest.mark.spec079_AC3
def test_the_form_is_served_once_at_an_address_nobody_can_guess() -> None:
    seen: dict[str, str] = {}
    _create(_browser(seen))
    assert len(seen["url"].rsplit("/", 1)[1]) >= 16
    assert seen["again"] == "404"
