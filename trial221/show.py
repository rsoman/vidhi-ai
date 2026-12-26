"""Prints the parts of a Claude Code transcript that are safe for a public log."""

import json
import sys

for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    try:
        data = json.loads(line)
    except ValueError:
        print("text:", line.strip()[:200])
        continue
    kind = data.get("type")
    if kind == "system" and data.get("subtype") == "init":
        print("plugins:", [p.get("name") for p in data.get("plugins", [])])
        print("plugin errors:", data.get("plugin_errors"))
        print("skills:", [s for s in data.get("skills", []) if "vidhi" in s][:5])
    elif kind == "system" and "hook" in str(data.get("subtype")):
        print("hook:", data.get("subtype"), data.get("hook_name"), data.get("outcome"),
              data.get("exit_code"), str(data.get("stderr", ""))[:200])
    elif kind in ("assistant", "user"):
        content = data.get("message", {}).get("content")
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_use":
                print("tool:", block["name"], json.dumps(block.get("input"))[:200])
            if block.get("type") == "tool_result":
                print("  result:", "ERROR" if block.get("is_error") else "ok",
                      json.dumps(block.get("content"))[:300])
    elif kind == "result":
        print("end:", data.get("subtype"), "is_error:", data.get("is_error"),
              str(data.get("result"))[:300])
