"""Loopback-only browser interface. Run with python -m deskcheck.web."""

import argparse
import http.client
import json
import re
import secrets
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import builder, documents, planner, workspace
from .commands import browser_plan
from .github import GitHub, GitHubCLI
from .review import Reviews, direct_action

STATIC = Path(__file__).with_name("static")
FILES = {"/preview.js": ("preview.js", "text/javascript"),
         "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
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
        if path == "/api/plan" and set(body) in ({"request"}, {"request", "attachment"}):
            item = documents.attachment(body["attachment"]) if "attachment" in body else None
            actions = browser_plan(body["request"], self.model, self.model_port, item)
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
                        "SELECT id, title, ext FROM builds ORDER BY rowid DESC LIMIT 20")],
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

    def respond(self, status, data, mime="application/json", *, preview=False, download=None):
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
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
            policy = "sandbox; default-src 'none'; "
        if preview:
            # Generated JavaScript always receives a unique opaque origin.
            policy = ("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; "
                      "style-src 'unsafe-inline'; img-src data: blob:; connect-src 'none'; "
                      "frame-ancestors 'self'; ")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        else:
            policy += "frame-ancestors 'none'; "
        self.send_header("Content-Security-Policy", policy +
                         "base-uri 'none'; form-action 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.respond(404, {})
        match = re.fullmatch(r"/apps/([0-9a-f]{64})(/download|/preview)?", self.path)
        if match:
            with closing(workspace.connect(self.server.db)) as db:
                app = builder.read_build(db, match[1])
            if not app:
                return self.respond(404, {})
            title, ext, data = app
            if match[2] == "/download":
                name = re.sub(r"[^a-zA-Z0-9_-]+", "-", title).strip("-")[:64] or "deskcheck"
                return self.respond(200, data, "application/octet-stream", download=f"{name}.{ext}")
            if ext != "html":
                return self.respond(404, {})
            if match[2] == "/preview":
                bridge = (STATIC / "storage.js").read_bytes()
                # Run our storage adapter before any generated script.
                data = b'<!doctype html><meta charset="utf-8"><script>' + bridge + b"</script>" + data
                return self.respond(200, data, "text/html", preview=True)
            return self.respond(200, (STATIC / "preview.html").read_bytes(), "text/html")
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
            limit = 12 * 1024**2 if self.path == "/api/plan" else 32768
            if not 0 < size <= limit or self.headers.get("Transfer-Encoding"):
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
