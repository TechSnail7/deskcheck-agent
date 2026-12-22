"""Shared preview and execution logic, plus terminal approval."""

import json
import secrets
import sys

from . import builder, workflow, workspace
from .github import list_repositories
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


READS = {"list_tasks", "list_notes", "search_notes", "reply"}


def preview(db, action, github):
    if action.tool == "list_repos":
        if github is None:
            raise ValueError("Connect GitHub to list repositories.")
        return {"scope": "Repositories accessible to the signed-in GitHub account"}
    fields = action.fields()
    if action.tool == "create_issue":
        if github is None:
            raise ValueError("GitHub publishing is disabled.")
        return {"repository": github.repo, "payload": fields}
    if action.tool in {"complete_task", "publish_task"}:
        row = workspace.task(db, action.value)
        check_text(row["title"], 160)
        if action.tool == "complete_task":
            if row["done"]:
                raise ValueError("Task already complete.")
            fields["title"] = row["title"]
        else:
            if github is None:
                raise ValueError("GitHub publishing is disabled.")
            if row["repo"] is not None:
                raise ValueError("Publication already attempted. Check the task and GitHub.")
            fields = {"repository": github.repo, "task": action.value, "payload": {"title": row["title"]}}
    return fields


def execute(db, action, fields, github):
    if isinstance(action, workflow.Output):
        return action.execute(db)
    if action.tool == "list_repos":
        try:
            return list_repositories(github)
        except Exception:
            raise ValueError("Could not load repositories. Check GitHub sign-in and network access.") from None
    if action.tool == "create_issue":
        try:
            number = github.post_issue(**fields["payload"])
        except Exception:
            raise ValueError("Issue creation unconfirmed. Check GitHub before trying again.") from None
        return {"issue": f"https://github.com/{github.repo}/issues/{number}"}
    if action.tool == "publish_task":
        return workspace.publish(db, github, action.value, fields["payload"]["title"])
    return workspace.execute_local(db, action, fields.get("title"))


def run(db, actions, github=None):
    if not actions:
        print("No supported action proposed. Try a more specific request.")
        return False
    show("Proposed plan", [{"tool": a.tool, **a.fields()} for a in actions])
    for action in actions:
        fields = preview(db, action, github)
        if action.tool not in READS:
            label = "Local change: " + action.tool
            if action.tool == "publish_task":
                if len(actions) != 1:
                    raise ValueError("Publication must be a single action.")
                label = "CREATE GITHUB ISSUE (may be public and notify others)"
            if not approve(label, fields):
                return False
        result = execute(db, action, fields, github)
        if action.tool == "save_file":
            result["file"] = str(builder.folder(db) / (result["id"] + "." + result["ext"]))
        show("Result", result)
    return True
