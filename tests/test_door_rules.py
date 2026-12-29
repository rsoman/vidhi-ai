"""The only way out of the container lets through listed websites."""

import pytest

from vidhi.core.door_rules import plain_refusal, site_refusal

ALLOWED = ("pypi.org", "Files.PythonHosted.org")


@pytest.mark.parametrize(
    "target", ["pypi.org:443", "PYPI.org:443", "pypi.org.:443", "files.pythonhosted.org:443"]
)
def test_a_listed_website_is_let_through(target: str) -> None:
    """A website on the list can be reached, however its name is written."""
    assert site_refusal(target, ALLOWED) == ""


@pytest.mark.parametrize(
    "target",
    ["example.com:443", "evil-pypi.org:443", "pypi.org.example.com:443", "files.pypi.org:443"],
)
def test_another_website_is_refused_and_named(target: str) -> None:
    """A website that is not on the list is refused, and the message says how to add it."""
    host = target.rsplit(":", 1)[0]
    assert site_refusal(target, ALLOWED) == (
        f"Refused website: {host}. If the step needs it, add it to the allowed websites "
        "in the project settings."
    )


@pytest.mark.parametrize(
    "target",
    [
        "pypi.org:22",
        "pypi.org",
        "pypi.org:443:80",
        "user@pypi.org:443",
        "pypi.org/..:443",
        "93.184.216.34:443",
        "[::1]:443",
        "",
    ],
)
def test_only_the_secure_web_port_of_a_named_website(target: str) -> None:
    """Another port, a bare number address or a strange name is refused, listed or not."""
    assert site_refusal(target, (*ALLOWED, "93.184.216.34", "::1", "")) != ""


def test_no_list_means_no_website() -> None:
    """A project without a list reaches no website."""
    assert site_refusal("pypi.org:443", ()) != ""


@pytest.mark.parametrize("target", ["api.anthropic.com:443", "API.Anthropic.com.:443"])
def test_the_claude_service_is_never_opened_as_a_website(target: str) -> None:
    """Listing it would let calls go past every rule about them."""
    assert site_refusal(target, ("api.anthropic.com",)) != ""


HOSTILE = "\ud800\n<!-- x --> @owner `![i](x) fixes #12 " + "a" * 5000


@pytest.mark.parametrize(
    "reason",
    [
        site_refusal(f"{HOSTILE}:443", ()),
        plain_refusal(f"http://{HOSTILE}/", ()),
    ],
)
def test_a_reason_holds_only_short_plain_text(reason: str) -> None:
    """What came from the container cannot add lines, mentions or hidden text to a record."""
    assert 0 < len(reason) < 300
    assert all(" " <= letter <= "~" for letter in reason)
    assert not set("<>@`[]()!#*|~") & set(reason)


def test_an_unsecured_website_request_names_the_website() -> None:
    """A plain request to an unlisted website says how to add it."""
    assert plain_refusal("http://Example.com/a?b", ALLOWED) == site_refusal(
        "example.com:443", ALLOWED
    )


def test_an_unsecured_request_to_a_listed_website_says_why() -> None:
    """The list allows only secure addresses, and the reason says so."""
    assert plain_refusal("http://pypi.org/x", ALLOWED) == (
        "Refused website: pypi.org over plain http. Only https addresses are allowed."
    )
