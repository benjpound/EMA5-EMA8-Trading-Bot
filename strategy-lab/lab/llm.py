"""Claude API access for the debate desk. Skipped entirely when ANTHROPIC_API_KEY is unset."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

URL = "https://api.anthropic.com/v1/messages"


class LimitReached(Exception):
    """The Claude subscription's usage limit (or the API rate limit) was hit. Stop asking until it resets."""


class LoginNeeded(Exception):
    """Claude Code is not signed in, or its sign-in expired. Fix: python -m lab.login (start-lab.bat does it for you)."""


AUTH_WORDS = ("failed to authenticate", "auth login", "not logged in", "please log in", "please run /login", "invalid api key",
              "oauth token", "authentication_error", "token has expired", "setup-token")


def find_claude():
    """Path to the Claude Code program. Checks CLAUDE_CLI, PATH, then the places Windows installs put it
    (the desktop app keeps its own copy under %APPDATA%\\Claude\\claude-code). Returns None if not found."""
    env = os.environ.get("CLAUDE_CLI")
    if env and os.path.exists(env):
        return env
    for name in ("claude.exe", "claude"):
        w = shutil.which(name)
        if w:
            return w
    home = os.path.expanduser("~")
    cands = [os.path.join(home, ".local", "bin", "claude.exe"), os.path.join(home, ".claude", "local", "claude.exe"),
             os.path.join(home, ".local", "bin", "claude")]
    for root in (os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")):
        if not root:
            continue
        for sub in ("Claude-Data", "Claude/claude-code", "Claude/claude-code-vm", "AnthropicClaude", "Programs/claude"):
            base = os.path.join(root, sub)
            if os.path.isdir(base):
                for dp, _, fs in os.walk(base):
                    for f in fs:
                        if f.lower() == "claude.exe":
                            cands.append(os.path.join(dp, f))
                    if dp.count(os.sep) - base.count(os.sep) >= 6:
                        break
    import glob
    cands += glob.glob(os.path.join(home, ".vscode*", "extensions", "anthropic.claude-code-*", "resources", "native-binary", "claude.exe"))
    found = [c for c in cands if os.path.isfile(c)]
    found.sort(key=lambda c: os.path.getmtime(c), reverse=True)
    if found:
        return found[0]
    w = shutil.which("claude.cmd")
    return w


def make_cli_chat(model="sonnet", timeout=300):
    """chat(system, user) -> text, through the Claude Code CLI so it draws on a Claude *subscription*
    (CLAUDE_CODE_OAUTH_TOKEN from `claude setup-token`) instead of a billed API key. No tools, no session saved."""
    exe = find_claude()
    if not exe:
        raise FileNotFoundError("Could not find the Claude Code program (claude.exe). Install Claude Code, or set CLAUDE_CLI to its full path.")
    cwd = tempfile.mkdtemp(prefix="lab-chat-")
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}  # an API key would take precedence over the token

    mode = {"full": True}  # drop the optional flags if this version of Claude Code does not know them

    def chat(system, user):
        if mode["full"]:
            cmd = [exe, "-p", "--model", model, "--system-prompt", system, "--tools", "", "--no-session-persistence"]
        else:
            cmd = [exe, "-p", "--model", model, "--system-prompt", system]
        for attempt in range(2):
            try:
                r = subprocess.run(cmd, input=user, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=timeout, cwd=cwd, env=env)
            except subprocess.TimeoutExpired:
                if attempt == 0:
                    continue
                raise RuntimeError("claude CLI timed out")
            if r.returncode == 0 and r.stdout.strip():
                out = r.stdout.strip()
                if "usage limit" in out.lower()[:200] and len(out) < 300:
                    raise LimitReached(out[:200])
                return out
            msg = (r.stderr + r.stdout).lower()
            if any(w in msg for w in ("usage limit", "rate limit", "limit reached", "429", "quota", "credit balance")):
                raise LimitReached((r.stderr or r.stdout)[:200])
            if any(w in msg for w in AUTH_WORDS):
                raise LoginNeeded((r.stderr or r.stdout).strip()[:300])
            if mode["full"] and any(w in msg for w in ("unknown option", "unrecognized", "unexpected argument", "invalid option")):
                mode["full"] = False
                return chat(system, user)
            if attempt == 0:
                time.sleep(8)
        raise RuntimeError(f"claude CLI failed (exit {r.returncode}): {(r.stderr or r.stdout).strip()[:300]}")
    chat.exe = exe
    return chat


def make_chat(key, model, max_tokens=2000):
    """Returns chat(system, user) -> text. Retries rate limits and overloads with backoff."""
    def chat(system, user):
        body = {"model": model, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]}
        for attempt in range(4):
            req = urllib.request.Request(URL, method="POST", data=json.dumps(body).encode(),
                                         headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    out = json.loads(r.read())
                return "".join(b.get("text", "") for b in out.get("content", []))
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 529) and attempt < 3:
                    time.sleep(5 * (attempt + 1) ** 2)
                    continue
                if e.code == 429 or e.code == 402:
                    raise LimitReached(f"HTTP {e.code}")
                raise
    return chat


def extract_json(text):
    """The outermost JSON array or object in a model reply (whichever opens first), or None."""
    text = text or ""
    starts = [(text.find(c), c, e) for c, e in (("[", "]"), ("{", "}")) if text.find(c) != -1]
    for i, c, e in sorted(starts):
        j = text.rfind(e)
        if j > i:
            try:
                return json.loads(text[i:j + 1])
            except Exception:
                continue
    return None
