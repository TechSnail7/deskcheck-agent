"""Trusted execution loop. Model output cannot answer the terminal prompt."""

import json
import secrets
import sys

from . import workspace
from .planner import check_text


def show(label, data):
    # Escape control characters, bidi overrides and terminal escape sequences.
    print(label, json.dumps(data, ensure_ascii=True, indent=2))


def approve(operation, preview):
    show(operation, preview)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return False
    code = secrets.token_hex(3)
    try:
        return input(f"Type {code} to approve, or Enter to stop > ") == code
    except EOFError:
        return False


def run(db, actions, github=None):
    if not actions:
        print("No supported action proposed. Try a more specific request.")
        return False
    show("Proposed plan", [{"tool": a.tool, **a.fields()} for a in actions])
    for action in actions:
        fields = action.fields()
        if action.tool == "publish_task":
            if github is None or len(actions) != 1:
                raise ValueError("Publication disabled.")
            row = workspace.task(db, action.value)
            if row["repo"] is not None:
                raise ValueError("Publication already attempted. Check the task and GitHub.")
            title = row["title"]
            check_text(title, 160)
            preview = {"repository": github.repo, "task": action.value, "payload": {"title": title}}
            if not approve("CREATE GITHUB ISSUE (may be public and notify others)", preview):
                return False
            result = workspace.publish(db, github, action.value, title)
        else:
            if action.tool == "complete_task":
                fields["title"] = workspace.task(db, action.value)["title"]
            if action.tool not in {"list_tasks", "search_notes"}:
                if not approve("Local change: " + action.tool, fields):
                    return False
            result = workspace.execute_local(db, action, fields.get("title"))
        show("Result", result)
    return True
