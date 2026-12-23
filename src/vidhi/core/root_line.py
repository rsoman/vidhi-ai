"""The line of the spec or plan that could have prevented a finding."""

import re
from dataclasses import replace

from vidhi.core.ledger import Finding

# Where each step that has to name a line writes its files.
FOLDERS = {"spec": "specs", "plan": "docs/plans"}


def with_root_line(finding: Finding) -> Finding:
    """The finding with a checked line. When its root step is spec or plan and no line there is
    named, the root step is unknown. A finding about the spec or plan itself already has one."""
    folder = FOLDERS.get(finding.root_step)
    if folder is None:
        return replace(finding, root_line="")
    for line in (finding.root_line, f"{finding.file}:{finding.line_start}"):
        if re.fullmatch(rf"{folder}/\S+\.md:\d+(-\d+)?", line):
            return replace(finding, root_line=line)
    return replace(finding, root_step="unknown", root_line="")
