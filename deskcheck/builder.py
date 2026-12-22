"""Package model output as a standalone app or a source archive. Never run it here."""

import ast
import hashlib
import io
import re
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath

APP_PROMPT = """Implement exactly the user's requested web app as one self-contained file.
Return ONLY <!doctype html><html>... through </html>, with an inline style block
and ONE vanilla JS script at the end of body. Work offline. No external resources.
Prioritize correct functionality. First identify every required user interaction
and make each one obvious and usable. Use a small number of labeled controls.
Keep the implementation compact. No extra features, history panels, settings or
decorative buttons. Prefer simple DOM APIs and addEventListener. Use textContent
for user input. Use localStorage for persistent user records, if applicable.
Avoid forms, imports, eval, modals, navigation, network calls and external URLs.
Use elegant responsive CSS, clear typography, strong contrast and spacing.
Check every referenced element id and handler. No instructions or code fences."""

PROJECT_PROMPT = """Create a small complete source project for the requested runtime.
Return ONLY files in this exact format. Every file starts on its own line with
=== FILE: relative/path.ext ===
followed by the entire file contents. No Markdown fences. Include README.md with
dependencies, run instructions and limitations. Include the actual implementation.
Start with the implementation file. Write README.md LAST. Use simple portable names. No credentials, binaries, generated dependencies or build outputs.
Prefer a few small working files. Do not claim the code was run."""


def app_bytes(source):
    start = re.search(r"<!doctype html\s*>|<html\b", source, re.I)
    end = source.lower().rfind("</html>")
    if not start or end < start.start():
        raise ValueError("The model didn't produce a complete HTML file. Try a smaller app.")
    html = source[start.start():end + 7]
    if not re.search(r"<body\b", html, re.I) or not re.search(r"</body\s*>", html, re.I):
        raise ValueError("The model returned incomplete HTML. Try regenerating the app.")
    # Additional offline defaults for the downloaded file. The preview has a
    # separate HTTP sandbox that generated markup cannot remove.
    policy = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; base-uri 'none'; form-action 'none'">"""
    head = re.search(r"<head\b[^>]*>", html, re.I)
    pos = head.end() if head else start.end() - start.start()
    return (html[:pos] + policy + html[pos:]).encode()


def unfence(content):
    content = content.strip("\r\n")
    match = re.fullmatch(r"```[^\n]*\n(.*)\r?\n```[ \t]*", content, re.S)
    return match[1] if match else content


def project_bytes(source):
    parts = re.split(r"(?im)^===\s*FILE:\s*([^\r\n]+?)\s*===[ \t]*\r?$", source)
    files = {}
    if not 1 <= len(parts) // 2 <= 32:
        raise ValueError("The model didn't produce a usable project file list. Try a smaller project.")
    for name, content in zip(parts[1::2], parts[2::2]):
        path = PurePosixPath(name)
        if (not re.fullmatch(r"[a-zA-Z0-9_@./+-]{1,140}", name)
                or path.is_absolute() or name != str(path) or name.lower() in files
                or any(p.startswith(".") or p.endswith(".") or PureWindowsPath(p).is_reserved()
                       for p in path.parts) or not path.parts or not content.strip()):
            raise ValueError("Unsafe, duplicate or empty project file. Please regenerate.")
        content = unfence(content)
        if name.lower().endswith(".py"):
            try:
                ast.parse(content)
            except SyntaxError:
                raise ValueError("Invalid Python syntax in generated source. Try regenerating.") from None
        files[name.lower()] = (name, content + "\n")
    if all(name.endswith((".md", ".txt")) for name in files):
        raise ValueError("Only documentation was returned. Try a smaller implementation.")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for name, content in files.values():
            output.writestr(name, content)
    return archive.getvalue()


def folder(db):
    filename = db.execute("PRAGMA database_list").fetchone()[2]
    if not filename:
        raise ValueError("Saving a file requires a file-backed workspace.")
    return Path(filename + ".apps")


def save(db, title, ext, data):
    if not data or len(data) > 32 * 1024 * 1024 or not re.fullmatch("[a-z0-9]{1,8}", ext):
        raise ValueError("Invalid or oversized output file.")
    key = hashlib.sha256(ext.encode() + b"\0" + data).hexdigest()
    path = folder(db) / f"{key}.{ext}"
    try:
        path.parent.mkdir(exist_ok=True)
        try:
            with path.open("xb") as output:
                output.write(data)
        except FileExistsError:
            if path.read_bytes() != data:
                raise ValueError("The existing file has changed. It was left untouched.")
        with db:
            db.execute("INSERT OR IGNORE INTO builds (id, title, ext) VALUES (?, ?, ?)",
                       (key, title, ext))
    except OSError:
        raise ValueError("Unable to save the file beside the workspace database.") from None
    return {"id": key, "title": title, "ext": ext}


def read_build(db, key):
    if not re.fullmatch("[a-f0-9]{64}", key):
        return None
    row = db.execute("SELECT title, ext FROM builds WHERE id = ?", (key,)).fetchone()
    if not row or not re.fullmatch("[a-z0-9]{1,8}", row["ext"]):
        return None
    ext = row["ext"]
    try:
        data = (folder(db) / f"{key}.{ext}").read_bytes()
    except OSError:
        return None
    if hashlib.sha256(ext.encode() + b"\0" + data).hexdigest() == key:
        return row["title"], ext, data
    # Preserve existing HTML links from the original builder.
    if ext == "html" and hashlib.sha256(data).hexdigest() == key:
        return row["title"], ext, data
    return None
