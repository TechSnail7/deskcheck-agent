"""Local tools and the persistent publication guard."""

import sqlite3


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0,
            repo TEXT,
            issue INTEGER
        );
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY,
            text TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS builds (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            ext TEXT NOT NULL DEFAULT 'html'
        );
    """)
    # Older workspaces contain standalone HTML builds without an extension column.
    if "ext" not in {row["name"] for row in db.execute("PRAGMA table_info(builds)")}:
        with db:
            db.execute("ALTER TABLE builds ADD COLUMN ext TEXT NOT NULL DEFAULT 'html'")
    return db


def task(db, task_id):
    row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise ValueError("Task does not exist. List tasks to check its ID.")
    return dict(row)


def execute_local(db, action, expected_title=None):
    value = action.value
    with db:
        if action.tool == "add_task":
            row = db.execute("INSERT INTO tasks(title) VALUES (?)", (value,))
            return {"added_task": row.lastrowid}
        if action.tool == "list_tasks":
            rows = db.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 50")
            return [dict(row) for row in rows]
        if action.tool == "complete_task":
            result = db.execute("""
                UPDATE tasks SET done = 1 WHERE id = ? AND title = ? AND done = 0
            """, (value, expected_title))
            if not result.rowcount:
                raise ValueError("Task changed, missing or already complete.")
            return {"completed_task": value}
        if action.tool == "save_note":
            row = db.execute("INSERT INTO notes(text) VALUES (?)", (value,))
            return {"saved_note": row.lastrowid}
        if action.tool == "list_notes":
            return [dict(row) for row in db.execute("SELECT * FROM notes ORDER BY id DESC LIMIT 50")]
        if action.tool == "search_notes":
            rows = db.execute("""
                SELECT * FROM notes WHERE instr(lower(text), lower(?)) > 0
                ORDER BY id DESC LIMIT 50
            """, (value,))
            return [dict(row) for row in rows]
    raise ValueError("Unsupported local tool.")


def publish(db, github, task_id, title):
    # Commit a claim BEFORE the request. A crash or timeout must not permit
    # another process to blindly retry a possibly successful POST.
    with db:
        claim = db.execute("""
            UPDATE tasks SET repo = ?
            WHERE id = ? AND title = ? AND repo IS NULL
        """, (github.repo, task_id, title))
        if claim.rowcount != 1:
            raise ValueError("Task changed or publication already claimed.")
    try:
        number = github.post_issue(title)
        with db:
            db.execute("UPDATE tasks SET issue = ? WHERE id = ?", (number, task_id))
    except Exception:
        raise ValueError("Publication unconfirmed. Check GitHub. Automatic retry blocked.") from None
    return {"issue": f"https://github.com/{github.repo}/issues/{number}"}
