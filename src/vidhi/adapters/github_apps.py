"""What the guided setup asks GitHub about agent Apps, and how it creates one."""

from collections.abc import Mapping
from typing import Any, Protocol

from vidhi.adapters.app_manifest import CreatedApp, create_app
from vidhi.adapters.app_token import AppInfo, app_info, installation_permissions
from vidhi.adapters.computer import Computer


class GitHubApps(Protocol):
    """Read an App with its key, read its installation, and create one."""

    def about(self, environ: Mapping[str, str]) -> AppInfo:
        """The App the key in environ belongs to."""
        ...

    def installation(self, environ: Mapping[str, str], repository: str) -> dict[str, str] | None:
        """What the App may do on the repository, or None when it is not installed there."""
        ...

    def create(self, manifest: dict[str, Any], organization: str) -> CreatedApp:
        """Create an App from a filled-in description, with the owner's click."""
        ...


class OwnerApps:
    """The real GitHub, with the browser of this computer."""

    def __init__(self, computer: Computer) -> None:
        """Keep the computer that opens pages."""
        self.computer = computer

    def about(self, environ: Mapping[str, str]) -> AppInfo:
        """Sign in as the App and ask who it is."""
        return app_info(environ)

    def installation(self, environ: Mapping[str, str], repository: str) -> dict[str, str] | None:
        """Sign in as the App and ask about its installation."""
        return installation_permissions(environ, repository)

    def create(self, manifest: dict[str, Any], organization: str) -> CreatedApp:
        """Run GitHub's manifest flow."""
        return create_app(manifest, organization, open_page=self.computer.open_page)
