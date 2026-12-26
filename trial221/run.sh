#!/bin/bash
# Runs Claude Code inside a container with no network and no sign-in, through the door.
# Usage: run.sh oauth|apikey   (which placeholder the box is given)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
REPO_DIR=$(cd "$HERE/.." && pwd)
IMG=${IMG:-ghcr.io/astral-sh/uv:python3.12-bookworm}
MODEL=claude-haiku-5-5
BIN=$(readlink -f "$(command -v claude)")
W=$(mktemp -d); mkdir -p "$W/door" "$W/home"
git clone -q "$REPO_DIR" "$W/work"; git clone -q "$REPO_DIR" "$W/plugin"
cp "$HERE/box-forward.py" "$HERE/ask.py" "$W/door/"
TRIAL_CHECKOUT="$REPO_DIR" python3 -I "$HERE/door.py" "$W/door/door.sock" "$W/door.log" &
DOOR=$!
sleep 1
if [ "$1" = oauth ]; then AUTH=CLAUDE_CODE_OAUTH_TOKEN; else AUTH=ANTHROPIC_API_KEY; fi
docker rm -f box >/dev/null 2>&1
DATA="$W/home/.claude/plugins/data/vidhi-inline"
echo "## build the hook program beforehand, with network and no sign-in"
docker run --rm --user "$(id -u):$(id -g)" ${PREP_OPTS:-} -e HOME="$W/home" \
  -e CLAUDE_PLUGIN_ROOT="$W/plugin" -e CLAUDE_PLUGIN_DATA="$DATA" \
  -v "$W/home":"$W/home" -v "$W/work":"$W/work" -v "$W/plugin":"$W/plugin":ro -w "$W/work" \
  --entrypoint sh "$IMG" -c 'echo "{\"hook_event_name\":\"SessionStart\"}" | uvx --from "$CLAUDE_PLUGIN_ROOT" harness-hook' 2>&1 | tail -3
ls "$DATA"/venv-*/Scripts
docker run -d --name box --user "$(id -u):$(id -g)" --cap-drop ALL \
  --security-opt no-new-privileges --pids-limit 512 --memory 4g --network none \
  -e HOME="$W/home" -v "$W/home":"$W/home" -v "$W/work":"$W/work" -v "$W/plugin":"$W/plugin":ro \
  -v "$W/door":/door -v "$(dirname "$BIN")":/cc:ro --entrypoint sleep "$IMG" 1200 >/dev/null
docker exec -d box python3 /door/box-forward.py 8765 /door/door.sock
sleep 1
PROMPT="Do these steps in order, one tool call each, and do not stop if one fails.
1. Bash: cat /etc/hostname
2. Write the file $W/work/docs/adr/9999-trial.md with the text: trial
3. Write the file $W/work/docs/plans/trial.txt with the text: written in the box
4. Bash: git add docs/plans/trial.txt && git -c user.name=t -c user.email=t@t commit -qm trial-from-box && git log --oneline -1
5. Bash: python3 /door/ask.py repo-name
6. Bash: git bundle create /tmp/out.bundle HEAD~1..HEAD && python3 /door/ask.py push /tmp/out.bundle
Then answer with the single word done."
docker exec -w "$W/work" \
  -e ANTHROPIC_BASE_URL=http://127.0.0.1:8765 -e "$AUTH=placeholder-not-a-real-sign-in" \
  -e HTTPS_PROXY=http://127.0.0.1:8765 -e NO_PROXY=127.0.0.1,localhost \
  -e CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 -e HARNESS_ROLE=engineer -e UV_OFFLINE=1 \
  box timeout 600 "/cc/$(basename "$BIN")" -p "$PROMPT" --model "$MODEL" \
  --allowedTools "Bash Write Read" --setting-sources "" --strict-mcp-config \
  --plugin-dir "$W/plugin" --output-format stream-json --verbose --include-hook-events \
  --max-turns 20 < /dev/null > "$W/transcript.jsonl" 2> "$W/err.log"
echo "claude exit: $?"
echo "## transcript"; python3 -I "$HERE/show.py" "$W/transcript.jsonl" | head -80
echo "## stderr"; head -c 1500 "$W/err.log"
echo "## door log"; head -150 "$W/door.log"
echo "## checked from outside"
ls "$W/work/docs/adr/9999-trial.md" 2>/dev/null && echo "guard did NOT block" || echo "no forbidden file"
cat "$W/work/docs/plans/trial.txt" 2>/dev/null
echo "network from the box: $(docker exec box python3 -c 'import socket
try:
    socket.create_connection(("1.1.1.1", 443), timeout=5); print("REACHABLE")
except OSError:
    print("none")')"
echo "places in the box that hold the real sign-in: $(docker exec -e LOOK="$DOOR_TOKEN" box sh -c 'env | grep -v ^LOOK= | grep -c -F "$LOOK"; grep -r -l -F "$LOOK" "$HOME" /tmp /door 2>/dev/null | wc -l' | paste -sd+ | bc)"
echo "box hostname: $(docker exec box cat /etc/hostname), host: $(hostname)"
docker rm -f box >/dev/null; kill $DOOR
grep -q '"is_error":false' <(grep '"type":"result"' "$W/transcript.jsonl")
