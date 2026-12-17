"""`harness-spec-check`: fails when a spec has a format problem, before the owner approves it.

    harness-spec-check --spec specs/NNN-name.md    (by hand, and the product owner before the PR)
    harness-spec-check --base SHA                  (CI: every spec the PR adds or changes)

It reads the arguments, runs the check in vidhi.services.spec_check and prints the result. Exit
codes: 0 passed (or no spec to check), 1 problems found, 2 the arguments, a file or git cannot be
used.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from vidhi.cli.output import fail, keep_printing
from vidhi.services.spec_check import check_pr_specs, check_spec_file


def main() -> None:
    """Console entry point `harness-spec-check`; see the module text for the arguments."""
    parser = argparse.ArgumentParser(description="Find format problems in specs.")
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--spec", help="check this spec file in full")
    which.add_argument("--base", help="check the specs changed since this commit (CI)")
    args = parser.parse_args()
    root = Path.cwd()
    try:
        # One file in full by hand, or every spec the PR changed in CI.
        result = check_spec_file(root, args.spec) if args.spec else check_pr_specs(root, args.base)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        fail(
            f"The spec check could not read what it needs: {error}. "
            "Check the file path or the base commit.",
            2,
        )
    keep_printing()
    print(result.message)
    sys.exit(0 if result.passed else 1)
