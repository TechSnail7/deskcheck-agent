"""Compile a reviewed app specification into a self-contained, offline HTML file."""

import hashlib
import html
import re
import secrets
from dataclasses import dataclass
from pathlib import Path


SOURCE = Path(__file__).with_name("todo")
COLORS = {"teal": "#126958", "green": "#37733e", "blue": "#295cbd",
          "purple": "#6a46bc", "pink": "#ab3872", "orange": "#ac4717"}


@dataclass(frozen=True)
class AppBuild:
    title: str
    color: str
    dark: bool
    tool = "build_app"

    def fields(self):
        return {"title": self.title, "theme": self.color + (" · dark" if self.dark else " · light"),
                "format": "Standalone HTML with CSS and JavaScript",
                "features": "Add, edit, complete, filter and delete tasks, set priorities and due dates, save locally"}


def requested_app(text):
    """Recognize a build instruction, never a note, quoted example or reminder."""
    if not isinstance(text, str):
        return None
    words = " ".join(text.split()).strip(" .!?")
    prefix = (r"^(?:hey[, ]+)?(?:(?:can|could|would|will) you |i (?:want|need) you to )?"
              r"(?:please )?(?:build|create|make|generate|develop|code|design|write|implement|"
              r"i want|i need|i would like|i'd like)(?: me| for me)? (?:an? |the |my )?")
    match = re.match(prefix, words, re.I)
    if not match:
        return None
    description = words[match.end():]
    if not re.search(r"\bto[ ‐‑-]?do\b", description, re.I):
        return None
    if not re.search(r"\b(?:app(?:lication)?|webapp|website|web app|site)\b", description, re.I):
        return None
    if re.match(r"(?:task|note|issue|reminder|ticket|plan|instructions?|prompt)\b", description, re.I):
        return None
    if re.search(r"\b(?:github|publish|deploy|push|upload|email|send|install|run a command)\b", description, re.I):
        raise ValueError("Ask for a local to-do app on its own. Publishing or deploying apps is unsupported.")
    title = "My to-do list"
    name = re.search(r"""\b(?:called|named|titled) (?:["“]([^"”]+)["”]|(.+?)(?= (?:with|in|using|for me)\b|$))""",
                     description, re.I)
    if name:
        title = (name[1] or name[2]).strip(" '")
        if not 1 <= len(title) <= 60 or not title.isprintable():
            raise ValueError("Choose a printable app name of up to 60 characters.")
        description = description[:name.start()] + description[name.end():]
    color = next((key for key in COLORS if re.search(rf"\b{key}\b", description, re.I)), "teal")
    return AppBuild(title, color, bool(re.search(r"\bdark\b", description, re.I)))


def compile_app(spec):
    """Only escaped display text and fixed settings vary. Scripts are trusted source."""
    template = (SOURCE / "index.html").read_text(encoding="utf-8")
    style = (SOURCE / "style.css").read_text(encoding="utf-8")
    script = (SOURCE / "app.js").read_text(encoding="utf-8")
    return (template.replace("{{css}}", style).replace("{{js}}", script)
            .replace("{{accent}}", COLORS[spec.color])
            .replace("{{mode}}", "dark" if spec.dark else "light")
            .replace("{{storage}}", secrets.token_hex(16))
            .replace("{{title}}", html.escape(spec.title))).encode("utf-8")


def folder(db):
    filename = db.execute("PRAGMA database_list").fetchone()[2]
    if not filename:
        raise ValueError("Building an app requires a file-backed workspace.")
    return Path(filename + ".apps")


def build(db, spec):
    document = compile_app(spec)
    key = hashlib.sha256(document).hexdigest()
    directory = folder(db)
    try:
        directory.mkdir(exist_ok=True)
        path = directory / (key + ".html")
        with path.open("xb") as output:
            output.write(document)
        with db:
            db.execute("INSERT INTO builds (id, title) VALUES (?, ?)", (key, spec.title))
    except OSError:
        raise ValueError("Unable to create the app file beside the workspace database.") from None
    return {"app": key, "title": spec.title}


def read_build(db, key):
    if not re.fullmatch("[a-f0-9]{64}", key):
        return None
    if not db.execute("SELECT 1 FROM builds WHERE id = ?", (key,)).fetchone():
        return None
    try:
        document = (folder(db) / (key + ".html")).read_bytes()
    except OSError:
        return None
    return document if hashlib.sha256(document).hexdigest() == key else None
