"""The agent App's token on the owner's machine (ADR 0001 section 6, spec 001 AC26; port 6 row 8).

harness-step signs a short JWT with the App's private key, finds the project's installation and
swaps the JWT for a one-hour installation token, which the team run gets as GH_TOKEN. In Actions
the workflow mints the token instead, so nothing is minted when VIDHI_AGENT_TOKEN is already set.
A throwaway RSA key is made per test run; GitHub is a mock transport.
"""

import json
from pathlib import Path

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from vidhi.adapters import app_token as apptoken

NOW = 1_800_000_000


@pytest.fixture(scope="module")
def key_pem() -> str:
    """A fresh 2048-bit RSA private key in PEM form, as GitHub hands out an App key."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode()


@pytest.fixture
def key_file(tmp_path: Path, key_pem: str) -> Path:
    """The key saved outside any repository, as VIDHI_AGENT_KEY_FILE points to it."""
    path = tmp_path / "agent.pem"
    path.write_text(key_pem, encoding="utf-8")
    return path


def _github(seen: list[httpx.Request], *, installation: int = 200) -> httpx.MockTransport:
    """A fake GitHub for the three calls: installation, App, access token. Notes each request."""

    def handler(request: httpx.Request) -> httpx.Response:
        """Answer like GitHub's REST API for the App endpoints."""
        seen.append(request)
        path = request.url.path
        if path == "/repos/acme/example/installation":
            return httpx.Response(installation, json={"id": 42})
        if path == "/app":
            return httpx.Response(200, json={"slug": "acme-team"})
        if path == "/app/installations/42/access_tokens":
            return httpx.Response(201, json={"token": "ghs_minted"})
        return httpx.Response(404, json={})

    return httpx.MockTransport(handler)


def test_the_jwt_is_rs256_with_the_app_id_and_a_short_life(key_pem: str) -> None:
    """iss is the App ID, iat 60 s back (clock drift), exp at most 10 minutes from iat."""
    token = apptoken.app_jwt("12345", key_pem, now=NOW)
    private = serialization.load_pem_private_key(key_pem.encode(), password=None)
    assert isinstance(private, rsa.RSAPrivateKey)
    # The signature is checked; the times are not, since NOW is a fixed moment, not the clock.
    claims = jwt.decode(
        token,
        private.public_key(),
        algorithms=["RS256"],
        options={"verify_exp": False, "verify_iat": False, "verify_nbf": False},
    )
    assert claims["iss"] == "12345"
    assert claims["iat"] == NOW - 60
    assert 0 < claims["exp"] - claims["iat"] <= 600


@pytest.mark.spec001_AC26
def test_the_token_is_minted_from_the_key_file(key_file: Path) -> None:
    """With a key file and App ID, the agent gets an installation token and the App's slug."""
    seen: list[httpx.Request] = []
    env = {"VIDHI_AGENT_KEY_FILE": str(key_file), "VIDHI_AGENT_APP_ID": "12345"}
    minted = apptoken.mint_agent_token(env, "acme/example", transport=_github(seen), now=NOW)
    assert minted == {"VIDHI_AGENT_TOKEN": "ghs_minted", "VIDHI_AGENT_SLUG": "acme-team"}
    assert [(r.method, r.url.path) for r in seen] == [
        ("GET", "/repos/acme/example/installation"),
        ("GET", "/app"),
        ("POST", "/app/installations/42/access_tokens"),
    ]
    # Every call signs in with the JWT, never with anything else.
    assert all(r.headers["Authorization"].startswith("Bearer ey") for r in seen)


def test_the_token_is_limited_to_the_project_repository(key_file: Path) -> None:
    """The installation token is asked for this repository only, not the App's other installs."""
    seen: list[httpx.Request] = []
    env = {"VIDHI_AGENT_KEY_FILE": str(key_file), "VIDHI_AGENT_APP_ID": "12345"}
    apptoken.mint_agent_token(env, "acme/example", transport=_github(seen), now=NOW)
    body = json.loads(seen[-1].content)
    assert body == {"repositories": ["example"]}


def test_nothing_is_minted_when_the_workflow_already_did(key_file: Path) -> None:
    """In Actions VIDHI_AGENT_TOKEN is set by create-github-app-token: no key is read."""
    env = {"VIDHI_AGENT_TOKEN": "ghs_from_actions", "VIDHI_AGENT_KEY_FILE": str(key_file)}
    assert apptoken.mint_agent_token(env, "acme/example", transport=_github([])) is None


def test_nothing_is_minted_without_a_key_file() -> None:
    """No key file: the run has no GitHub token, as before port 6."""
    assert apptoken.mint_agent_token({}, "acme/example", transport=_github([])) is None


