"""Local dashboard server: python -m lab.serve [--port 8765]. Serves dashboard/index.html and the lab's state file.
Binds to 127.0.0.1 only, so it is visible on this computer and nowhere else."""
import argparse
import http.server
import os
import threading
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
        pages = {"/": "index.html", "/index.html": "index.html", "/classic": "classic.html"}
        if path in pages:
            with open(os.path.join(ROOT, "dashboard", pages[path]), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if path == "/vendor/three.module.min.js":
            with open(os.path.join(ROOT, "dashboard", "vendor", "three.module.min.js"), "rb") as f:
                return self._send(200, f.read(), "text/javascript; charset=utf-8")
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
