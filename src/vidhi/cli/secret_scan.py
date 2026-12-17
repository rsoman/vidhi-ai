"""`harness-secret-scan`: fails a PR whose added lines look like they hold a secret.

It only reads the arguments, calls the scan and prints each hit; the scan itself is
vidhi.services.secret_scan."""

import argparse
import subprocess
import sys
from pathlib import Path

from vidhi.cli.output import keep_printing
from vidhi.services.secret_scan import scan_added_lines


def main() -> None:
    """Console entry point `harness-secret-scan --base SHA [--head SHA]`, run by test-guard.yml.

    Exit codes: 0 nothing found, 1 secret-looking values added (each printed as file:line and
    kind, never the value), 2 a commit could not be resolved.
    """
    parser = argparse.ArgumentParser(description="Fail if a PR adds a secret.")
    parser.add_argument("--base", required=True, help="the PR's base commit")
    parser.add_argument("--head", default="HEAD")
    args = parser.parse_args()
    keep_printing()
    try:
        hits = scan_added_lines(Path.cwd(), base=args.base, head=args.head)
    except (ValueError, subprocess.CalledProcessError) as error:
        print(f"Secret scan could not read the diff: {error}", file=sys.stderr)
        sys.exit(2)
    for hit in hits:
        print(f"{hit.file}:{hit.line}: looks like a {hit.kind}; remove it and rotate it")
    if hits:
        sys.exit(1)
    print("No secret-looking values added.")
