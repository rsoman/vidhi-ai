"""Signs in as the project's agent GitHub App, so a team run never posts as the owner. The App's
private key is read only here and never logged.
"""

import time
from collections.abc import Mapping
from dataclasses import dataclass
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


class AppNotInstalled(AppTokenError):
    """The App is not installed on the repository."""


class AppKeyRefused(AppTokenError):
    """GitHub does not take the key."""


@dataclass(frozen=True)
class AppInfo:
    """Who an App is: its id, its name in addresses and the account that owns it."""

    id: int
    slug: str
    owner: str


def app_info(
    environ: Mapping[str, str],
    *,
    transport: httpx.BaseTransport | None = None,
    now: float | None = None,
) -> AppInfo:
    """Sign in with the key and ask GitHub which App it is."""
    token = _app_jwt_from(environ, now)
    with _app_client(token, transport) as client:
        app = _call(client, "GET", "/app", "")
    owner = cast(dict[str, Any], app.get("owner") or {})
    return AppInfo(int(app["id"]), str(app["slug"]), str(owner.get("login", "")))


def installation_permissions(
    environ: Mapping[str, str],
    repository: str,
    *,
    transport: httpx.BaseTransport | None = None,
    now: float | None = None,
) -> dict[str, str] | None:
    """What the owner accepted for the App on the repository, or None when it is not there."""
    token = _app_jwt_from(environ, now)
    with _app_client(token, transport) as client:
        try:
            found = _call(client, "GET", f"/repos/{repository}/installation", repository)
        except AppNotInstalled:
            return None
    granted = cast(dict[str, str], found.get("permissions") or {})
    return dict(granted)


def app_jwt(app_id: str, key_pem: str, *, now: float | None = None) -> str:
    """A short-lived sign-in for the App itself, signed with its private key."""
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
    """The token and App name a team run needs, or None when there is nothing to create. The token
    works for this repository only.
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
    """The App's name if it is installed on the repository, or None when no key is set."""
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
    """One call to GitHub as the App. A refusal or network failure gives a plain error."""
    try:
        response = client.request(method, path, json=payload)
    except httpx.HTTPError as error:
        raise AppTokenError(f"Could not reach GitHub for {path}: {type(error).__name__}") from None
    if response.status_code == 404 and path.endswith("/installation"):
        raise AppNotInstalled(
            f"The agent App ({APP_ID_VARIABLE}) is not installed on {repository}: install it there."
        )
    if response.status_code == 401:
        raise AppKeyRefused(f"GitHub refused the App's key ({method} {path}, HTTP 401).")
    if response.status_code >= 400:
        raise AppTokenError(f"GitHub refused {method} {path} with HTTP {response.status_code}.")
    return cast(dict[str, Any], response.json())
