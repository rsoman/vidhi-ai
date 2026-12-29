"""The run record names the websites the container was refused."""

from dataclasses import replace

from vidhi.core.run_record import RunDetails

DETAILS = RunDetails(
    provider="anthropic",
    models=(),
    command=("claude",),
    prompt="p",
    started="s",
    ended="e",
    transcript="t",
    ran_on="github",
    run_url="u",
)


def test_refusals_are_in_the_words_people_read() -> None:
    """Each once, and nothing that could end the hidden line early."""
    refused = ("Refused website: example.com. Add it.", "Refused website: a.b. Add it.")
    text = replace(DETAILS, refused=refused).summary()
    assert all(reason in text for reason in refused)
    assert "Refused" not in DETAILS.summary()


def test_a_long_list_of_refusals_is_cut() -> None:
    """A record stays readable."""
    refused = tuple(f"Refused website: s{number}.example." for number in range(30))
    text = replace(DETAILS, refused=refused).summary()
    assert "s0.example" in text and "s29.example" not in text and "25 more" in text
