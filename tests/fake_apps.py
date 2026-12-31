"""A pretend of what the guided setup asks GitHub about agent Apps."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from vidhi.adapters.app_manifest import CreatedApp, NotCreated
from vidhi.adapters.app_token import AppInfo, AppKeyRefused
from vidhi.core.agent_app import PERMISSIONS

PEM = "-----BEGIN RSA PRIVATE KEY-----\nmade-by-github\n"


class FakeApps:
    """One agent App a test chooses: whether it is installed, what it may do and whether GitHub
    takes its key. It records what was asked to be created."""

    def __init__(self, owner: str = "acme") -> None:
        self.owner = owner
        self.slug = "team-app"
        self.installed = True
        self.permissions = dict(PERMISSIONS)
        self.refused: set[str] = set()
        self.failure = ""
        # A word in the key file that GitHub no longer takes.
        self.refused_keys: set[str] = set()
        self.created: list[tuple[dict[str, Any], str]] = []

    def about(self, environ: Mapping[str, str]) -> AppInfo:
        app_id = environ["VIDHI_AGENT_APP_ID"]
        key = Path(environ["VIDHI_AGENT_KEY_FILE"])
        text = key.read_text("utf-8")
        old = any(word in text for word in self.refused_keys)
        if app_id in self.refused or old or "PRIVATE KEY" not in text:
            raise AppKeyRefused("GitHub refused the key.")
        return AppInfo(int(app_id), self.slug, self.owner)

    def installation(self, environ: Mapping[str, str], repository: str) -> dict[str, str] | None:
        return dict(self.permissions) if self.installed else None

    def create(self, manifest: dict[str, Any], organization: str) -> CreatedApp:
        self.created.append((manifest, organization))
        if self.failure:
            raise NotCreated(self.failure)
        return CreatedApp(777, self.slug, PEM)
