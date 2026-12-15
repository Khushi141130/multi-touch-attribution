"""Local web dashboard for the attribution results.

    python serve.py                  # http://127.0.0.1:8765 (runs the pipeline first if there are no results)
    python serve.py --refresh        # re-run the pipeline before serving
    python serve.py --port 9000      # another port
    python serve.py --open           # also open the browser

Routes:
    /            the dashboard
    /run?budget=20000&users=500000&seed=42   re-run the pipeline, then show the dashboard
    /health      returns "ok"
    anything else  files from outputs/ (charts, tables, summary.md)

The server only listens on this computer (127.0.0.1). Stop it with Ctrl+C.
"""

from __future__ import annotations

import argparse
import errno
import sys
import threading
import webbrowser
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from mta.config import ConfigError, load_scenario  # noqa: E402
from mta.dashboard import render  # noqa: E402
from mta.pipeline import run  # noqa: E402

CONFIG = ROOT / "config" / "ecommerce.yaml"
OUT = ROOT / "outputs"
RUN_LOCK = threading.Lock()
LIMITS = {"users": (1_000, 2_000_000), "budget": (100, 100_000_000), "seed": (0, 2**32 - 1)}


def run_pipeline(users: int, seed: int | None, budget: float | None) -> None:
    sc = load_scenario(CONFIG)
    with RUN_LOCK:
        run(sc, n_users=users, seed=seed, budget=budget, out_dir=OUT, verbose=True)


def _int_param(q: dict, name: str, default):
    raw = q.get(name, [""])[0].strip()
    if raw == "":
        return default
    value = float(raw)
    lo, hi = LIMITS[name]
    if not lo <= value <= hi:
        raise ValueError(f"{name} must be between {lo:,} and {hi:,}")
    return value


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quieter log: one line per page or run, no static files
        if not self.path.startswith(("/charts/", "/favicon")):
            sys.stderr.write(f"  {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}\n")

    def _send_html(self, body: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _dashboard(self, error: str | None = None) -> None:
        try:
            self._send_html(render(OUT, error=error))
        except FileNotFoundError:
            self._send_html(
                "<p>No results yet. Run <code>python run.py</code> or open <a href='/run'>/run</a>.</p>",
                HTTPStatus.SERVICE_UNAVAILABLE,
            )

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ("/", "/index.html"):
            return self._dashboard()
        if url.path == "/health":
            data = b"ok"
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if url.path == "/run":
            q = parse_qs(url.query)
            try:
                users = int(_int_param(q, "users", 500_000))
                seed_v = _int_param(q, "seed", 42)
                budget = _int_param(q, "budget", None)
                run_pipeline(users, int(seed_v), budget)
            except (ValueError, ConfigError) as e:
                return self._dashboard(error=f"Could not run: {e}")
            except Exception as e:  # keep the server up and show what went wrong
                return self._dashboard(error=f"The run failed: {type(e).__name__}: {e}")
            self.send_response(HTTPStatus.SEE_OTHER)
            self.send_header("Location", "/")
            self.end_headers()
            return
        return super().do_GET()


def make_server(host: str, port: int, tries: int = 20) -> ThreadingHTTPServer:
    handler = partial(Handler, directory=str(OUT))
    for p in range(port, port + tries):
        try:
            return ThreadingHTTPServer((host, p), handler)
        except OSError as e:
            if e.errno != errno.EADDRINUSE:
                raise
            print(f"Port {p} is busy, trying {p + 1}...")
    raise SystemExit(f"No free port between {port} and {port + tries - 1}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Serve the attribution dashboard.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--users", type=int, default=500_000, help="shoppers for the first run (default 500000)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--refresh", action="store_true", help="re-run the pipeline before serving")
    ap.add_argument("--open", action="store_true", help="open the dashboard in the browser")
    args = ap.parse_args(argv)

    try:
        if args.refresh or not (OUT / "run_info.json").exists():
            print("Running the pipeline first (about 15 seconds for 500,000 shoppers)...")
            run_pipeline(args.users, args.seed, None)
    except ConfigError as e:
        print(f"Config error: {e}", file=sys.stderr)
        return 2

    server = make_server(args.host, args.port)
    url = f"http://{args.host}:{server.server_address[1]}"
    print(f"\nDashboard running at {url}\nPress Ctrl+C to stop.\n", flush=True)
    if args.open:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
