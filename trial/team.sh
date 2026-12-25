. trial/lib.sh
IMG=ghcr.io/astral-sh/uv:python3.12-bookworm; docker pull -q $IMG
W=$(mktemp -d); mkdir -p "$W/project/sub" "$W/tmp" "$W/door"; cp trial/box-forward.py "$W/door/"
git -C "$W/project" init -q
say box with no network, way out through a socket
python3 -I trial/list-proxy.py "$W/door/web.sock" > "$W/proxy.log" 2>&1 &
sleep 1
docker run -d --name box $SAFE --network none -e HOME=/tmp -v "$W/project":"$W/project" -v "$W/tmp":/tmp -v "$W/door":/door $IMG sleep 900 >/dev/null
docker exec -d box python3 /door/box-forward.py 3128 /door/web.sock; sleep 1
docker exec -e HTTPS_PROXY=http://127.0.0.1:3128 box sh -c 'curl -sS -o /dev/null -w "listed %{http_code}\n" https://pypi.org/simple/pip/; curl -sS -o /dev/null https://example.com || echo unlisted-refused; curl -sS --noproxy "*" -m 5 https://1.1.1.1 || echo direct-blocked; getent hosts example.com || echo no-name-lookup'
cat "$W/proxy.log"
say install through the list
docker exec -e HTTPS_PROXY=http://127.0.0.1:3128 -e UV_CACHE_DIR=/tmp/uv box sh -c 'cd /tmp && uv venv -q v && VIRTUAL_ENV=v uv pip install -q six && echo installed'
say claude code with a shell prefix
npm install --global @anthropic-ai/claude-code >/dev/null 2>&1; claude --version
cat > "$W/box-shell" <<EOF
#!/bin/sh
printf '>>> %s\n' "\$1" >> "$W/wrap.log"
exec docker exec -i -w "\$PWD" box bash -c "\$1"
EOF
chmod +x "$W/box-shell"
mkdir -p "$W/plugin/.claude-plugin" "$W/plugin/hooks" "$W/home"
echo '{"name":"t","version":"0.0.1"}' > "$W/plugin/.claude-plugin/plugin.json"
echo '{"hooks":{"PreToolUse":[{"matcher":"Bash","hooks":[{"type":"command","command":"echo HOOK ${CLAUDE_PLUGIN_ROOT}"}]}]}}' > "$W/plugin/hooks/hooks.json"
cat > "$W/cmds.json" <<EOF
[{"command":"cat /etc/hostname; env | grep -c -E 'FAKE|ANTHROPIC'"},
 {"command":"cd sub && pwd"},
 {"command":"pwd"},
 {"command":"echo out; echo err >&2; exit 3"},
 {"command":"sleep 3 && echo late > /tmp/bg.txt","run_in_background":true},
 {"command":"sleep 5; cat /tmp/bg.txt"},
 {"command":"sleep 30","timeout":2000},
 {"command":"ps aux | grep -c 'sleep 30'"}]
EOF
python3 -I trial/mock.py "$W/cmds.json" "$W/results.log" & sleep 1
( cd "$W/project" && env -i PATH="$PATH" HOME="$W/home" ANTHROPIC_BASE_URL=http://127.0.0.1:8765 ANTHROPIC_API_KEY=made-up-key \
  CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 CLAUDE_CODE_SHELL_PREFIX="$W/box-shell" \
  timeout 200 claude -p go --model claude-haiku-5-5 --allowedTools Bash --plugin-dir "$W/plugin" --setting-sources "" </dev/null 2>&1 | tail -3 )
cat "$W/results.log"
say what reached the wrapper
cut -c1-900 "$W/wrap.log" | head -60
kill %2 2>/dev/null
say claude inside the box, its key added outside
cat > "$W/door/key-proxy.py" <<'EOF'
import http.server, socketserver, sys, urllib.request
class P(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = self.rfile.read(int(self.headers["content-length"]))
        h = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "x-api-key", "authorization", "content-length", "accept-encoding")}
        h["x-api-key"] = "real-key-held-outside"
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8765" + self.path, body, h)) as r:
            data = r.read(); self.send_response(r.status); self.send_header("content-type", r.headers["content-type"])
            self.send_header("content-length", str(len(data))); self.end_headers(); self.wfile.write(data)
class S(socketserver.ThreadingUnixStreamServer):
    def get_request(self):
        r, _ = super().get_request(); return r, ("box", 0)
S(sys.argv[1], P).serve_forever()
EOF
echo '[{"command":"env | grep -c made-up-secret; echo key=$ANTHROPIC_API_KEY; hostname"}]' > "$W/cmds2.json"
pkill_mock() { kill "$MOCK" 2>/dev/null; }
fuser -k 8765/tcp >/dev/null 2>&1; sleep 1
python3 -I trial/mock.py "$W/cmds2.json" "$W/results2.log" & MOCK=$!
python3 -I "$W/door/key-proxy.py" "$W/door/model.sock" & sleep 1
docker run -d --name inside $SAFE --network none -e HOME=/tmp -v "$W/project":/work -v "$W/door":/door -v "$(npm root -g)":/cc:ro node:22-bookworm sleep 300 >/dev/null
docker exec inside bash -c 'command -v python3; ls /cc/@anthropic-ai/claude-code | head; ls /cc/@anthropic-ai/claude-code/bin 2>/dev/null'
docker exec -d inside python3 /door/box-forward.py 8765 /door/model.sock; sleep 1
docker exec -w /work -e ANTHROPIC_BASE_URL=http://127.0.0.1:8765 -e ANTHROPIC_API_KEY=placeholder -e CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 inside \
  bash -c 'C=/cc/@anthropic-ai/claude-code; B=$C/bin/claude.exe; [ -x $B ] || B="node $C/cli.js"; timeout 100 $B -p go --model claude-haiku-5-5 --allowedTools Bash --setting-sources "" </dev/null 2>&1 | tail -5'
cat "$W/results2.log"
docker rm -f box inside >/dev/null
