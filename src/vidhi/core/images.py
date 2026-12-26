"""Names of container images: reading them, suggesting one, and the words said about them."""

from dataclasses import dataclass

from vidhi.core.project import Project, Runner

# An image built longer ago than this is worth replacing.
OLD_AFTER_DAYS = 60
DOCKER_HUB = "registry-1.docker.io"
# What setup suggests, by the tools the project's tests use.
BROWSER_IMAGE = "mcr.microsoft.com/playwright:v1.66.1-noble"
NODE_IMAGE = "node:24"
PYTHON_IMAGE = "python:3.13"

NO_DIGEST_FOUND = (
    "The digest of {name} could not be looked up, so no image was written. The health check will "
    "fail until you run this command again with a connection."
)
UNSET = "No test image with a digest is set for {prefix}. Run the setup command (harness-init)."
NEWER = (
    "Warning: the test image {name} was built {days} days ago. Run the setup command "
    "(harness-init) to update it."
)
NO_NEWER = (
    "Warning: the test image {name} was built {days} days ago and has no newer build. Choose a "
    "newer version."
)
NOT_CHECKED = "The age of the test image {name} was not checked."


@dataclass(frozen=True)
class ImageName:
    """The parts of an image name such as node:24@sha256:..."""

    registry: str
    repository: str
    tag: str
    digest: str
    # The name as written, without the digest.
    shown: str


def parse_image(name: str) -> ImageName:
    """Split an image name into its registry, repository, tag and digest."""
    shown, _, digest = name.partition("@")
    first, slash, rest = shown.partition("/")
    if slash and ("." in first or ":" in first or first == "localhost"):
        registry, path = first, rest
        if registry in ("docker.io", "index.docker.io"):
            registry = DOCKER_HUB
    else:
        registry, path = DOCKER_HUB, shown
    repository, colon, tag = path.partition(":")
    if registry == DOCKER_HUB and "/" not in repository:
        repository = f"library/{repository}"
    return ImageName(registry, repository, tag if colon else "", digest, shown)


def suggested_image(stack: tuple[str, ...], runners: tuple[Runner, ...]) -> str:
    """The official image that fits the tools the tests use."""
    words = " ".join(word for runner in runners for word in runner.command)
    if "playwright" in words:
        return BROWSER_IMAGE
    node = any(tool in words.split() for tool in ("npm", "npx", "pnpm", "yarn", "node"))
    # The stack speaks only when there is no command to go by.
    if node or (not words and "typescript-react" in stack):
        return NODE_IMAGE
    return PYTHON_IMAGE


def images_by_runner(project: Project) -> list[tuple[str, str]]:
    """Each kind of test with the image its tests run in, which may be empty."""
    return [(runner.prefix, runner.image or project.test_image) for runner in project.runners]
