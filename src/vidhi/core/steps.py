"""The team's steps: which role runs each one, and their limits."""

# The step in which the lead engineer looks for what is wrong with a plan.
PLAN_CHALLENGE = "plan-challenge"

# The step in which the lead engineer judges the options the owner is about to be asked about.
CHOICE_CHALLENGE = "choice-challenge"

# The step in which the harness itself marks product page rows as built, with no Claude run.
PAGE_STATUS = "page-status"

# The step in which the engineer merges the default branch into a PR that conflicts with it.
UPDATE = "update"

# The role of a step that no team member runs.
HARNESS_ROLE = "harness"

STEP_ROLES = {
    "issue": "product-owner",
    "spec": "product-owner",
    "design": "designer",
    "plan": "engineer",
    PLAN_CHALLENGE: "lead-engineer",
    CHOICE_CHALLENGE: "lead-engineer",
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
    # Brings a PR that conflicts with the default branch up to date.
    UPDATE: "engineer",
    "walkthrough": "engineer",
    "architecture-review": "lead-engineer",
    "onboard": "product-owner",
    "spec-review": "qa",
    "spec-answer": "product-owner",
    PAGE_STATUS: HARNESS_ROLE,
}


# Steps around the design gate: each answers an /approve-design that counted for nothing.
DESIGN_APPROVAL_STEPS = {"design", "tests"}


# Steps around the plan gate: each answers an /approve-plan that counted for nothing.
PLAN_APPROVAL_STEPS = {"plan", PLAN_CHALLENGE, "tests"}
# The steps that change the work, so the owner's /fix lines count as delivered once one is done.
WORK_STEPS = {"plan", "tests", "implement", "fix", "spec-answer"}
# The steps that never get the owner's /fix lines.
UNTOLD_STEPS = {"walkthrough", "update"}


# Steps in which the team can run the project's tests.
TEST_STEPS = ("tests", "bug-repro", "review-tests", "triage", "fix", "review", "qa", "bug-check")


# Steps whose clean run sets the test freeze point.
FREEZE_STEPS = {"review-tests", "bug-check"}


# Steps in which the engineer pushes code and checks it first.
CODE_STEPS = {"implement", "fix"}


# Steps in which the engineer may push to a PR, so its code is checked for explanations after them.
PUSH_STEPS = {"tests", "triage", "implement", "fix"}


# Reviews that start only when everything is explained.
EXPLAINED_FIRST = {"review-tests", "bug-check", "review"}


# Steps that report findings for the engineer to triage. One list, so that every step that reports
# findings is also a step that triage is measured against: a step left out here would have its
# later findings taken as already triaged, and the pipeline would stop with nothing to decide.
FINDING_STEPS = ("review-tests", "bug-check", "review", "qa")


# Steps that take the owner's words instead of a number. The issue step makes the issue, so there
# is no number yet, and the onboard step names an area, not a PR. Both need the owner's answers, so
# they run in the owner's terminal rather than headless.
LINE_STEPS = {"issue", "onboard"}


# Of those, the steps that also work with no words: onboard then proposes the areas itself.
OPTIONAL_LINE_STEPS = {"onboard"}


# The label that starts each line step on GitHub, named when it cannot run in a terminal.
GITHUB_LABELS = {"issue": "interview", "onboard": "onboarding"}


# Steps that run on an issue, not a PR.
# The steps that start an issue's work, before it has a PR.
STARTING_STEPS = frozenset({"spec", "bug", "bug-repro"})
ISSUE_STEPS = {"issue", "spec", "bug", "bug-repro", "architecture-review", "onboard"}


# The letter each step's findings start with, so an id says who found it.
FINDING_LETTERS = {
    PLAN_CHALLENGE: "P",
    "review-tests": "T",
    "bug-check": "T",
    "review": "R",
    "spec-review": "S",
    "qa": "D",
}


# After this many fix rounds the loop stops; each further round needs the owner's /fix.
MAX_FIX_ROUNDS = 2


# The plain name of each step, shown in the list of runs, the status comment and the run record.
STEP_NAMES = {
    "issue": "Write the issue",
    "spec": "Write the spec",
    "design": "Design the screens",
    "plan": "Write the plan",
    PLAN_CHALLENGE: "Challenge the plan",
    CHOICE_CHALLENGE: "Challenge the choices",
    "tests": "Write the tests",
    "review-tests": "Review the tests",
    "implement": "Write the code",
    "review": "Review the code",
    "qa": "QA",
    "triage": "Sort the findings",
    "fix": "Fix the findings",
    "bug": "Triage the bug",
    "bug-repro": "Write a test that shows the bug",
    "bug-check": "Check the bug test",
    UPDATE: "Bring the branch up to date",
    "walkthrough": "Explain the change",
    "architecture-review": "Review the architecture",
    "onboard": "Describe the project",
    "spec-review": "Review the spec",
    "spec-answer": "Answer the spec review",
    PAGE_STATUS: "Mark the product pages",
}


# What normally follows each step of the pipeline, in the words of the status comment.
NEXT_AFTER = {
    "spec": "Review the spec",
    "spec-review": "your approval of the spec",
    "spec-answer": "Review the spec",
    "design": "your approval of the design",
    "plan": "Challenge the plan",
    PLAN_CHALLENGE: "your approval of the plan",
    CHOICE_CHALLENGE: "your answers",
    "tests": "Review the tests",
    "review-tests": "Write the code",
    "implement": "Review the code",
    "review": "QA",
    "qa": "your merge",
    PAGE_STATUS: "your merge",
    "triage": "Fix the findings",
    "fix": "Review the code",
    "bug": "Write a test that shows the bug",
    "bug-repro": "Check the bug test",
    "bug-check": "Write the code",
    UPDATE: "Review the code",
}
