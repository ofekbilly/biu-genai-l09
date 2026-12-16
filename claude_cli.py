"""claude_cli.py - one fresh, isolated `claude -p` call per step, with retry/backoff.

Every call is a new process: no shared session, no tools, no MCP servers, no
project settings, and it runs in an empty scratch directory so the project's
files and CLAUDE.md never leak into the translators' or judge's context.
"""
import json
import random
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass

CLAUDE = shutil.which("claude")
SANDBOX = tempfile.mkdtemp(prefix="l09-claude-")
TRANSIENT = ("rate limit", "rate_limit", "429", "overloaded", "529", "timeout",
             "timed out", "econnreset", "socket hang up", "503", "502")


@dataclass
class CallResult:
    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    seconds: float


class ClaudeError(RuntimeError):
    pass


def _is_transient(msg: str) -> bool:
    low = msg.lower()
    return any(t in low for t in TRANSIENT)


def call(system_prompt: str, user_input: str, model: str,
         retries: int = 5, timeout: int = 300) -> CallResult:
    """Run one isolated `claude -p` call; retry transient failures with backoff."""
    if CLAUDE is None:
        raise ClaudeError("`claude` CLI not found on PATH")
    cmd = [CLAUDE, "-p", "--model", model, "--system-prompt", system_prompt,
           "--output-format", "json", "--tools", "", "--strict-mcp-config",
           "--setting-sources", "", "--no-session-persistence",
           "--disable-slash-commands"]
    seconds = 0.0
    for attempt in range(retries + 1):
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(cmd, input=user_input, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace",
                                  cwd=SANDBOX, timeout=timeout)
            out, err = proc.stdout, proc.stderr
        except subprocess.TimeoutExpired:
            out, err, proc = "", "timeout", None
        seconds += time.perf_counter() - t0
        data = None
        try:
            data = json.loads(out)
        except (json.JSONDecodeError, TypeError):
            pass
        ok = (proc is not None and proc.returncode == 0 and isinstance(data, dict)
              and not data.get("is_error") and data.get("result"))
        if ok:
            u = data.get("usage", {})
            return CallResult(
                text=data["result"].strip(),
                input_tokens=u.get("input_tokens", 0)
                + u.get("cache_creation_input_tokens", 0)
                + u.get("cache_read_input_tokens", 0),
                output_tokens=u.get("output_tokens", 0),
                cost_usd=float(data.get("total_cost_usd", 0.0)),
                seconds=seconds)
        msg = (data.get("result") if isinstance(data, dict) else None) or err or out
        if attempt == retries or not (_is_transient(str(msg)) or not out):
            raise ClaudeError(f"claude call failed: {str(msg)[:300]}")
        time.sleep(min(60, 2 ** attempt * 3) + random.uniform(0, 2))
    raise ClaudeError("unreachable")


def extract_json(text: str) -> dict:
    """Return the first balanced {...} object in text that parses as JSON."""
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    raise ValueError(f"no JSON object found in: {text[:200]!r}")
