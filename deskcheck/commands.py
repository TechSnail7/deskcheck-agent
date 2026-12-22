"""Route common browser commands before asking the local model to plan."""

import re

from . import planner, workflow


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


def browser_plan(request, model, port, item=None):
    if (not isinstance(request, str) or not 0 < len(request) <= 12000 or not request.strip()
            or any(c not in "\r\n\t" and not c.isprintable() for c in request)):
        raise ValueError("Use 1 to 12,000 printable characters.")
    if item:
        return (workflow.generate(request, model, port, item),)
    if repository_request(request):
        return (planner.Action("list_repos"),)

    words = normalize(request)
    if (re.match(r"^(?:build|create|develop|code|make|design|write|generate|implement) ", words)
            and re.search(r"\b(?:app|application|website|tool|dashboard|game|program|tracker|manager)\b", words)
            and not re.match(r"^(?:create|make) (?:a )?task (?:to |for )", words)):
        return (workflow.generate(request, model, port),)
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

    if re.search(r"\b(?:push|publish|deploy|upload|post|send|file an? issue)\b.*\b(?:git ?hub|repo(?:sitory)?)\b", words):
        raise ValueError("Code pushes are unavailable. For issues use New GitHub issue and review the draft.")

    # Only explicit workspace requests may propose database changes. The general
    # writing/building path cannot invoke a task, note, GitHub or shell action.
    if re.search(r"^(?:remember\b|(?:add|save|list|show|find|search|complete|finish|mark|close|create) (?:a |the |my |all )?(?:tasks?|notes?)\b)", words):
        actions = planner.propose(request, model, port)
        if any(a.tool == "add_task" for a in actions) and not re.search(r"\btasks?\b", words):
            raise ValueError("Please specify the workspace action you want.")
        return actions
    return (workflow.generate(request, model, port),)
