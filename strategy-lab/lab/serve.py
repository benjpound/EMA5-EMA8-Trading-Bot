"""Local dashboard server: python -m lab.serve [--port 8765]. Serves dashboard/index.html and the lab's state file.
Binds to 127.0.0.1 only, so it is visible on this computer and nowhere else."""
import argparse
import http.server
import os
import re
import threading
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CACHE = {}
_CACHE_LOCK = threading.Lock()


def cached_report(module, max_age=6 * 3600):
    """A strategy report (core portfolio or crypto trend), recomputed in the background at most every 6 hours.
    The first run downloads prices, so it answers {"loading": true} until the numbers are ready."""
    import json
    import time
    c = _CACHE.setdefault(module, {"t": 0.0, "body": None, "err": None, "busy": False})

    def work():
        try:
            import importlib
            mod = importlib.import_module(f"lab.{module}")
            c["body"] = json.dumps(mod.compute()).encode()
            c["err"], c["t"] = None, time.time()
        except Exception as e:
            c["err"] = f"{type(e).__name__}: {e}"
        finally:
            c["busy"] = False

    with _CACHE_LOCK:
        if not c["busy"] and (c["body"] is None or time.time() - c["t"] > max_age):
            c["busy"] = True
            threading.Thread(target=work, daemon=True).start()
    if c["body"] is not None:
        return c["body"]
    if c["err"] and not c["busy"]:
        return json.dumps({"error": c["err"]}).encode()
    return b'{"loading": true}'


SYMBOL = re.compile(r"[A-Z0-9^=.\-]{1,20}")


def bars(sym):
    """Daily bars for the Strategy Studio: open/high/low/close adjusted for splits and dividends (scaled by
    adjclose/close, so returns are total returns) plus volume. Downloads from Yahoo when the cache is old."""
    from . import marketdata as md
    sym = (sym or "").strip().upper()
    if not SYMBOL.fullmatch(sym):
        raise ValueError("Type a Yahoo symbol such as SPY, QQQ, GLD or BTC-USD")
    try:
        rows = md.load_symbol(sym, need_volume=True)
    except Exception:
        try:
            rows = md.load_symbol(sym, offline=True)  # no network: fall back to the cache, even without volume
        except FileNotFoundError:
            raise LookupError(f"No price history found for {sym}. Check the symbol (Yahoo style: BTC-USD, ^GSPC, GC=F).")
    if len(rows) < 2:
        raise LookupError(f"Not enough price history for {sym}")
    g = lambda x: float(f"{x:.6g}")
    out = {"sym": sym, "d": [], "o": [], "h": [], "l": [], "c": [], "v": []}
    for d, o, h, l, c, adj, v in rows:
        f = adj / c
        out["d"].append(d)
        for k, x in (("o", o), ("h", h), ("l", l), ("c", c)):
            out[k].append(g(x * f))
        out["v"].append(int(v))
    out["has_volume"] = sum(1 for v in out["v"] if v > 0) > len(rows) // 2
    return out


class Handler(http.server.BaseHTTPRequestHandler):
    state_path = os.path.join(ROOT, "state", "state.json")

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        pages = {"/": "index.html", "/index.html": "index.html", "/classic": "classic.html", "/studio": "studio.html"}
        if path in pages:
            with open(os.path.join(ROOT, "dashboard", pages[path]), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if path == "/vendor/three.module.min.js":
            with open(os.path.join(ROOT, "dashboard", "vendor", "three.module.min.js"), "rb") as f:
                return self._send(200, f.read(), "text/javascript; charset=utf-8")
        if path in ("/api/spec", "/api/test"):
            import json
            import urllib.parse
            from . import core
            try:
                if path == "/api/spec":
                    body = {"fams": core.FAMS, "fname": core.FNAME, "spec": core.SPEC}
                else:
                    from . import tester
                    q = json.loads(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("q", ["{}"])[0])
                    body = tester.evaluate(q)
                return self._send(200, json.dumps(body).encode(), "application/json")
            except SystemExit as e:
                return self._send(500, json.dumps({"error": str(e)}).encode(), "application/json")
            except Exception as e:
                return self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}).encode(), "application/json")
        if path == "/api/bars":
            import json
            import urllib.parse
            sym = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("sym", [""])[0]
            try:
                return self._send(200, json.dumps(bars(sym)).encode(), "application/json")
            except (ValueError, LookupError) as e:
                return self._send(404, json.dumps({"error": str(e)}).encode(), "application/json")
            except Exception as e:
                return self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}).encode(), "application/json")
        if path == "/api/cryptobot":
            try:
                with open(os.path.join(ROOT, "state", "cryptobot.json"), "rb") as f:
                    return self._send(200, f.read(), "application/json")
            except FileNotFoundError:
                return self._send(200, b'{"none": true}', "application/json")
        if path in ("/api/core", "/api/crypto"):
            return self._send(200, cached_report("coreport" if path == "/api/core" else "cryptotrend"), "application/json")
        if path == "/api/state":
            try:
                with open(self.state_path, "rb") as f:
                    return self._send(200, f.read(), "application/json")
            except FileNotFoundError:
                return self._send(404, b'{"error":"no state yet"}', "application/json")
        self._send(404, b"not found", "text/plain")

    def log_message(self, *a):
        pass


def start(port=8765, open_browser=True, state_path=None, background=True):
    if state_path:
        Handler.state_path = state_path
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Dashboard: {url}", flush=True)
    cached_report("coreport")  # start fetching prices now, so the panels are ready when opened
    cached_report("cryptotrend")
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    if background:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv
    srv.serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    start(a.port, not a.no_browser, background=False)
