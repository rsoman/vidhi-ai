"""Which commit a step's work began at, and whether a check has seen the PR as it is now."""

from vidhi.core.markers import Marker


def looked_at(records: list[Marker], step: str, head: str) -> bool:
    """Whether this step has seen the current code: only a product page may have changed since."""
    finished = [r for r in records if r.fields["outcome"] == "ok"]
    seen = {r.fields.get("head") for r in finished if r.fields["step"] == step}
    if head in seen:
        return True
    # A bug PR's last commit may only change a product page, which needs no second review.
    last = [r for r in finished if r.fields["step"] in ("page-status", "fix", "implement")][-1:]
    return bool(last) and last[0].fields["step"] == "page-status" and last[0].fields["head"] in seen


def work_began_at(records: list[Marker], step: str) -> str | None:
    """The PR's commit when the step's latest work began: its last run, or the first of the
    unfinished runs right before that one."""
    began = None
    for record in reversed([r for r in records if r.fields["step"] == step]):
        if began is not None and record.fields["outcome"] == "ok":
            break
        head = record.fields.get("head")
        # A run that never started names no commit.
        if head and head != "none":
            began = str(head)
    return began
