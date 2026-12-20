"""The team's steps: which role runs each one, and the step-specific limits.

Why a module of its own: the step runner, the run records and the test guard all need the same
table, and it holds no logic, so it sits at the bottom layer where everything may read it.
"""

STEP_ROLES = {
    "issue": "product-owner",
    "spec": "product-owner",
    "design": "designer",
    "tests": "engineer",
    "review-tests": "lead-engineer",
    "implement": "engineer",
    "review": "lead-engineer",
    "qa": "qa",
    "triage": "engineer",
    "fix": "engineer",
    "bug": "lead-engineer",
    "bug-repro": "engineer",
    "bug-check": "lead-engineer",
    "walkthrough": "engineer",
    "architecture-review": "lead-engineer",
}


# Steps around the design gate: each answers an /approve-design that counted for nothing.
DESIGN_APPROVAL_STEPS = {"design", "tests"}


# Steps whose clean run sets the test freeze point.
FREEZE_STEPS = {"review-tests", "bug-check"}


# Steps that report findings for the engineer to triage. One list, so that every step that reports
# findings is also a step that triage is measured against: a step left out here would have its
# later findings taken as already triaged, and the pipeline would stop with nothing to decide.
FINDING_STEPS = ("review-tests", "bug-check", "review", "qa")


# Steps that take the owner's rough line instead of a number. The issue step makes the issue, so
# there is no number yet, and its interview needs the owner's answers, so it runs in the owner's
# terminal rather than headless.
LINE_STEPS = {"issue"}


# Steps that run on an issue, not a PR.
ISSUE_STEPS = {"issue", "spec", "bug", "bug-repro", "architecture-review"}


# After this many fix rounds the loop stops; each further round needs the owner's /fix.
MAX_FIX_ROUNDS = 2
