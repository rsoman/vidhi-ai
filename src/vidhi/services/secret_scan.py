"""`harness-secret-scan`: fail a PR whose added lines hold a value that looks like a secret.

Why a service apart from the masking rules: the scan reads the diff through git, an outside
system, while the patterns and masking stay pure in vidhi.core.secret_scan so anything may use
them.
"""

from pathlib import Path

from vidhi.adapters.git import diff_text, lines
from vidhi.core.secret_scan import SECRET_VALUES, SecretHit


def scan_added_lines(repo: Path, *, base: str, head: str) -> list[SecretHit]:
    """Every line the PR adds (from where it left base, to head) that holds a secret-looking value
    (AC27).

    How: read the diff through vidhi.adapters.git, which resolves both commits first (so a value
    such as "--output=x" is refused) and reads any file name and any line correctly; test each added
    line against the patterns, and keep the file, line and kind only. Removed lines are skipped:
    taking a secret out is the fix, not the problem.
    """
    diff = diff_text(repo, base, head, from_merge_base=True)
    hits: list[SecretHit] = []
    for line in lines(diff):
        if not line.added:
            continue
        for kind, pattern in SECRET_VALUES:
            if pattern.search(line.text):
                hits.append(SecretHit(line.file, line.number, kind))
                break
    return hits
