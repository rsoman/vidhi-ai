"""Inside the box: asks the harness, outside, to do one thing."""

import sys
import urllib.request

body = open(sys.argv[2], "rb").read() if len(sys.argv) > 2 else b""
request = urllib.request.Request(f"http://127.0.0.1:8765/harness/{sys.argv[1]}", body)
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open(request, timeout=60) as reply:
    print(reply.read().decode().strip())
