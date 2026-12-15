"""Stub for spec 003 (tests first): the files harness-init writes. Built in the next commit."""


class SetupError(Exception):
    """The setup cannot go ahead; the message says why."""


def merge_settings(text: str, version: str) -> tuple[str, list[str]]:
    """Not built yet."""
    raise NotImplementedError
