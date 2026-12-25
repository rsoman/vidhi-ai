. trial/lib.sh
IMG=ghcr.io/astral-sh/uv:python3.12-bookworm; docker pull -q $IMG
W=$(mktemp -d); mkdir -p "$W/project/sub" "$W/tmp" "$W/door"; cp trial/box-forward.py "$W/door/"
git -C "$W/project" init -q
docker run -d --name box $SAFE --network none -e HOME=/tmp -v "$W/project":"$W/project" -v "$W/tmp":"$W/tmp" $IMG sleep 900 >/dev/null
say exec-form hooks, and a shared temporary folder
npm install --global @anthropic-ai/claude-code >/dev/null 2>&1; claude --version
cat > "$W/box-shell" <<EOF
#!/bin/sh
printf '>>> %s\n' "\$1" >> "$W/wrap.log"
exec docker exec -i -w "\$PWD" box bash -c "\$1"
EOF
chmod +x "$W/box-shell"
mkdir -p "$W/plugin/.claude-plugin" "$W/plugin/hooks" "$W/home"
echo '{"name":"t","version":"0.0.1"}' > "$W/plugin/.claude-plugin/plugin.json"
echo '{"hooks":{"PreToolUse":[{"matcher":"Bash","hooks":[{"type":"command","command":"echo SHELLFORM"}]},{"matcher":"Bash","hooks":[{"type":"command","command":"/bin/sh","args":["-c","echo execform on $(hostname) >> '"$W"'/execform.log"]}]}]}}' > "$W/plugin/hooks/hooks.json"
cat > "$W/cmds.json" <<EOF
[{"command":"cd sub && pwd"},{"command":"pwd"},{"command":"cat /etc/hostname"}]
EOF
python3 -I trial/mock.py "$W/cmds.json" "$W/results.log" & sleep 1
( cd "$W/project" && env -i PATH="$PATH" HOME="$W/home" ANTHROPIC_BASE_URL=http://127.0.0.1:8765 ANTHROPIC_API_KEY=made-up-key \
  CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 CLAUDE_CODE_TMPDIR="$W/tmp" TMPDIR="$W/tmp" CLAUDE_CODE_SHELL_PREFIX="$W/box-shell" \
  timeout 200 claude -p go --model claude-haiku-5-5 --allowedTools Bash --plugin-dir "$W/plugin" --setting-sources "" </dev/null 2>&1 | tail -3 )
cat "$W/results.log"
say results
hostname; echo "--- exec-form hook ran on:"; cat "$W/execform.log"; echo "--- wrapper saw:"; grep -E 'SHELLFORM|execform' "$W/wrap.log" | cut -c1-200
echo "--- cwd file"; grep -o "pwd -P >| [^ ']*" "$W/wrap.log" | head -2
docker rm -f box >/dev/null
