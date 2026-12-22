"""Browser requests can propose actions or decide on a saved preview, never both."""

import json
import secrets
import threading
import time
from dataclasses import dataclass

from . import agent, planner, workspace
from .commands import repository_request
from .builder import requested_app


@dataclass(frozen=True)
class IssueDraft:
    """Only the explicit browser form can propose this action."""
    title: str
    body: str
    tool = "create_issue"

    def fields(self):
        return {"title": self.title, "body": self.body}


class Reviews:
    def __init__(self, github=None):
        self.github = github
        self.lock = threading.Lock()
        self.pending = {}

    def start(self, db, actions):
        if not actions:
            raise ValueError("No supported action found. Try a more specific request.")
        return self._advance(db, actions, [])

    def _advance(self, db, actions, results):
        for index, action in enumerate(actions):
            fields = agent.preview(db, action, self.github)
            if action.tool in agent.READS:
                data = agent.execute(db, action, fields, self.github)
                results.append({"tool": action.tool, "data": data, "fields": fields})
                continue

            ticket = secrets.token_urlsafe(32)
            with self.lock:
                now = time.monotonic()
                self.pending = {k: v for k, v in self.pending.items() if v[0] > now}
                if len(self.pending) >= 64:
                    raise ValueError("Too many open reviews. Wait five minutes and try again.")
                self.pending[ticket] = (now + 300, actions[index:], fields)
            return {"results": results, "review": {
                "ticket": ticket, "tool": action.tool, "fields": fields,
                "remaining": [{"tool": a.tool, **a.fields()} for a in actions[index+1:]],
            }}
        return {"results": results}

    def decide(self, db, ticket, approve):
        if type(approve) is not bool or not isinstance(ticket, str):
            raise ValueError("Invalid decision.")
        with self.lock:
            pending = self.pending.pop(ticket, None)
        if not pending or pending[0] <= time.monotonic():
            raise ValueError("This review expired or was already handled. Start a new request.")
        _, actions, fields = pending
        if not approve:
            return {"results": [], "declined": True}
        action = actions[0]
        data = agent.execute(db, action, fields, self.github)
        result = {"tool": action.tool, "data": data, "fields": fields}
        try:
            return self._advance(db, actions[1:], [result])
        except ValueError as exc:
            return {"results": [result], "stopped": str(exc)}


def direct_action(fields):
    """Buttons select one specific action. Model prompts cannot enable publication."""
    if not isinstance(fields, dict):
        raise ValueError("Invalid action.")
    if fields == {"tool": "list_repos"}:
        return (planner.Action("list_repos"),)
    if fields.get("tool") == "create_issue":
        if set(fields) != {"tool", "title", "body"}:
            raise ValueError("Expected only an issue title and description.")
        planner.check_text(fields["title"], 160)
        body = fields["body"]
        if (not isinstance(body, str) or len(body) > 4000
                or any(c != "\n" and not c.isprintable() for c in body)):
            raise ValueError("Use up to 4,000 printable characters and line breaks.")
        return (IssueDraft(fields["title"], body),)
    target = fields.get("id") if fields.get("tool") == "publish_task" else None
    actions = planner.parse_plan(json.dumps({"actions": [fields]}), target)
    if actions[0].tool == "add_task":
        build = requested_app(actions[0].value)
        if build:
            return (build,)
    if actions[0].tool == "add_task" and repository_request(actions[0].value):
        return (planner.Action("list_repos"),)
    return actions
