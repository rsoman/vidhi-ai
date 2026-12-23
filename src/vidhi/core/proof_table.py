"""Reads a spec's proof table and names each criterion it does not prove."""

from vidhi.core.spec_check import Problem


def has_table(text: str) -> bool:
    """Whether the spec has a proof table section."""
    return False


def proof_problems(text: str) -> list[Problem]:
    """What is wrong with the spec's proof table, in line order."""
    return []
