"""A run record typed by hand can hold a cost that is not a number."""

import pytest

from vidhi.core.markers import Marker
from vidhi.core.ticket_totals import add_up, totals_line


def _record(cost: str) -> Marker:
    """A run record of one minute and two turns with the given cost text."""
    fields: dict[str, int | float | str] = {"duration_s": 60, "turns": 2, "est_usd": cost}
    return Marker(kind="run", project="demo", fields=fields)


@pytest.mark.parametrize("cost", ["abc", "1,50", "$2", "inf", "-inf", "nan", "sNaN", "1e1000000"])
def test_a_cost_that_is_not_a_number_is_named_as_not_known(cost: str) -> None:
    """A cost that cannot be read is left out of the sum, and the line says it is not known."""
    try:
        line = totals_line(add_up([_record(cost), _record("1.25")]))
    except ArithmeticError as error:
        raise AssertionError(f"the totals crashed on the cost {cost!r}: {error!r}") from error

    assert line.startswith("2 runs, ")
    assert "$1.25" in line
    assert line.endswith("(cost not known for 1 run)")
