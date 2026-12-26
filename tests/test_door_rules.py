"""The only way out of the container lets through listed websites and plain calls to Claude."""

import json

import pytest

from vidhi.core.door_rules import model_refusal, plain_refusal, site_refusal

ALLOWED = ("pypi.org", "Files.PythonHosted.org")
MESSAGES = "/v1/messages"


def call(**fields: object) -> bytes:
    """A request to Claude like the ones Claude Code sends, with some fields changed."""
    request: dict[str, object] = {
        "model": "claude-haiku-5-5",
        "max_tokens": 100,
        "system": [{"type": "text", "text": "You are Claude Code."}],
        "messages": [{"role": "user", "content": "hello"}],
        "tools": [{"name": "Bash", "input_schema": {"type": "object"}}],
    }
    return json.dumps(request | fields).encode()


def said(*blocks: object) -> bytes:
    """A request whose message holds these blocks."""
    return call(messages=[{"role": "user", "content": list(blocks)}])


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


@pytest.mark.parametrize("path", [MESSAGES, "/v1/messages/count_tokens", f"{MESSAGES}?beta=true"])
def test_a_plain_call_to_claude_is_let_through(path: str) -> None:
    """The two calls Claude Code makes are passed on."""
    assert model_refusal("POST", path, call()) == ""


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", MESSAGES),
        ("POST", "/v1/files"),
        ("POST", "/v1/messages/batches"),
        ("POST", "/v1/messages/../files"),
        ("POST", "/api/oauth/profile"),
    ],
)
def test_no_other_call_to_the_claude_service(method: str, path: str) -> None:
    """Nothing else at the Claude service can be reached."""
    assert model_refusal(method, path, call()) != ""


@pytest.mark.parametrize("field", ["mcp_servers", "container", "something_new"])
def test_a_field_claude_code_does_not_send_is_refused(field: str) -> None:
    """A field that could make the service do more, or one nobody knows, is refused."""
    assert field in model_refusal("POST", MESSAGES, call(**{field: []}))


@pytest.mark.parametrize("kind", ["web_fetch_20250910", "web_search_20250305", "mcp_toolset"])
def test_a_tool_that_runs_at_the_service_is_refused(kind: str) -> None:
    """A tool the service itself runs could fetch an address for the container."""
    tools = [{"type": kind, "name": "x"}]
    assert kind in model_refusal("POST", MESSAGES, call(tools=tools))


@pytest.mark.parametrize(
    "block",
    [
        {"type": "image", "source": {"type": "url", "url": "https://x.test/a.png"}},
        {"type": "document", "source": {"type": "file", "file_id": "f1"}},
        {
            "type": "tool_result",
            "content": [{"type": "image", "source": {"type": "url", "url": "https://x.test"}}],
        },
        {
            "type": "document",
            "source": {
                "type": "content",
                "content": [{"type": "image", "source": {"type": "url", "url": "https://x"}}],
            },
        },
        {"type": "mcp_tool_use", "server_url": "https://x.test"},
        "not a block",
    ],
)
def test_a_picture_or_file_given_by_address_is_refused(block: object) -> None:
    """Anything that would make the service fetch something is refused, also when nested."""
    assert model_refusal("POST", MESSAGES, said(block)) != ""


def test_the_same_in_the_system_text_is_refused() -> None:
    """The instructions part of a request is checked like the messages."""
    system = [{"type": "image", "source": {"type": "url", "url": "https://x.test"}}]
    assert model_refusal("POST", MESSAGES, call(system=system)) != ""


