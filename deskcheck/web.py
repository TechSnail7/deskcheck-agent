"""Loopback-only browser interface. Run with python -m deskcheck.web."""

import argparse
import base64
import hashlib
import http.client
import json
import re
import secrets
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import builder, planner, workspace
from .commands import browser_plan
from .github import GitHub, GitHubCLI
from .review import Reviews, direct_action

STATIC = Path(__file__).with_name("static")
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/style.css": ("style.css", "text/css"), "/hills.svg": ("hills.svg", "image/svg+xml")}


class Server(ThreadingHTTPServer):
    def __init__(self, port, db, model="local", model_port=8080, github=None):
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.csrf = secrets.token_urlsafe(32)
        self.db = db
        self.model = model
        self.model_port = model_port
        self.reviews = Reviews(github)

    def online(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.model_port, timeout=1)
        try:
            conn.request("GET", "/health")
            return conn.getresponse().status == 200
        except (OSError, http.client.HTTPException):
            return False
        finally:
            conn.close()

    def route(self, path, body):
        if not isinstance(body, dict):
            raise ValueError("Expected a JSON object.")
        if path == "/api/plan" and set(body) == {"request"}:
            actions = browser_plan(body["request"], self.model, self.model_port)
        elif path == "/api/action" and set(body) == {"action"}:
            actions = direct_action(body["action"])
        else:
            actions = None
        with closing(workspace.connect(self.db)) as db:
            if actions is not None:
                return self.reviews.start(db, actions)
            if path == "/api/decision" and set(body) == {"ticket", "approve"}:
                return self.reviews.decide(db, **body)
            if path == "/api/board" and not body:
                github = self.reviews.github
                return {
                    "builds": [dict(row) for row in db.execute(
                        "SELECT id, title FROM builds ORDER BY rowid DESC LIMIT 20")],
                    "tasks": workspace.execute_local(db, planner.Action("list_tasks")),
                    "notes": workspace.execute_local(db, planner.Action("list_notes")),
                    "online": self.online(), "model": self.model,
                    "repo": github.repo if github else None,
                }
        raise ValueError("Unknown request or unexpected fields.")


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass  # Keep requests out of logs.

    def respond(self, status, data, mime="application/json", *, app=False, download=False):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        policy = "default-src 'self'; img-src 'self' data:; "
        if app:
            # Allow only the embedded script of the verified build. No network access.
            script = data.split(b"<script>", 1)[1].split(b"</script>", 1)[0]
            digest = base64.b64encode(hashlib.sha256(script).digest()).decode("ascii")
            policy = f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; "
            if download:
                self.send_header("Content-Disposition", 'attachment; filename="todo.html"')
        self.send_header("Content-Security-Policy", policy +
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.respond(404, {})
        match = re.fullmatch(r"/apps/([0-9a-f]{64})(/download)?", self.path)
        if match:
            with closing(workspace.connect(self.server.db)) as db:
                app = builder.read_build(db, match[1])
            if not app:
                return self.respond(404, {})
            return self.respond(200, app, "text/html", app=True, download=bool(match[2]))
        if self.path not in FILES:
            return self.respond(404, {})
        filename, mime = FILES[self.path]
        data = (STATIC / filename).read_bytes()
        if self.path == "/":
            data = data.replace(b"__CSRF__", self.server.csrf.encode())
        self.respond(200, data, mime)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host
                or self.headers.get("Origin") != "http://" + self.server.host
                or self.headers.get("Content-Type") != "application/json"
                or self.headers.get("X-Deskcheck") != self.server.csrf):
            return self.respond(403, {"error": "Request blocked. Reload the page."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 32768 or self.headers.get("Transfer-Encoding"):
                raise ValueError("Invalid request size.")
            body = json.loads(self.rfile.read(size), object_pairs_hook=planner.unique_keys)
            result = self.server.route(self.path, body)
        except (OSError, http.client.HTTPException):
            return self.respond(503, {"error": "Local model unavailable. Try a shortcut or start llama-server."})
        except sqlite3.Error:
            return self.respond(500, {"error": "Workspace unavailable. Check your database."})
        except (ValueError, KeyError, TypeError, IndexError, RecursionError) as exc:
            message = str(exc) if type(exc) is ValueError else "Invalid request or model response."
            return self.respond(400, {"error": message})
        self.respond(200, result)


def main():
    parser = argparse.ArgumentParser(prog="python -m deskcheck.web")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--model-port", type=int, default=8080)
    parser.add_argument("--model", default="local")
    parser.add_argument("--db", type=Path, default=Path.home() / ".deskcheck.sqlite3")
    auth = parser.add_mutually_exclusive_group()
    auth.add_argument("--github", action="store_true", help="Use DESKCHECK_REPO and DESKCHECK_TOKEN")
    auth.add_argument("--github-cli", metavar="OWNER/REPO", help="Use the signed-in GitHub CLI")
    args = parser.parse_args()
    github = GitHub.configured() if args.github else None
    if args.github_cli:
        github = GitHubCLI(args.github_cli)
    with Server(args.port, args.db, args.model, args.model_port, github) as server:
        print(f"Deskcheck is running at http://{server.host}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
