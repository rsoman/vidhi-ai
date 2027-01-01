"""Setting names and GitHub logins that several parts of the harness share."""

# The issue a put-off finding becomes carries this.
FOLLOW_UP_LABEL = "follow-up"
# GitHub's own login for workflow jobs that post with GITHUB_TOKEN (for example walkthrough.yml).
ACTIONS_BOT = "github-actions[bot]"


# The agent App's slug, set by the workflow from create-github-app-token's app-slug output, or on
# the owner's machine. Its bot login is "<slug>[bot]"; the App's name is each project's choice.
AGENT_SLUG_VARIABLE = "VIDHI_AGENT_SLUG"


# The agent's own GitHub token: the agent App's installation token, never the owner's sign-in.
# Actions sets it from create-github-app-token; on the owner's machine harness-step mints it from
# the App key (with_agent_token, vidhi.adapters.app_token). Without either, a team run has no GitHub
# token.
AGENT_TOKEN_VARIABLE = "VIDHI_AGENT_TOKEN"  # noqa: S105 (a variable name, not a token)


# The labels the harness reads and writes on PRs. One spelling here, so a label the review adds
# is the same label the ledger and the guard look for.

# The owner marks a PR as built by the team (guarded, walked through, counted as AI work).
AI_BUILT_LABEL = "owner:ai"
# The owner marks a PR as their own work, for the metrics.
HUMAN_BUILT_LABEL = "owner:human"
# The loop stopped and waits for the owner (fix round cap, a repeated failure).
STUCK_LABEL = "ai:stuck"
# A finding is disputed and waits for an approver's ruling.
DISPUTED_LABEL = "ai:disputed"
# The owner's /vidhi:run says the PR is ready to merge. No role may add it.
READY_TO_MERGE_LABEL = "ai:ready-to-merge"
# The pipeline's marks on a feature's issue: started by the pipeline (also put on its PR, so the
# automatic review leaves that PR alone), waiting its turn, running now, stopped because Claude
# refused all work, and stopped until the owner looks.
PIPELINE_LABEL = "ai:pipeline"
QUEUED_LABEL = "ai:queued"
RUNNING_LABEL = "ai:running"
HALTED_LABEL = "ai:pipeline-halted"
NEEDS_HUMAN_LABEL = "ai:needs-human"
# The bug triage found no criterion that covers the bug, so a spec has to say what is right first.
NEEDS_SPEC_LABEL = "ai:needs-spec"
# An approver marks a spec PR as one that changes screens, so it goes through design. Only a label
# an approver applied counts (vidhi.core.screens).
SCREENS_LABEL = "screens"
# The issue that holds an architecture review's report. Only the agent's own issue counts: the label
# alone is no proof, because anyone who can triage can add it.
ARCHITECTURE_REVIEW_LABEL = "ai:architecture-review"


# Where the guard leaves a file the first time it is called in a team run. Harness-step sets it.
GUARD_SIGN_VARIABLE = "VIDHI_GUARD_SIGN"

# Holds the files of one run of the update step that conflict, one per line, which the engineer may
# write whatever their folder.
CONFLICTS_VARIABLE = "VIDHI_CONFLICTS"
# Set in a team run started on GitHub, so tests it starts also run in containers.
ISOLATE_VARIABLE = "VIDHI_ISOLATE"
# Names the folder with the default branch's settings, inside the team's container.
SETTINGS_VARIABLE = "VIDHI_SETTINGS_ROOT"
# Names the branch a command run for the container works on, as its copy has none checked out.
STEP_BRANCH_VARIABLE = "VIDHI_STEP_BRANCH"
# The commit a tests step on an approved plan started on, so its pushes leave the plan as it was.
APPROVED_PLAN_VARIABLE = "VIDHI_APPROVED_PLAN"
# Set while building, so pushes leave the spec as it was too.
LOCKED_SPECS_VARIABLE = "VIDHI_LOCKED_SPECS"
# Set while tests are redone for a revised plan: where they were frozen and what may change.
REDO_VARIABLE = "VIDHI_REDO"