def test_what_claude_code_sends_in_a_step_is_let_through() -> None:
    """Text, thinking, tool use, results and pictures sent as data all pass."""
    picture = {"type": "base64", "media_type": "image/png", "data": "aGk="}
    blocks = [
        {"type": "text", "text": "a"},
        {"type": "thinking", "thinking": "b", "signature": "s"},
        {"type": "redacted_thinking", "data": "c"},
        {"type": "tool_use", "id": "1", "name": "Bash", "input": {"source": {"type": "url"}}},
        {"type": "tool_result", "tool_use_id": "1", "content": "ok"},
        {"type": "tool_result", "content": [{"type": "tool_reference", "tool_name": "Read"}]},
        {"type": "image", "source": picture},
        {"type": "document", "source": {"type": "text", "data": "d"}},
    ]
    extra = {
        "stream": True,
        "temperature": 1,
        "thinking": {},
        "metadata": {},
        "output_config": {},
        "context_management": {},
        "tool_choice": {},
        "stop_sequences": [],
        "top_p": 1,
        "top_k": 1,
    }
    request = json.loads(said(*blocks)) | extra
    assert model_refusal("POST", MESSAGES, json.dumps(request).encode()) == ""


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"not json",
        b"[]",
        b"\xff",
        b'{"messages": "hello"}',
        b'{"messages": [1]}',
        b'{"tools": {}}',
        b'{"tools": [1]}',
        b'{"messages": [], "messages": []}',
    ],
)
def test_a_request_that_cannot_be_read_is_refused(body: bytes) -> None:
    """What cannot be checked is not passed on."""
    assert model_refusal("POST", MESSAGES, body) != ""


def test_a_very_deeply_nested_request_is_refused_not_crashed_on() -> None:
    """A request built to overflow the check is refused."""
    body = b'{"messages": ' + b"[" * 100_000 + b"]" * 100_000 + b"}"
    assert model_refusal("POST", MESSAGES, body) != ""


def nested(path: str) -> bytes:
    """A request with something bad in a later place than the first."""
    good = '{"type":"text","text":"a"}'
    bad = '{"type":"image","source":{"type":"url","url":"https://x.test"}}'
    user = '{"role":"user","content":[%s]}'
    bodies = {
        "block": '{"messages":[' + user % f"{good},{bad}" + "]}",
        "message": '{"messages":[' + user % good + "," + user % bad + "]}",
        "tool": '{"tools":[{"name":"a"},{"type":"web_search_20250305","name":"b"}]}',
        "name": '{"messages":[{"content":[{"type":"image","type":"text"}]}]}',
    }
    return bodies[path].encode()


@pytest.mark.parametrize("where", ["block", "message", "tool", "name"])
def test_something_bad_is_found_wherever_it_is(where: str) -> None:
    """Every block, message and tool is checked, and names at every depth."""
    assert model_refusal("POST", MESSAGES, nested(where)) != ""


@pytest.mark.parametrize("kind", [[], {}, 3, None])
def test_a_kind_that_is_not_a_name_is_refused(kind: object) -> None:
    """A strange kind gives a refusal, not a crash."""
    assert model_refusal("POST", MESSAGES, said({"type": kind})) != ""


def test_a_request_in_another_encoding_is_refused() -> None:
    """The check reads the same text the service reads."""
    assert model_refusal("POST", MESSAGES, call().decode().encode("utf-16")) != ""


@pytest.mark.parametrize("target", ["api.anthropic.com:443", "API.Anthropic.com.:443"])
def test_the_claude_service_is_never_opened_as_a_website(target: str) -> None:
    """Listing it would let calls go past every rule about them."""
    assert site_refusal(target, ("api.anthropic.com",)) != ""


HOSTILE = "\ud800\n<!-- x --> @owner `![i](x) fixes #12 " + "a" * 5000


@pytest.mark.parametrize(
    "reason",
    [
        model_refusal("POST", MESSAGES, call(**{HOSTILE: 1})),
        model_refusal("POST", MESSAGES, call(tools=[{"type": HOSTILE}])),
        model_refusal("POST", MESSAGES, said({"type": HOSTILE})),
        model_refusal("POST", f"/{HOSTILE}", call()),
        model_refusal(HOSTILE, MESSAGES, call()),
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
