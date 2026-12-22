"""A stand-in Claude Code that sends usage reports the way the real one does, to the address the
harness gives it."""

import json
import urllib.error
import urllib.request
from typing import Any

# A key in the reports' identity, to check that nothing but counts and model names is kept.
EMAIL = "someone@example.com"

_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def report(model: str, *, tokens: dict[str, int], usd: float | None) -> bytes:
    """One report body with a token count per type and, when given, a cost."""
    who = {"key": "user.email", "value": {"stringValue": EMAIL}}
    named = {"key": "model", "value": {"stringValue": model}}

    def metric(name: str, points: list[dict[str, Any]]) -> dict[str, Any]:
        return {"name": name, "sum": {"aggregationTemporality": 1, "dataPoints": points}}

    metrics = [
        metric(
            "claude_code.token.usage",
            [
                {
                    "asDouble": count,
                    "attributes": [who, named, {"key": "type", "value": {"stringValue": kind}}],
                }
                for kind, count in tokens.items()
            ],
        )
    ]
    if usd is not None:
        point = {"asDouble": usd, "attributes": [who, named]}
        metrics.append(metric("claude_code.cost.usage", [point]))
    body = {"resourceMetrics": [{"scopeMetrics": [{"metrics": metrics}]}]}
    return json.dumps(body).encode()


ALL_KINDS = {"input": 100, "output": 7, "cacheRead": 200, "cacheCreation": 50}


def send(
    env: dict[str, str], body: bytes, *, key: str | None = None, path: str = "/v1/metrics"
) -> int:
    """Post one report to the address in the environment and return the HTTP status."""
    name, _, value = env["OTEL_EXPORTER_OTLP_HEADERS"].partition("=")
    request = urllib.request.Request(  # noqa: S310 (the local address the harness gave)
        env["OTEL_EXPORTER_OTLP_ENDPOINT"] + path,
        data=body,
        headers={"Content-Type": "application/json", name: value if key is None else key},
        method="POST",
    )
    try:
        with _direct.open(request, timeout=5) as response:
            return response.status
    except urllib.error.HTTPError as error:
        # A refusal is also a response that must be closed.
        with error:
            return error.code
