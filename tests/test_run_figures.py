"""Edge values for the figures a run record shows."""

import pytest

from vidhi.core.run_figures import run_figures


@pytest.mark.parametrize(
    ("duration_s", "turns", "cost_usd", "expected"),
    [
        (0, None, None, ""),
        (-5, -1, -0.1, ""),
        (1, 1, 0.009999, "1 s, 1 turn, estimated cost less than $0.01"),
        (90000, 2, 0.0149, "25 h 0 min 0 s, 2 turns, estimated cost $0.01"),
        (61, 0, 1234.5, "1 min 1 s, estimated cost $1234.50"),
    ],
)
def test_edge_values_are_written_or_left_out(
    duration_s: int, turns: int | None, cost_usd: float | None, expected: str
) -> None:
    """A figure below one is left out, and large or tiny values still read clearly."""
    assert run_figures(duration_s=duration_s, turns=turns, cost_usd=cost_usd) == expected
