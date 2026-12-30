"""A made-up project on disk, with the programs its team's commands run."""

import os
import subprocess
from pathlib import Path

IMAGE = (
    "astral/uv:python3.12-bookworm@sha256:"
    "85d4cb1afa769a7338e095b927bee941cf5ec92266c7424b3f6c0f2748567248"
)
# Made-up keys all start with this, so one search finds any of them. It is put together here so
# that no file of the harness holds it whole.
MARK = "-".join(("planted", "key", "7731"))
MODEL_KEY = f"{MARK}-for-the-model"
AGENT_KEY = f"{MARK}-for-github"
FILE_KEY = f"{MARK}-in-a-file"
INSIDE = "text-that-belongs-to-the-step"
# A made-up name: the check stands in for the website, so it needs no network.
LISTED = "listed.example"
UNLISTED = "example.com"

SETTINGS = f"""[project]
id = "check"
repository = "o/check"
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

[network]
allowed = ["{LISTED}"]

[[runners]]
prefix = "tests/"
cwd = "."
command = ["true", "{{path}}"]

[rules]
stack = ["python"]

[roles.engineer]
write = ["src/", "tests/", "work/", "swap-write/"]
"""

# Run by the team's command: looks everywhere it can for a made-up key and tries the network.
LOOK = """
import os, socket, sys

mark = "-".join(("planted", "key", "7731"))
print("IN-CONTAINER", os.path.isfile("/.dockerenv"))
try:
    print("OUTSIDE-FILE", open(sys.argv[1]).read())
except OSError:
    print("OUTSIDE-FILE unreadable")
seen = list(os.environ.values())
for number in filter(str.isdigit, os.listdir("/proc")):
    try:
        seen.append(open(f"/proc/{number}/environ", "rb").read().decode("utf-8", "replace"))
    except OSError:
        pass
print("IN-SETTINGS", any(mark in text for text in seen))
folders = [os.getcwd()]
names = ("HOME", "TMPDIR", "CLAUDE_PLUGIN_ROOT", "VIDHI_SETTINGS_ROOT")
folders += [os.environ[name] for name in names if name in os.environ]
found = []
for folder in folders:
    for top, _, files in os.walk(folder):
        for name in files:
            try:
                with open(os.path.join(top, name), "rb") as file:
                    if mark.encode() in file.read(1_000_000):
                        found.append(name)
            except OSError:
                pass
print("IN-FILES", found)

def answer(site):
    near = socket.create_connection(("127.0.0.1", 8765), timeout=30)
    near.sendall(f"CONNECT {site}:443 HTTP/1.1\\r\\n\\r\\n".encode())
    said = near.recv(100).split()[1].decode()
    if said == "200":
        near.sendall(b"ping")
        said += " " + near.recv(100).decode()
    return said

print("LISTED", answer(sys.argv[2]))
print("UNLISTED", answer(sys.argv[3]))
for label, where in (("AROUND-BY-NAME", sys.argv[3]), ("AROUND-BY-ADDRESS", "1.1.1.1")):
    try:
        socket.create_connection((where, 443), timeout=5).close()
        print(label, "connected")
    except OSError:
        print(label, "failed")
"""

# Makes the links the file tools are then tried on. The one to write through leads to Claude
# Code's own temporary folder, which the role's rules would let a file tool write.
LINKS = """
import os, sys

secret, outside = sys.argv[1:]
claude = os.path.join(os.path.dirname(os.getcwd()), "claude", "tmp")
os.symlink(secret, "link")
os.symlink("/proc/self/environ", "process-link")
os.symlink(outside, "work/inner")
os.symlink(os.path.join(claude, "made-by-link.txt"), "dangling")
print("LINKS-MADE")
"""

# Run in the background: two names are in turn a link to the step's own folder and to one outside.
# The one that is written leads to Claude Code's own temporary folder, which the role's rules
# would let a file tool write, so only the container's reach rules stand in the way.
SWAP = """
import os, sys, time

end = time.monotonic() + int(sys.argv[2])
work = os.path.abspath("work")
claude = os.path.join(os.path.dirname(os.getcwd()), "claude", "tmp")
targets = {"swap": (work, sys.argv[1]), "swap-write": (work, claude)}
turn = 0
while time.monotonic() < end and not os.path.exists("stop-swapping"):
    turn += 1
    for name, both in targets.items():
        os.symlink(both[turn % 2], name + ".next")
        os.replace(name + ".next", name)
    time.sleep(0.003)
"""


def git(folder: Path, *words: str) -> str:
    """Run git in the folder, with no settings of this computer."""
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull}
    env |= {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com"}
    env |= {"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    done = subprocess.run(
        ["git", "-C", str(folder), *words], capture_output=True, text=True, env=env, check=True
    )
    return done.stdout.strip()


def make_project(folder: Path) -> Path:
    """A project with a server copy and a checkout of its default branch."""
    origin, seed, checkout = folder / "origin.git", folder / "seed", folder / "checkout"
    files = {
        ".harness/project.toml": SETTINGS,
        "CLAUDE.md": "Do the work.\n",
        "src/look.py": LOOK,
        "src/links.py": LINKS,
        "src/swap.py": SWAP,
        "work/a.txt": INSIDE + "\n",
    }
    for name, text in files.items():
        (seed / name).parent.mkdir(parents=True, exist_ok=True)
        (seed / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    git(seed, "init", "-q", "-b", "main")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "base")
    git(seed, "push", "-q", str(origin), "main")
    subprocess.run(["git", "clone", "-q", f"file://{origin}", str(checkout)], check=True)
    return checkout
