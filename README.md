# Deskcheck

A small Python workspace agent that turns plain English into a reviewed plan. Manage tasks, keep searchable notes and publish a selected task as a GitHub issue. A local LLM proposes the plan. Python checks the entire plan, previews each write and waits for a person at the terminal.

**Python 3.10+ · Standard library only · SQLite · Local inference with llama.cpp**

## Try it in a minute

```sh
git clone https://github.com/TechSnail7/deskcheck-agent.git
cd deskcheck-agent
python -m deskcheck --demo
```

The demo uses a fixed plan and a temporary in-memory database. It runs five real operations without credentials or a model. Type each displayed code to accept a change. Press Enter to stop. The database disappears when the demo exits.

## Use natural language

Install [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) and start `llama-server` in a separate terminal. This command downloads a [small Qwen model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) on first use. If you already have the GGUF file, replace the `-hf` argument and its value with `-m path/to/model.gguf`.

```sh
llama-server -hf Qwen/Qwen2.5-0.5B-Instruct-GGUF:Q4_K_M --alias local --host 127.0.0.1 --port 8080 -c 4096 --no-webui
```

From the repository root, try these in order. Use the actual ID returned by the first command if your database already has tasks.

```sh
python -m deskcheck "Add a task to check the onboarding links"
python -m deskcheck "Save a note that Mira owns onboarding review"
python -m deskcheck "Find notes about onboarding"
python -m deskcheck "Complete task 1"
python -m deskcheck "List tasks"
python -m deskcheck "Add a task to review the release and then list tasks"
```

The default database is `~/.deskcheck.sqlite3`. Pass `--db ./project.sqlite3` on each command for a separate board. Use `--port` and `--model` for a different locally hosted model with JSON schema support. Small models can miss steps. Decline an incorrect proposal and issue a simpler request.

| Tool | Effect | Approval |
| --- | --- | --- |
| `add_task` | Store a title and return its ID | Per write |
| `list_tasks` | Show the newest 50 tasks, including completion and issue state | Local read |
| `complete_task` | Mark a task done after showing its ID and title | Per write |
| `save_note` | Save a single line of up to 1,000 characters | Per write |
| `search_notes` | Find up to 50 recent substring matches, ignoring ASCII case | Local read |
| `publish_task` | Create one issue from an existing task title | Explicit flag and terminal confirmation |

## Publish one task to GitHub

Publishing is disabled by default. Create a fine-grained token for **one repository** with [Issues write permission](https://docs.github.com/en/rest/issues/issues#create-an-issue). Enable issues in that repository. Set `DESKCHECK_REPO` to `owner/repo` and load `DESKCHECK_TOKEN` into your shell from a secret manager or a hidden prompt. Keep tokens out of requests, source files and shell history.

For example, in PowerShell 7, substitute your repository and task ID.

```powershell
$env:DESKCHECK_REPO = "owner/repo"
$env:DESKCHECK_TOKEN = Read-Host "GitHub token" -MaskInput
try {
    python -m deskcheck --publish 2 "Publish task 2 to GitHub"
} finally {
    Remove-Item Env:DESKCHECK_TOKEN
}
```

The preview looks like this. The code changes on each attempt.

```text
CREATE GITHUB ISSUE (may be public and notify others) {
  "repository": "owner/repo",
  "task": 2,
  "payload": {
    "title": "Review the release"
  }
}
Type 83c1af to approve, or Enter to stop >
```

Only the title becomes issue content. Confirm the repository, wording and any mentions before typing the code. Piped approvals are refused. No GitHub request happens before approval. A task with a repository but no issue number has an unconfirmed attempt. Check GitHub manually. The agent blocks another attempt on that task to prevent duplicate posts.

## How it works

1. [Planner](deskcheck/planner.py) sends the request and allowed tool schema to a loopback model. It validates all actions before opening the workspace.
2. [Agent](deskcheck/agent.py) displays the plan and gates each write. A rejected action stops the remaining steps. Earlier approved changes remain saved.
3. [Workspace](deskcheck/workspace.py) executes parameterized SQL. [GitHub](deskcheck/github.py) accepts a fixed destination and sends one reviewed issue title.
4. Results go directly to the terminal. Saved text cannot feed instructions back to the model. For a follow-up, use a new request with the ID you saw.

Read the [threat model](THREAT_MODEL.md) for prompt injection, credential handling, failure recovery and remaining risks.

## Tests

```sh
python -m unittest -v
```

Tests run offline with temporary databases and mocked network calls. They cover validation, injection attempts, cancellation, stale approvals, exact GitHub payloads and timeout recovery. To check inference separately, run the natural-language examples above against a local server.

Exit codes are `0` for success, `1` for a declined or empty plan, `2` for an error and `130` for interruption.
