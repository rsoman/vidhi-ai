"""Asks an image registry for the digest of an image and the day it was built."""

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from vidhi.core.images import ImageName

# The kinds of answer a registry may give for a tag: a list of builds, or one build.
ACCEPTED = ", ".join(
    (
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    )
)
# The parts of a registry's request to sign in, such as realm="https://...".
CHALLENGE = re.compile(r'(\w+)="([^"]*)"')
SECONDS = 15
# An image dated before this was built with no real date in it.
EARLIEST_YEAR = 2000
# What asking a registry can end in, also when its answer is not what a registry should send.
FAILURES = (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError, AttributeError)


class RegistryError(Exception):
    """The registry could not be asked, or did not know the image."""


@dataclass(frozen=True)
class Build:
    """One build of an image: its digest, and when it was built if the registry says."""

    digest: str
    created: datetime | None


def look_up(
    image: ImageName, *, digest: str = "", transport: httpx.BaseTransport | None = None
) -> Build:
    """The build the image's tag points to now, or the build with the digest given."""
    base = f"https://{image.registry}/v2/{image.repository}"
    with httpx.Client(transport=transport, follow_redirects=True, timeout=SECONDS) as client:
        try:
            answer = _get(client, f"{base}/manifests/{digest or image.tag or 'latest'}")
            found = answer.headers.get("docker-content-digest") or (
                "sha256:" + hashlib.sha256(answer.content).hexdigest()
            )
        except FAILURES as error:
            raise RegistryError(str(error)) from error
        return Build(found, _created(client, base, answer))


def _get(client: httpx.Client, url: str) -> httpx.Response:
    """One request, signing in without a name first when the registry asks for that."""
    headers = {"Accept": ACCEPTED}
    answer = client.get(url, headers=headers)
    challenge = answer.headers.get("www-authenticate", "")
    if answer.status_code == 401 and challenge.lower().startswith("bearer "):
        parts = dict(CHALLENGE.findall(challenge))
        realm = parts.pop("realm", "")
        if not realm.startswith("https://"):
            raise ValueError("The registry asks to sign in somewhere that is not secure.")
        token = client.get(realm, params=parts).raise_for_status().json()
        client.headers["Authorization"] = f"Bearer {token.get('token') or token['access_token']}"
        answer = client.get(url, headers=headers)
    return answer.raise_for_status()


def _created(client: httpx.Client, base: str, answer: httpx.Response) -> datetime | None:
    """When the build for 64-bit Linux was made, or None when that cannot be read."""
    try:
        manifest: Any = answer.json()
        if "manifests" in manifest:
            linux = next(
                entry["digest"]
                for entry in manifest["manifests"]
                if entry["platform"]["os"] == "linux"
                and entry["platform"]["architecture"] == "amd64"
            )
            manifest = _get(client, f"{base}/manifests/{linux}").json()
        config = _get(client, f"{base}/blobs/{manifest['config']['digest']}").json()
        created = datetime.fromisoformat(config["created"])
    except (*FAILURES, StopIteration):
        return None
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    return created if created.year >= EARLIEST_YEAR else None
