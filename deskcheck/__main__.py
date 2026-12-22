"""Run with python -m deskcheck."""

import argparse
import http.client
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import agent, builder, planner, workspace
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
        prog="python -m deskcheck", description="Manage local tasks and notes with a local LLM."
    )
    parser.add_argument("request", nargs="?", help="One plain-English request")
    parser.add_argument("--db", type=Path, default=Path.home() / ".deskcheck.sqlite3")
    parser.add_argument("--model", default="local", help="Local model alias")
    parser.add_argument("--port", type=int, default=8080, help="Local model server port")
    parser.add_argument("--publish", type=int, metavar="ID", help="Allow only this task to be posted")
    parser.add_argument("--demo", action="store_true", help="Try a fixed plan in memory, offline")
    args = parser.parse_args()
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
        elif args.publish is None and (build := builder.requested_app(args.request)):
            actions = (build,)
        else:
            actions = planner.propose(args.request, args.model, args.port, args.publish)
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
