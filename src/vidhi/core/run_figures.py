"""The time, turns and estimated cost of a run, in words for people."""


def run_figures(*, duration_s: int, turns: int | None, cost_usd: float | None) -> str:
    """The figures as one phrase, leaving out any that is zero or not known."""
    figures: list[str] = []
    if duration_s > 0:
        figures.append(_time(duration_s))
    if turns is not None and turns > 0:
        figures.append("1 turn" if turns == 1 else f"{turns} turns")
    if cost_usd is not None and cost_usd > 0:
        figures.append(f"estimated cost {_dollars(cost_usd)}")
    return ", ".join(figures)


def _time(seconds: int) -> str:
    """A length of time in hours, minutes and seconds, starting at the largest that applies."""
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} h {minutes} min {seconds} s"
    if minutes:
        return f"{minutes} min {seconds} s"
    return f"{seconds} s"


def _dollars(cost: float) -> str:
    """A cost in US dollars with two decimals. A cost under one cent is never shown as zero."""
    if cost < 0.01:
        return "less than $0.01"
    return f"${cost:.2f}"
