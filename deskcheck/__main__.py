"""Run with python -m deskcheck."""

import argparse
import http.client
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import agent, documents, planner, workspace
from .commands import browser_plan
from .github import GitHub


DEMO = """{"actions":[
    {"tool":"add_task","title":"Check the onboarding links"},
    {"tool":"save_note","text":"Mira owns onboarding review"},
    {"tool":"search_notes","query":"onboarding"},
    {"tool":"complete_task","id":1},
    {"tool":"list_tasks"}
]}"""


def main():
    parser = argparse.ArgumentParser(
        prog="python -m deskcheck", description="Write, build apps and manage files with a local LLM."
    )
    parser.add_argument("request", nargs="?", help="One plain-English request")
    parser.add_argument("--file", type=Path, help="Attach one local input file")
    parser.add_argument("--db", type=Path, default=Path.home() / ".deskcheck.sqlite3")
    parser.add_argument("--model", default="local", help="Local model alias")
    parser.add_argument("--port", type=int, default=8080, help="Local model server port")
    parser.add_argument("--publish", type=int, metavar="ID", help="Allow only this task to be posted")
    parser.add_argument("--demo", action="store_true", help="Try a fixed plan in memory, offline")
    args = parser.parse_args()
    if args.file and (args.demo or args.publish is not None):
        parser.error("Attachments are for local requests only")
    if args.demo:
        if args.request is not None or args.publish is not None:
            parser.error("--demo runs alone")
    elif not args.request or not 1 <= args.port <= 65535:
        parser.error("Provide a request and valid port, or use --demo")
    if args.publish is not None and not 1 <= args.publish <= planner.MAX_ID:
        parser.error("Invalid task ID")

    try:
        github = GitHub.configured() if args.publish is not None else None
        if args.demo:
            print("Offline demo | fixed plan | temporary database")
            actions = planner.parse_plan(DEMO)
        elif args.publish is not None:
            actions = planner.propose(args.request, args.model, args.port, args.publish)
        else:
            item = None
            if args.file:
                if not args.file.is_file() or not 0 < args.file.stat().st_size <= documents.MAX_FILE:
                    raise ValueError("Choose a nonempty input file of up to 8 MB.")
                item = documents.Attachment(args.file.name, args.file.read_bytes())
            actions = browser_plan(args.request, args.model, args.port, item)
        with closing(workspace.connect(":memory:" if args.demo else args.db)) as db:
            if not agent.run(db, actions, github):
                print("Stopped. Earlier approved actions, if any, remain committed.")
                return 1
    except (OSError, http.client.HTTPException):
        print("Cannot reach the local model. Check llama-server and --port.", file=sys.stderr)
        return 2
    except sqlite3.Error:
        print("Workspace error. Check database path, permissions and locks.", file=sys.stderr)
        return 2
    except (ValueError, KeyError, TypeError, IndexError, RecursionError) as error:
        # Never print raw model output, response bodies or request headers.
        reason = str(error) if type(error) is ValueError else "Malformed response."
        print("Stopped:", reason, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrupted. Check task state before trying again.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
