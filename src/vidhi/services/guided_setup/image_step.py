"""The step for the test image: the project's tests run in it."""

import tempfile
from collections.abc import Mapping
from pathlib import Path

from vidhi.core.guided_setup import DONE, Found, Question, State, StepFailed
from vidhi.core.images import suggested_image
from vidhi.core.project import SETTINGS_FILE, Project
from vidhi.services.guided_setup.context import Context
from vidhi.services.images import missing_images
from vidhi.services.setup_files import has_node_project

LATER = "Name a test image: run `harness-init` to add it."


class ImageStep:
    """The test images, install commands and package sites in the settings."""

    id = "image"
    title = "test image"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context
        # The settings as they were last shown, which is what gets written.
        self.shown = ""

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when every kind of test has an image. Else ask, then show the new settings."""
        project = self.context.project()
        if project is None or not missing_images(self.context.root, project):
            return DONE
        image = answers.get("image", "").strip()
        if not image:
            return self._ask(project)
        if image.lower() == "none":
            return Found(State.LEFT, LATER)
        old = (self.context.root / SETTINGS_FILE).read_text(encoding="utf-8")
        new, said = self._preview(image)
        if new == old:
            return Found(State.LEFT, f"{said}{LATER}")
        self.shown = new
        return Found(State.CAN_DO, f"{said}{SETTINGS_FILE.as_posix()} becomes:\n{new}")

    def apply(self, answers: Mapping[str, str]) -> str:
        """Write the settings that were shown."""
        try:
            (self.context.root / SETTINGS_FILE).write_text(self.shown, encoding="utf-8", newline="")
        except OSError as error:
            raise StepFailed(f"Could not write the settings: {error}") from error
        return "Wrote the test image."

    def _ask(self, project: Project) -> Found:
        """Ask for the image, suggesting one for the project's language."""
        question = Question(
            "image",
            "Test image (an official image, or none)",
            suggested_image(project.stack, project.runners),
        )
        return Found(State.ASK, "The project's tests run in a container image.", (question,))

    def _preview(self, image: str) -> tuple[str, str]:
        """The settings with the image written in, tried on a copy, and what was said."""
        root = self.context.root
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)
            (copy / SETTINGS_FILE).parent.mkdir(parents=True)
            (copy / SETTINGS_FILE).write_bytes((root / SETTINGS_FILE).read_bytes())
            # Only whether there is a JavaScript project matters for what gets written.
            if has_node_project(root):
                (copy / "package.json").write_text("{}", encoding="utf-8")
            said = self.context.images(copy, image)
            new = (copy / SETTINGS_FILE).read_text(encoding="utf-8")
        # What was said about writing the copy is left out; problems are kept.
        kept = [line for line in said.splitlines() if not line.startswith("Set ")]
        return new, "".join(f"{line}\n" for line in kept)
