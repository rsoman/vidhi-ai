"""`harness-page-criteria`: tells whether a bug can be tied to a product page criterion.

    harness-page-criteria find <ID> --base <ref>        does the id count for a bug?
    harness-page-criteria next-id <PREFIX> --base <ref> the first id of that prefix no page uses

The base is the default branch, so a criterion added by the bug's own PR is never seen. Exit codes:
0 the answer is yes (or the id was printed), 1 the id does not count, 2 git or the base cannot be
read.
"""

import argparse
import subprocess
from pathlib import Path

from vidhi.cli.output import fail, finish
from vidhi.services import page_criteria


def main() -> None:
    """Console entry point `harness-page-criteria`; see the module text for the arguments."""
    parser = argparse.ArgumentParser(description="Find the product page criterion a bug breaks.")
    parser.add_argument("command", choices=["find", "next-id"])
    parser.add_argument("name", help="the criterion id for find, the id prefix for next-id")
    parser.add_argument("--base", required=True, help="the default branch, or its commit")
    args = parser.parse_args()
    root = Path.cwd()
    try:
        if args.command == "find":
            outcome = page_criteria.find(root, args.base, args.name)
        else:
            outcome = page_criteria.free_id(root, args.base, args.name)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        fail(f"The product pages could not be read from {args.base}: {error}", 2)
    finish(outcome)
