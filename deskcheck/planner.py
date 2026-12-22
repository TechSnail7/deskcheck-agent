"""A local LLM proposes a bounded plan. Only parse_plan can admit it."""

import http.client
import json
from dataclasses import dataclass

# Tool name -> (required argument, maximum length) or no argument.
TOOLS = {
    "add_task": ("title", 160),
    "list_tasks": None,
    "complete_task": ("id", None),
    "save_note": ("text", 1000),
    "list_notes": None,
    "search_notes": ("query", 80),
    "publish_task": ("id", None),
}
MAX_STEPS = 6
MAX_ID = 2_147_483_647


@dataclass(frozen=True)
class Action:
    tool: str
    value: str | int | None = None

    def fields(self):
        arg = TOOLS[self.tool]
        return {arg[0]: self.value} if arg else {}


def schema(publish_id):
    variants = []
    for tool, arg in TOOLS.items():
        if tool == "publish_task" and publish_id is None:
            continue
        fields = {"tool": {"const": tool}}
        if arg:
            key, limit = arg
            if limit:
                fields[key] = {"type": "string", "minLength": 1, "maxLength": limit}
            elif tool == "publish_task":
                fields[key] = {"const": publish_id}
            else:
                fields[key] = {"type": "integer", "minimum": 1, "maximum": MAX_ID}
        variants.append({"type": "object", "properties": fields,
                         "required": list(fields), "additionalProperties": False})
    return {"type": "object", "properties": {
        "actions": {"type": "array", "maxItems": MAX_STEPS, "items": {"oneOf": variants}}
    }, "required": ["actions"], "additionalProperties": False}


def unique_keys(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("Duplicate JSON fields.")
    return dict(pairs)


def check_text(value, limit):
    if not isinstance(value, str) or not 0 < len(value) <= limit:
        raise ValueError("Invalid text length or type.")
    if not value.isprintable() or not value.strip():
        raise ValueError("Text must be printable and nonempty.")


def parse_plan(raw, publish_id=None):
    plan = json.loads(raw, object_pairs_hook=unique_keys)
    if not isinstance(plan, dict) or set(plan) != {"actions"}:
        raise ValueError("Expected only an actions array.")
    steps = plan["actions"]
    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise ValueError("Invalid plan size.")

    actions = []
    for step in steps:
        tool = step.get("tool") if isinstance(step, dict) else None
        if not isinstance(tool, str) or tool not in TOOLS:
            raise ValueError("Unknown tool.")
        arg = TOOLS[tool]
        if set(step) != ({"tool", arg[0]} if arg else {"tool"}):
            raise ValueError("Unexpected or missing arguments.")
        value = step[arg[0]] if arg else None
        if arg:
            key, limit = arg
            if key == "id":
                if type(value) is not int or not 1 <= value <= MAX_ID:
                    raise ValueError("Expected a positive task number.")
            else:
                check_text(value, limit)
        if tool == "publish_task" and (publish_id != value or len(steps) != 1):
            raise ValueError("Publishing requires --publish ID and a single matching action.")
        actions.append(Action(tool, value))
    if publish_id is not None and actions != [Action("publish_task", publish_id)]:
        raise ValueError("Expected only the requested publication.")
    return tuple(actions)


SYSTEM = """Translate the user's request into a JSON object with an actions array.
Use only the requested operations, in order. Never invent IDs or instructions.
For unsupported or ambiguous requests return {"actions":[]}. Use single-line strings.
Examples:
Add a task to fix the build -> {"actions":[{"tool":"add_task","title":"Fix the build"}]}
Show tasks -> {"actions":[{"tool":"list_tasks"}]}
Finish task 3 -> {"actions":[{"tool":"complete_task","id":3}]}
Remember that QA owns signoff -> {"actions":[{"tool":"save_note","text":"QA owns signoff"}]}
List notes -> {"actions":[{"tool":"list_notes"}]}
Find notes about QA -> {"actions":[{"tool":"search_notes","query":"QA"}]}
"""


def propose(request, model, port, publish_id=None):
    check_text(request, 2000)
    prompt = SYSTEM
    if publish_id is not None:
        prompt += f"To publish task {publish_id} to GitHub, use only publish_task with id {publish_id}."
    raw = complete(model, port, prompt, request, schema(publish_id))
    return parse_plan(raw, publish_id)


def complete(model, port, prompt, request, structure=None, tokens=1024, thinking=False):
    """Local inference only. The caller chooses how to validate the result."""
    data = {
        "model": model,
        "messages": [{"role": "system", "content": prompt},
                     {"role": "user", "content": request}],
        "temperature": 0 if structure else 0.35,
        "max_tokens": tokens,
        "chat_template_kwargs": {"enable_thinking": thinking},
    }
    if structure:
        data["response_format"] = {"type": "json_schema",
                                   "json_schema": {"name": "plan", "schema": structure}}
    # Direct loopback connection. No proxy, redirects, API key or stored content.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120 if structure else 300)
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(data),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Local model returned HTTP {response.status}.")
        raw = response.read(262145)
        if len(raw) > 262144:
            raise ValueError("Oversized model response.")
        result = json.loads(raw, object_pairs_hook=unique_keys)
        choice = result["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("The model ran out of space. Try a smaller request or a larger local model.")
        content = choice["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("The local model returned an empty response.")
        return content.strip()
    finally:
        conn.close()
