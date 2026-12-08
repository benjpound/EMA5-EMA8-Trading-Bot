"""Claude API access for the debate desk. Skipped entirely when ANTHROPIC_API_KEY is unset."""
import json
import time
import urllib.error
import urllib.request

URL = "https://api.anthropic.com/v1/messages"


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
