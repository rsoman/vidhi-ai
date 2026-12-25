"""Stands in for the model: asks for the listed Bash commands one by one. No real account."""
import json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
CMDS = json.load(open(sys.argv[1]))
OUT = sys.argv[2]
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['content-length'])))
        if 'count_tokens' in self.path:
            return self.send(json.dumps({"input_tokens": 1}), 'application/json')
        done = [b for m in body.get('messages', []) if isinstance(m['content'], list) for b in m['content'] if b.get('type') == 'tool_result']
        tools = [t['name'] for t in body.get('tools', [])]
        use = 'Bash' in tools and len(done) < len(CMDS)
        if done:
            with open(OUT, 'a') as f:
                f.write(f"result {len(done)}: {json.dumps(done[-1].get('content'))[:600]}\n")
        block = {"type": "tool_use", "id": f"toolu_{len(done)}", "name": "Bash", "input": {}} if use else {"type": "text", "text": ""}
        delta = {"type": "input_json_delta", "partial_json": json.dumps(CMDS[len(done)])} if use else {"type": "text_delta", "text": "done"}
        ev = [("message_start", {"message": {"id": "m1", "type": "message", "role": "assistant", "model": body.get('model'), "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}}),
              ("content_block_start", {"index": 0, "content_block": block}),
              ("content_block_delta", {"index": 0, "delta": delta}),
              ("content_block_stop", {"index": 0}),
              ("message_delta", {"delta": {"stop_reason": "tool_use" if use else "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 1}}),
              ("message_stop", {})]
        self.send("".join(f"event: {n}\ndata: {json.dumps({'type': n, **d})}\n\n" for n, d in ev), 'text/event-stream')
    def send(self, text, kind):
        data = text.encode(); self.send_response(200)
        self.send_header('content-type', kind); self.send_header('content-length', str(len(data))); self.end_headers(); self.wfile.write(data)
ThreadingHTTPServer(('127.0.0.1', 8765), H).serve_forever()