def test_a_key_file_without_an_app_id_says_what_to_set(key_file: Path) -> None:
    """The error names the missing variable."""
    with pytest.raises(apptoken.AppTokenError, match="VIDHI_AGENT_APP_ID"):
        apptoken.mint_agent_token({"VIDHI_AGENT_KEY_FILE": str(key_file)}, "acme/example")


def test_a_missing_key_file_is_named_without_its_contents(tmp_path: Path) -> None:
    """A wrong path is reported as a path, so the owner can fix the variable."""
    env = {"VIDHI_AGENT_KEY_FILE": str(tmp_path / "nope.pem"), "VIDHI_AGENT_APP_ID": "1"}
    with pytest.raises(apptoken.AppTokenError, match="VIDHI_AGENT_KEY_FILE"):
        apptoken.mint_agent_token(env, "acme/example")


def test_a_broken_key_never_shows_in_the_error(tmp_path: Path) -> None:
    """A file that is not a key fails with a plain message that holds none of the file."""
    path = tmp_path / "broken.pem"
    path.write_text("-----BEGIN RSA PRIVATE KEY-----\nSECRETSTUFF\n", encoding="utf-8")
    env = {"VIDHI_AGENT_KEY_FILE": str(path), "VIDHI_AGENT_APP_ID": "1"}
    with pytest.raises(apptoken.AppTokenError) as error:
        apptoken.mint_agent_token(env, "acme/example", transport=_github([]))
    assert "SECRETSTUFF" not in str(error.value)


def test_an_app_not_installed_on_the_repository_is_named(key_file: Path) -> None:
    """GitHub's 404 on the installation lookup becomes a message about installing the App."""
    env = {"VIDHI_AGENT_KEY_FILE": str(key_file), "VIDHI_AGENT_APP_ID": "12345"}
    with pytest.raises(apptoken.AppTokenError, match="not installed on acme/example"):
        apptoken.mint_agent_token(
            env, "acme/example", transport=_github([], installation=404), now=NOW
        )


@pytest.mark.spec001_AC26
def test_harness_step_hands_the_minted_token_to_the_team_run(
    key_file: Path, example_repo: Path
) -> None:
    """harness-step adds the minted token and slug to the environment it builds the run from."""
    from vidhi.core.project import load_project
    from vidhi.services.run_step import with_agent_token

    env = {"VIDHI_AGENT_KEY_FILE": str(key_file), "VIDHI_AGENT_APP_ID": "12345", "PATH": "/bin"}
    out = with_agent_token(env, load_project(example_repo), transport=_github([]), now=NOW)
    assert out["VIDHI_AGENT_TOKEN"] == "ghs_minted"  # noqa: S105 (the fake GitHub's token)
    assert out["VIDHI_AGENT_SLUG"] == "acme-team"
    assert out["PATH"] == "/bin"


def test_a_slug_the_owner_set_is_kept(key_file: Path, example_repo: Path) -> None:
    """An explicit VIDHI_AGENT_SLUG wins over the one GitHub reports (the owner's choice)."""
    from vidhi.core.project import load_project
    from vidhi.services.run_step import with_agent_token

    env = {
        "VIDHI_AGENT_KEY_FILE": str(key_file),
        "VIDHI_AGENT_APP_ID": "12345",
        "VIDHI_AGENT_SLUG": "owner-set",
    }
    out = with_agent_token(env, load_project(example_repo), transport=_github([]), now=NOW)
    assert out["VIDHI_AGENT_SLUG"] == "owner-set"


@pytest.mark.spec003_AC19
def test_the_installed_app_slug_signs_in_as_the_app_and_mints_no_token(key_file: Path) -> None:
    """harness-doctor --github asks GitHub whether the App is installed, and nothing more."""
    seen: list[httpx.Request] = []
    environ = {"VIDHI_AGENT_KEY_FILE": str(key_file), "VIDHI_AGENT_APP_ID": "123"}
    slug = apptoken.installed_app_slug(environ, "acme/example", transport=_github(seen), now=NOW)
    assert slug == "acme-team"
    assert [request.url.path for request in seen] == ["/repos/acme/example/installation", "/app"]


@pytest.mark.spec003_AC20
def test_the_installed_app_slug_is_none_without_a_key_and_an_error_when_not_installed(
    key_file: Path,
) -> None:
    assert apptoken.installed_app_slug({}, "acme/example") is None
    environ = {"VIDHI_AGENT_KEY_FILE": str(key_file), "VIDHI_AGENT_APP_ID": "123"}
    with pytest.raises(apptoken.AppTokenError, match="not installed on acme/example"):
        apptoken.installed_app_slug(
            environ, "acme/example", transport=_github([], installation=404), now=NOW
        )
