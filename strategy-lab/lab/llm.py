"""Optional Researcher: asks Claude for strategy hypotheses. Skipped when ANTHROPIC_API_KEY is unset."""
import json
import re
import urllib.request


def ask(prompt, key, model):
    body = {"model": model, "max_tokens": 1800, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", method="POST", data=json.dumps(body).encode(),
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        out = json.loads(r.read())
    text = "".join(b.get("text", "") for b in out.get("content", []))
    m = re.search(r"\[[\s\S]*\]", text)
    ideas = json.loads(m.group(0)) if m else []
    return ideas if isinstance(ideas, list) else []
