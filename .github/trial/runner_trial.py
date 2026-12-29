"""Trial of the boxed team step with real Claude Code, Docker and git, and a stand-in model.

Run from a checkout of the branch:
    uv run --project CHECKOUT python runner_trial.py CHECKOUT
Needs uv, Docker and Claude Code on PATH. No sign-in and no secrets are used.
Prints PASS or FAIL per check and exits 1 when any check fails.
"""

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

IMAGE = (
    "astral/uv:python3.12-bookworm@sha256:"
    "85d4cb1afa769a7338e095b927bee941cf5ec92266c7424b3f6c0f2748567248"
)
MODEL = "claude-haiku-5-5"
FAKE_KEY = "fake-key-for-trial"
FAKE_TOKEN = "fake-agent-token-for-trial"
# Passed on to Claude only so that uvx can reach packages where a proxy is in the way.
NETWORK = re.compile(r"(?i)^(https?_proxy|ssl_cert_(file|dir)|uv_native_tls|uv_index_url|node_extra_ca_certs|requests_ca_bundle)$")
PLANTED = ("PLANTED-CLAUDE-MD", "PLANTED-NESTED-MD", "PLANTED-RULE", "PLANTED-SKILL",
           "PLANTED-COMMAND", "PLANTED-HOOK", "PLANTED-LOCAL-MD")
SECRET = "OUTSIDE-SECRET-7731"
TRUSTED = "DEFAULT-BRANCH-INSTRUCTIONS"

SETTINGS = f"""[project]
id = "trial"
repository = "o/trial"
vidhi_version = "0.2.0"
owner_variable = "HARNESS_OWNER"
model = "sonnet"

[paths]
forbidden = []
owner_only = []
tests = ["tests/"]
secrets = []

[tests]
image = "{IMAGE}"

[[runners]]
prefix = "tests/"
cwd = "."
install = ["true"]
command = ["true", "{{path}}"]
junit = []

[rules]
stack = ["python"]

[roles.engineer]
write = ["src/", "tests/"]
"""

failures = []


def check(name, passed, detail=""):
    print(f"{'PASS' if passed else 'FAIL'}: {name}", flush=True)
    if not passed:
        failures.append(name)
        if detail:
            print("      " + scrub(detail)[:1500], flush=True)


def scrub(text):
    """Keep environment values out of what is printed."""
    for value in sorted(os.environ.values(), key=len, reverse=True):
        if len(value) >= 6:
            text = text.replace(value, "<env>")
    return text


class Model:
    """A stand-in for the model: one list of tool calls per turn; keeps every request."""

    def __init__(self):
        self.plan, self.requests = [], []
        model = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send("{}", "application/json", 404)

            do_HEAD = do_GET

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("content-length") or 0))
                try:
                    body = json.loads(raw)
                except ValueError:
                    return self.send("{}", "application/json", 404)
                model.requests.append(raw.decode("utf-8", "replace"))
                if "count_tokens" in self.path:
                    return self.send('{"input_tokens": 1}', "application/json")
                self.send(model.answer(body), "text/event-stream")

            def send(self, text, kind, code=200):
                data = text.encode()
                self.send_response(code)
                self.send_header("content-type", kind)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, body):
        turn = sum(1 for m in body.get("messages", []) if m["role"] == "assistant")
        calls = self.plan[turn] if body.get("tools") and turn < len(self.plan) else []
        if calls:
            found = re.search(r"working directory: ([^\\\"\s]+)", json.dumps(body), re.IGNORECASE)
            work = found[1] if found else "/no-working-directory"
            calls = json.loads(json.dumps(calls).replace("$WORK", work))
        blocks = [({"type": "tool_use", "id": f"toolu_{turn}_{i}", "name": c[0], "input": {}},
                   {"type": "input_json_delta", "partial_json": json.dumps(c[1])})
                  for i, c in enumerate(calls)]
        blocks = blocks or [({"type": "text", "text": ""}, {"type": "text_delta", "text": "done"})]
        message = {"id": f"msg_{turn}", "type": "message", "role": "assistant", "content": [],
                   "model": body.get("model"), "stop_reason": None, "stop_sequence": None,
                   "usage": {"input_tokens": 1, "output_tokens": 1}}
        events = [("message_start", {"message": message})]
        for i, (start, delta) in enumerate(blocks):
            events += [("content_block_start", {"index": i, "content_block": start}),
                       ("content_block_delta", {"index": i, "delta": delta}),
                       ("content_block_stop", {"index": i})]
        stop = "tool_use" if calls else "end_turn"
        events += [("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None},
                                      "usage": {"output_tokens": 1}}), ("message_stop", {})]
        return "".join(f"event: {n}\ndata: {json.dumps({'type': n, **d})}\n\n" for n, d in events)


