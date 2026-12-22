"""Route common browser commands before asking the local model to plan."""

import re

from . import planner
from .builder import requested_app


def normalize(text):
    text = " ".join(text.lower().replace("’", "'").split()).strip(" .?!")
    text = re.sub(r"^(?:(?:can|could|would) you )?(?:please )?", "", text)
    return re.sub(r" please$", "", text)


def repository_request(text):
    """Only match a complete listing request. Never infer an issue from it."""
    words = normalize(text)
    return bool(re.fullmatch(
        r"(?:(?:add|create) (?:a )?task to )?"
        r"(?:(?:list|show|get|fetch|display|retrieve|view|give|pull up)(?: me)? |what are )?"
        r"(?:(?:all|of|the|my|our|connected|available) )*"
        r"(?:git ?hub )?(?:repo(?:s|'s)?|repositor(?:y|ies))"
        r"(?: (?:from|on|in|of|for) (?:my |the )?git ?hub(?: account| profile)?)?",
        words,
    ))


def browser_plan(request, model, port):
    planner.check_text(request, 2000)
    build = requested_app(request)
    if build:
        return (build,)
    if repository_request(request):
        return (planner.Action("list_repos"),)

    words = normalize(request)
    listing = re.fullmatch(
        r"(?:(?:list|show|display|get|open|view)(?: me)? )?(?:all )?(?:my |the )?(tasks|notes)",
        words,
    )
    if listing:
        return (planner.Action("list_" + listing[1]),)

    # Keep literal note/task content intact. Compound requests still use the LLM.
    if not re.search(r"\b(?:and then|then|and (?:show|list|add|save|find|complete))\b", words):
        for pattern, tool in [
            (r"(?:save|write|add|take|create) (?:a )?note(?: that)?|remember(?: that)?|write down", "save_note"),
            (r"(?:add|create|make) (?:a )?task(?: to)?", "add_task"),
            (r"(?:find|search)(?: for)? (?:my )?notes (?:about|for|containing|on)", "search_notes"),
        ]:
            match = re.fullmatch(rf"(?:please )?(?:{pattern})(?:\s*:\s*|\s+)(.+)", request.strip(), re.I)
            if match:
                value = match[1].strip()
                planner.check_text(value, planner.TOOLS[tool][1])
                return (planner.Action(tool, value),)

    if re.search(r"\b(?:git ?hub|repos?|repositories|repository|git push)\b", words):
        raise ValueError("Try ‘List my GitHub repos’ or choose New GitHub issue. Code pushes are unsupported.")
    actions = planner.propose(request, model, port)
    if len(actions) == 1 and actions[0].tool == "add_task" and not re.search(
            r"\b(?:tasks?|remind|reminder|to-do list|todo list)\b", words):
        raise ValueError("I can track this as a task, but I can't perform that operation. Choose Add task to save it.")
    return actions
