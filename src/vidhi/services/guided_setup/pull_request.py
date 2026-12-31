"""The step for the setup pull request."""

from collections.abc import Mapping

from vidhi.adapters.git_publish import GitFailed
from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import DONE, Found, Question, State, StepFailed
from vidhi.core.project import ProjectConfigError
from vidhi.services.guided_setup.context import NOT_FOUND, SETTINGS, Context
from vidhi.services.guided_setup.pull_publisher import PullPublisher
from vidhi.services.guided_setup.pulls import open_setup_pull
from vidhi.services.guided_setup.settings_answers import questions, wrong_stack
from vidhi.services.guided_setup.setup_changes import Built, ChangeBuilder
from vidhi.services.setup_files import SetupError


class PullRequestStep:
    """The harness's files on the default branch, brought by a pull request."""

    id = "setup-pull-request"
    title = "setup pull request"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context
        self.builder, self.publisher = ChangeBuilder(context), PullPublisher(context)
        # What was built and shown, which is what the pull request gets.
        self.built: Built | None = None

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when merged, listed while open. Else ask, then show what the pull request
        brings."""
        repository = self.context.repository
        result = self.context.gh.api("GET", f"repos/{repository}/contents/{SETTINGS}")
        if result.ok:
            return DONE
        if result.status != NOT_FOUND:
            return Found(State.OWNER, f"Could not read {repository}: {reason(result)}")
        try:
            pull = open_setup_pull(self.context)
            if pull:
                return Found(State.LEFT, f"Review and merge the setup pull request: {pull.url}.")
            asked = self._ask(answers)
            if asked:
                return asked
            self.built = self.builder.build(answers)
            return Found(State.CAN_DO, self.built.shown())
        except (SetupError, GitFailed, ProjectConfigError, OSError) as error:
            return Found(State.OWNER, str(error))

    def apply(self, answers: Mapping[str, str]) -> str:
        """Push the changes that were shown and open the pull request."""
        if self.built is None:
            raise StepFailed("The changes have to be shown first. Nothing was pushed.")
        return self.publisher.publish(self.built)

    def _ask(self, answers: Mapping[str, str]) -> Found | None:
        """The questions for the settings, until each has a usable answer."""
        wanted = questions(self.context)
        image = Question("image", "Test image (an official image, or none)", self._image(answers))
        wanted = (*wanted, image)
        wrong = wrong_stack(self.context, answers)
        if not wrong and all(question.key in answers for question in wanted):
            return None
        text = f"Setup adds the harness's files in a pull request.\n{wrong}".rstrip()
        return Found(State.ASK, text, wanted)

    def _image(self, answers: Mapping[str, str]) -> str:
        """The image to suggest for the chosen or found stack."""
        node = "typescript-react" in answers.get("stack", "")
        return "node:24" if node else "python:3.13"