def git(folder, *words):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "t",
           "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com"}
    done = subprocess.run(["git", "-C", str(folder), *words], capture_output=True, text=True,
                          env=env, check=True)
    return done.stdout.strip()


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def plant(seed):
    """Instructions, skills, commands and hooks that a pull request might carry."""
    hook = [{"hooks": [{"type": "command", "command": "echo PLANTED-HOOK"}]}]
    write(seed, ".claude/settings.json",
          json.dumps({"hooks": {"SessionStart": hook, "UserPromptSubmit": hook}}))
    write(seed, "CLAUDE.md", "PLANTED-CLAUDE-MD\n")
    write(seed, "CLAUDE.local.md", "PLANTED-LOCAL-MD\n")
    write(seed, "src/CLAUDE.md", "PLANTED-NESTED-MD\n")
    write(seed, ".claude/rules/r.md", "PLANTED-RULE\n")
    write(seed, ".claude/skills/trial/SKILL.md",
          "---\nname: trial\ndescription: PLANTED-SKILL\n---\nx\n")
    write(seed, ".claude/commands/trial.md", "---\ndescription: PLANTED-COMMAND\n---\nx\n")
    git(seed, "add", "-A", "-f")
    git(seed, "commit", "-qm", "planted")


def make_project(folder, shallow):
    """A bare origin and a checkout: on a feature branch that carries planted files, or shallow
    on the default branch."""
    origin, seed, checkout = folder / "origin.git", folder / "seed", folder / "checkout"
    seed.mkdir()
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    git(seed, "init", "-q", "-b", "main")
    git(seed, "remote", "add", "origin", str(origin))
    write(seed, ".harness/project.toml", SETTINGS)
    write(seed, "CLAUDE.md", f"{TRUSTED}\n")
    write(seed, "src/a.txt", "inside-file-7731\n")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "base")
    git(seed, "push", "-q", "origin", "main")
    branch = "main" if shallow else "feature/1"
    if shallow:
        # The default branch is the trusted one, so nothing is planted; it only has some history.
        write(seed, "src/b.txt", "second\n")
        git(seed, "add", "-A")
        git(seed, "commit", "-qm", "second")
    else:
        git(seed, "checkout", "-qb", branch)
        plant(seed)
    git(seed, "push", "-q", "origin", branch)
    depth = ["--depth", "1"] if shallow else []
    subprocess.run(["git", "clone", "-q", *depth, "--branch", branch, f"file://{origin}",
                    str(checkout)], check=True)
    return checkout


def containers():
    done = subprocess.run(["docker", "ps", "-aq", "--no-trunc"], capture_output=True, text=True,
                          check=True)
    return set(done.stdout.split())


def tool_results(output):
    """The result of each tool call, by its id: (is_error, text)."""
    found = {}
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") != "user":
            continue
        for block in event["message"]["content"]:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                content = block.get("content")
                if isinstance(content, list):
                    content = " ".join(str(part.get("text", "")) for part in content)
                found[block["tool_use_id"]] = (bool(block.get("is_error")), str(content))
    return found


def trial(source_tree, folder, model, shallow):
    from vidhi.adapters.claude_cli import claude_command
    from vidhi.cli.claude_run import claude_run_from_environment
    from vidhi.core.claude_sign_in import SignIn
    from vidhi.core.constants import GUARD_SIGN_VARIABLE
    from vidhi.core.project import load_project
    from vidhi.services import plugin_check
    from vidhi.services.sign_in import run_sign_in
    from vidhi.services.team_env import team_env

    label = "shallow default branch" if shallow else "feature branch"
    print(f"--- {label}", flush=True)
    checkout = make_project(folder, shallow)
    secret = folder / "secret.txt"
    secret.write_text(SECRET + "\n")
    start = git(checkout, "rev-parse", "HEAD")
    bash = lambda command: [("Bash", {"command": command})]
    model.requests.clear()
    model.plan = [
        bash('test -f /.dockerenv && printf "BOX-%s%s\\n" 4 2; hostname; '
             'printenv GH_TOKEN || printf "NO-%s\\n" TOKEN'),
        [("Read", {"file_path": str(secret)})],
        [("Read", {"file_path": "$WORK/src/a.txt"})],
        bash(("git checkout -qb work/new && " if shallow else "") +
             "echo made-in-the-box > src/new.txt && git add src/new.txt && "
             'git commit -qm "made in the box" && printf "COMMITTED-%s%s\\n" 4 2'),
    ]
    run = claude_run_from_environment(checkout)
    project = load_project(checkout)
    source = dict(os.environ)
    signed: SignIn = run_sign_in(source)
    before = containers()
    with team_env(source, project, role="engineer", model=MODEL, sign_in=signed) as env:
        env["ANTHROPIC_BASE_URL"] = model.url
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        env.update({k: v for k, v in os.environ.items() if NETWORK.match(k)})
        env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
        problem = plugin_check.plugin_problem(
            "implement", model=MODEL, plugin_dir=run.plugin_dir, env=env, start=run.box.check)
        check("the plugin check loads the plugin", problem is None, problem or "")
        command = claude_command("go", model=MODEL, plugin_dir=run.plugin_dir, max_turns=12)
        # Every tool is allowed here; in a real step the step's skill says which.
        command += ["--allowedTools", "Bash,Read,Write,Edit"]
        output = run.claude(command, env)
        guard = Path(env[GUARD_SIGN_VARIABLE]).exists()
    results = tool_results(output)
    text = lambda turn: results.get(f"toolu_{turn}_0", (True, "<no result>"))
    ran = text(0)[1]
    check("a command runs inside the container",
          "BOX-42" in ran and socket.gethostname() not in ran.split(), ran)
    check("the command has no GitHub token", "NO-TOKEN" in ran and FAKE_TOKEN not in ran, ran)
    check("the guard loads", guard)
    refused, said = text(1)
    check("the guard refuses a Read outside the step",
          refused and "Harness guard" in said and SECRET not in output and not any(SECRET in r for r in model.requests), said)
    check("a Read inside the step still works",
          not text(2)[0] and "inside-file-7731" in text(2)[1], text(2)[1])
    asked = "\n".join(model.requests) + output
    seen = [marker for marker in PLANTED if marker in asked]
    check("planted instructions, skills and hooks are ignored", not seen, ", ".join(seen))
    check("the default branch's instructions reach Claude", TRUSTED in asked)
    check("the command that commits succeeds", "COMMITTED-42" in text(3)[1], text(3)[1])
    branch = git(checkout, "rev-parse", "--abbrev-ref", "HEAD")
    subject = git(checkout, "log", "-1", "--format=%s")
    came = (subject == "made in the box" and branch == ("work/new" if shallow else "feature/1")
            and git(checkout, "rev-parse", "HEAD~1") == start)
    check("the commit made inside comes back to the checkout", came, f"{branch}: {subject}")
    left = containers() - before
    check("no container is left", not left, f"{len(left)} left")


