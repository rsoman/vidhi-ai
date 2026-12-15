"""`harness-doctor [--github]`: checks one vidhi version everywhere, the rules, and optionally the
project's GitHub settings.

It reads the arguments, builds the real gh runner and App check, runs vidhi.services.doctor and
prints what it found.
"""

import argparse
from collections.abc import Callable
from pathlib import Path

from vidhi.adapters.github_cli import Gh, GhCli
from vidhi.cli.output import finish
from vidhi.config.env import generic_dir
from vidhi.config.wiring import local_app_slug
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.run_record import vidhi_version
from vidhi.services.doctor import diagnose


def main() -> None:
    """Console entry point `harness-doctor [--github]`, run in the project's root (its CI or by
    hand). --github needs the owner's gh, signed in, and is meant for the owner's machine."""
    parser = argparse.ArgumentParser(prog="harness-doctor")
    parser.add_argument("--github", action="store_true", help="also check the GitHub settings")
    args = parser.parse_args()
    root = Path.cwd()
    github: Gh | None = GhCli() if args.github else None
    app: Callable[[], str] | None = None
    if args.github:
        try:
            app = local_app_slug(load_project(root).repository)
        except ProjectConfigError:
            app = None
    finish(
        diagnose(
            root,
            generic_dir=generic_dir(),
            running_version=vidhi_version(),
            github=github,
            app_slug=app,
        )
    )
