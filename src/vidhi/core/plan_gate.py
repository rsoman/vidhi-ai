"""The rules of the plan gate."""


def plan_state(comments: object, *, project: str, trusted: object, approvers: object) -> object:
    """The latest plan and its approval."""
    raise NotImplementedError


def review_needed(specs: list[str | None]) -> bool:
    """Whether the owner must approve the plan."""
    raise NotImplementedError


def acs_without_test(spec_text: str, plan_text: str) -> list[int]:
    """The criteria with no planned test."""
    raise NotImplementedError