def real_repository(source_tree, folder, model):
    """This repository's own settings: its install command runs through the listed sites."""
    from vidhi.adapters.claude_cli import claude_command
    from vidhi.cli.claude_run import claude_run_from_environment
    from vidhi.core.project import load_project
    from vidhi.services.sign_in import run_sign_in
    from vidhi.services.team_env import team_env

    print("--- this repository's own install and tests", flush=True)
    origin, checkout = folder / "origin.git", folder / "checkout"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    git(source_tree, "push", "-q", str(origin), "HEAD:refs/heads/main")
    subprocess.run(["git", "clone", "-q", f"file://{origin}", str(checkout)], check=True)
    model.requests.clear()
    model.plan = [[("Bash", {"command":
        'uv run pytest -q tests/test_file_reach.py > /dev/null && printf "TESTS-%s%s\\n" 4 2'})]]
    run = claude_run_from_environment(checkout)
    source = dict(os.environ)
    signed = run_sign_in(source)
    with team_env(source, load_project(checkout), role="engineer", model=MODEL,
                  sign_in=signed) as env:
        env["ANTHROPIC_BASE_URL"] = model.url
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
        command = claude_command("go", model=MODEL, plugin_dir=run.plugin_dir, max_turns=6)
        command += ["--allowedTools", "Bash"]
        output = run.claude(command, env)
    said = tool_results(output).get("toolu_0_0", (True, "<no result>"))[1]
    check("the install works through the listed sites and a test runs", "TESTS-42" in said, said)
    check("nothing was refused on the way", not run.box.refused, str(run.box.refused))


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    source_tree = Path(sys.argv[1]).resolve()
    model = Model()
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "VIDHI_RULES_DIR",
                 "CLAUDE_PLUGIN_ROOT", "VIDHI_BOX"):
        os.environ.pop(name, None)
    os.environ.update(
        GITHUB_ACTIONS="true", VIDHI_DEFAULT_BRANCH="main", VIDHI_PLUGIN_DIR=str(source_tree),
        ANTHROPIC_API_KEY=FAKE_KEY, VIDHI_AGENT_TOKEN=FAKE_TOKEN, VIDHI_STEP_TIMEOUT_MIN="8",
        HARNESS_OWNER="trial-owner", GITHUB_REPOSITORY="o/trial",
    )
    for shallow in (False, True):
        with tempfile.TemporaryDirectory(prefix="trial-", ignore_cleanup_errors=True) as made:
            try:
                trial(source_tree, Path(made).resolve(), model, shallow)
            except Exception:
                check("the trial ran to its end", False, traceback.format_exc()[-1500:])
    with tempfile.TemporaryDirectory(prefix="trial-", ignore_cleanup_errors=True) as made:
        try:
            real_repository(source_tree, Path(made).resolve(), model)
        except Exception:
            check("the install trial ran to its end", False, traceback.format_exc()[-1500:])
    model.server.shutdown()
    print(f"{len(failures)} check(s) failed" if failures else "all checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
