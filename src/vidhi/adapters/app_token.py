"""The agent App's installation token, minted on the owner's machine (ADR 0001 section 6).

A team run posts and pushes as the project's agent GitHub App, never as the owner (spec 001 AC13,
AC26). In Actions the workflow mints the token with actions/create-github-app-token and sets
VIDHI_AGENT_TOKEN. On the owner's machine harness-step mints it here from:
- VIDHI_AGENT_KEY_FILE: the path of the App's private key (.pem), kept outside any repository;
- VIDHI_AGENT_APP_ID: the App's numeric ID.
The key is read only in this module, never logged, never put in an error message, and never
passed to the run (vidhi.adapters.claude_cli.minimal_env leaves both variables out). PyJWT[crypto]
signs the JWT: the standard library cannot sign RS256 (owner's OK 2026-12-07, style section in
docs/system).
"""

import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import httpx
import jwt

KEY_FILE_VARIABLE = "VIDHI_AGENT_KEY_FILE"
APP_ID_VARIABLE = "VIDHI_AGENT_APP_ID"
TOKEN_VARIABLE = "VIDHI_AGENT_TOKEN"  # noqa: S105 (a variable name, not a token)
SLUG_VARIABLE = "VIDHI_AGENT_SLUG"
# GitHub accepts a JWT whose life is at most 10 minutes. iat is set 60 s back so a computer whose
# clock runs a little ahead of GitHub's is not refused; exp is 9 minutes after now, which keeps
# the whole life (exp - iat) at 10 minutes.
CLOCK_DRIFT_S = 60
LIFE_S = 9 * 60


class AppTokenError(Exception):
    """The token could not be minted; the message says what to fix and never holds the key."""


def app_jwt(app_id: str, key_pem: str, *, now: float | None = None) -> str:
    """A JWT that signs in as the App itself (not an installation), signed RS256 with its key.

    How: the claims are iss (the App ID), iat (60 s back) and exp (9 minutes ahead), as GitHub's
    "Generating a JSON Web Token for a GitHub App" asks; PyJWT signs them with the private key.
    """
    issued = int(time.time() if now is None else now)
    claims = {"iss": app_id, "iat": issued - CLOCK_DRIFT_S, "exp": issued + LIFE_S}
    return jwt.encode(claims, key_pem, algorithm="RS256")


def mint_agent_token(
    environ: Mapping[str, str],
    repository: str,
    *,
    transport: httpx.BaseTransport | None = None,
    now: float | None = None,
) -> dict[str, str] | None:
    """The variables a team run needs from the App, or None when there is nothing to mint.

    Returns {"VIDHI_AGENT_TOKEN": <installation token>, "VIDHI_AGENT_SLUG": <App slug>}. None when
    the workflow already set VIDHI_AGENT_TOKEN (Actions) or no key file is set (the run then has no
    GitHub token, as before). transport and now are for tests.

    How:
    1. read the key file; a missing App ID, a missing file or a key PyJWT cannot use raises
       AppTokenError naming the variable, never the key;
    2. sign a JWT (app_jwt) and, with it as the Bearer token, ask GitHub for the project's
       installation (GET /repos/{repository}/installation) and the App's slug (GET /app);
    3. POST /app/installations/{id}/access_tokens for a token limited to this repository, so a
       run cannot reach the App's other installations; GitHub makes it last one hour.
    """
    if environ.get(TOKEN_VARIABLE) or not environ.get(KEY_FILE_VARIABLE):
        return None
    token = _app_jwt_from(environ, now)
    with _app_client(token, transport) as client:
        installation = _call(client, "GET", f"/repos/{repository}/installation", repository)
        app = _call(client, "GET", "/app", repository)
        name = repository.split("/", 1)[1]
        access = _call(
            client,
            "POST",
            f"/app/installations/{installation['id']}/access_tokens",
            repository,
            {"repositories": [name]},
        )
    return {TOKEN_VARIABLE: str(access["token"]), SLUG_VARIABLE: str(app["slug"])}


def installed_app_slug(
    environ: Mapping[str, str],
    repository: str,
    *,
    transport: httpx.BaseTransport | None = None,
    now: float | None = None,
) -> str | None:
    """The slug of the agent App, when it is installed on repository; None when no key is set.

    Used by `harness-doctor --github` (spec 003 AC19): only the App itself can ask GitHub whether
    it is installed on a repository, so the check signs in as the App with the owner's local key,
    exactly as mint_agent_token does, and mints no installation token. A missing installation
    raises AppTokenError naming the repository.
    """
    if not environ.get(KEY_FILE_VARIABLE):
        return None
    token = _app_jwt_from(environ, now)
    with _app_client(token, transport) as client:
        _call(client, "GET", f"/repos/{repository}/installation", repository)
        app = _call(client, "GET", "/app", repository)
    return str(app["slug"])


def _app_jwt_from(environ: Mapping[str, str], now: float | None) -> str:
    """A JWT for the App from the key file and App ID in environ, or AppTokenError naming the
    variable to fix. The error never holds the key: `from None` drops PyJWT's own message."""
    app_id = environ.get(APP_ID_VARIABLE, "")
    if not app_id:
        raise AppTokenError(f"{KEY_FILE_VARIABLE} is set: also set {APP_ID_VARIABLE}.")
    key_path = Path(environ[KEY_FILE_VARIABLE])
    try:
        key_pem = key_path.read_text(encoding="utf-8")
    except OSError as error:
        raise AppTokenError(
            f"Cannot read the App key at {KEY_FILE_VARIABLE} ({key_path}): {error.strerror}"
        ) from None
    try:
        return app_jwt(app_id, key_pem, now=now)
    except (ValueError, TypeError, jwt.PyJWTError):
        raise AppTokenError(
            f"The file at {KEY_FILE_VARIABLE} is not a usable RSA private key."
        ) from None


def _app_client(token: str, transport: httpx.BaseTransport | None) -> httpx.Client:
    """An httpx client for api.github.com that signs in as the App with token (a JWT)."""
    return httpx.Client(
        base_url="https://api.github.com",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        transport=transport,
        timeout=30.0,
    )


def _call(
    client: httpx.Client,
    method: str,
    path: str,
    repository: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One App API call; a refusal or network failure becomes AppTokenError with a plain message.

    A 404 on the installation lookup means the App is not installed on the repository (or the
    App ID belongs to another App), which is the setup mistake worth naming.
    """
    try:
        response = client.request(method, path, json=payload)
    except httpx.HTTPError as error:
        raise AppTokenError(f"Could not reach GitHub for {path}: {type(error).__name__}") from None
    if response.status_code == 404 and path.endswith("/installation"):
        raise AppTokenError(
            f"The agent App ({APP_ID_VARIABLE}) is not installed on {repository}: install it there."
        )
    if response.status_code >= 400:
        raise AppTokenError(f"GitHub refused {method} {path} with HTTP {response.status_code}.")
    return cast(dict[str, Any], response.json())
