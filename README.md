# Deskcheck

**[Open the live demo](https://deskcheck-demo.vercel.app/)** · [Threat model](THREAT_MODEL.md)

## Browser demo

Use the same prompt box for different kinds of work. Try “Build a flashcard app for studying Spanish”, “Draft an invitation to our product launch” or attach a Word file and ask “Convert this DOCX to PDF”. Approve each file before saving it. Click the application title to try an isolated preview.

The public site uses Gemini through a Vercel Function and Vercel AI Gateway. Visitors do not need a model download, GPU or API key. Before a cloud request, review the prompt and any extracted document text. Approving sends that content to Vercel and Google. Do not submit confidential material. File saving requires separate approval.

Tasks, notes, public repository lookups and text-only DOCX-to-PDF conversion work without an AI model. Ask “List repos for octocat” to choose an account. Tasks and notes use local browser storage. Save downloads before reloading. Browser previews use temporary storage. The public version disables private GitHub access and issue publishing. Use the Python version for those integrations, native Word export and additional file formats.

### Rebuild the hosted version

From the repository root, run the following commands with Node.js 22.13+ or 24.

```sh
cd hosted
npm ci --ignore-scripts
npm run build
npm test
```

Deploy from `hosted/dist` with `npx vercel deploy --prod`. The build includes a Node.js function under `api/generate.js`. The function uses the Vercel project's OIDC identity or a server-side `AI_GATEWAY_API_KEY`. Do not add keys to the browser or repository. AI Gateway usage draws on the deployment owner's credits. Monitor usage and configure a project budget before sharing widely.

## Local Python version

Ask Deskcheck to build an app, draft content, work with a file or manage your workspace. It runs a local language model and keeps approvals in the browser. A request to create something produces an answer or a file. Saving a reminder and publishing an issue are separate actions.

## Run locally

Use Python 3.10+ and a recent [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) server with JSON schema support. Start the model in one terminal. This example downloads [Qwen3.5 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) on first use. Use a stronger coding model if your hardware permits.

```sh
llama-server -hf unsloth/Qwen3.5-2B-GGUF:Q4_K_M --alias local --host 127.0.0.1 --port 8080 -c 16384 -np 1 --no-webui
```

In another terminal run the following commands.

```sh
git clone https://github.com/TechSnail7/deskcheck-agent.git
cd deskcheck-agent
python -m pip install -r requirements.txt
python -m deskcheck.web
```

Open [Deskcheck](http://127.0.0.1:8765/). Type into the main box and press Enter. Shift+Enter adds a line. Attach one file or drop it into the box. Only use documents you trust. Review the generated content before saving. Approvals expire in five minutes and declining stops the remaining steps. Use Ctrl+C to stop the server.

## What to ask

| Request | Result |
| --- | --- |
| Build an interactive study timer with start, pause and reset | Model-generated HTML, CSS and JavaScript with an isolated browser preview |
| Make a Python command-line tool to count word frequencies. Include a README. | Downloadable ZIP of source files |
| Draft a polite request to reschedule a meeting | Text in chat. Nothing is sent. |
| Write a welcome letter as a Word document | Reviewable draft and a DOCX download |
| Convert this Word document to PDF | Attach a DOCX and approve a local conversion |
| Summarize this in three bullets | Attach a PDF, DOCX or plain text file for the local model |
| Add a task to review the release and then list tasks | Reviewed task update followed by a local read |
| Save a note that Mira owns the release | Searchable note stored in SQLite |

The model chooses the output and writes the content for each request. No individual app templates are needed. For a revision, attach the previous HTML or document and describe the desired changes and output. Requests are independent. Generated files appear under **Generated files** with links to the latest 20. The database defaults to `~/.deskcheck.sqlite3` and files live beside it in a directory ending in `.apps`. Use `--db ./project.sqlite3` for another workspace. Use `--model-port` and `--model` to select a different loopback model.

### Practical limits

- Generation can take minutes. Small models can misunderstand requests or produce broken code. Test the result. Server, native and multi-file projects are source downloads. Deskcheck does not install dependencies, run project code on your machine or deploy services.
- Attachments are limited to 8 MB. Model-assisted rewrites take up to 18,000 characters including the request. PDF input needs selectable text. Older DOC files must first be saved as DOCX.
- Format-only conversion works offline for supported documents and still images. On Windows with Microsoft Word installed, DOCX to PDF uses Word. Otherwise the fallback exports text and may lose layout or images. Text output includes TXT, Markdown, CSV and JSON. PNG, JPEG and WebP can be converted to one another or PDF. Still images are flattened to RGB.
- Task and note shortcuts also work without a model. Activity lasts for the tab session. Preview storage is scoped to each app and separate from downloads. Existing to-do files remain accessible, but earlier browser state may need to be re-entered.

### Terminal examples

```sh
python -m deskcheck "Build a budget calculator"
python -m deskcheck --file letter.docx "Convert this to PDF"
python -m deskcheck "List tasks"
python -m deskcheck --demo
```

Use `--port` to change the CLI model port. The demo runs a fixed plan in memory. Terminal approvals require an interactive prompt.

## Browse GitHub repositories and create issues

Publishing is disabled by default. Enable issues in the target repository and use one of these sign-in options.

**GitHub CLI** — If you already use `gh`, check your active account with `gh auth status`. Replace `owner/repo` with your destination and run `python -m deskcheck.web --github-cli owner/repo`. This uses your existing GitHub CLI session, which may have wider permissions than Deskcheck needs.

**Dedicated token** — For least privilege, create a fine-grained token for **one repository** with [Issues write permission](https://docs.github.com/en/rest/issues/issues#create-an-issue). Set `DESKCHECK_REPO` to `owner/repo` and load `DESKCHECK_TOKEN` from a secret manager or hidden prompt. Run `python -m deskcheck.web --github`. Keep tokens out of requests, source files and shell history.

**Read repositories** — Choose **List repos** or type “list all the repo from my github” in the Agent tab. Choose **Approve & list** to retrieve a searchable list with links and visibility labels. This uses [GitHub's authenticated repository list](https://docs.github.com/en/rest/repos/repos#list-repositories-for-the-authenticated-user), including accessible organization and collaborator repositories. A restricted token only lists repositories it can access. The lookup creates no tasks or issues. A repository-list command entered via Add task also opens this read-only review.

**Create issues** — Open the Agent tab, choose **New GitHub issue**, type a title and optional description, then choose **Review issue**. Check the repository and all text before clicking **Approve & publish**. A successful submission returns an issue link. Declining leaves your draft available until you reload or publish. The form works without a model and creates no local task. You can also click **Create issue** beside an existing task to post just its title. Natural-language requests cannot enable either publishing operation.

Each review can be used once. If the connection drops or a result is unconfirmed, check the repository before creating a new draft to avoid duplicates.

**CLI** — In PowerShell 7, substitute your repository and task ID.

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

1. [Commands](deskcheck/commands.py) route explicit workspace operations. The [general workflow](deskcheck/workflow.py) selects an output, optionally extracts input, generates content and hands it to the [packager](deskcheck/builder.py) or [document codecs](deskcheck/documents.py).
2. [Agent](deskcheck/agent.py) prepares the preview and executes approved actions. The [web server](deskcheck/web.py) stores [single-use reviews](deskcheck/review.py) in memory. A rejected action stops the remaining steps. Earlier approved changes remain saved.
3. [Workspace](deskcheck/workspace.py) executes parameterized SQL. [GitHub](deskcheck/github.py) sends reviewed issue content to the configured destination.
4. Only explicit user inputs enter generation. Model answers and file content never become executable workspace instructions.

Read the [threat model](THREAT_MODEL.md) for prompt injection, credential handling, failure recovery and remaining risks.

## Tests

```sh
python -m unittest -v
```

Tests run offline with temporary databases and mocked network calls. They cover validation, injection attempts, cancellation, stale approvals, exact GitHub payloads and timeout recovery. To check inference separately, run the natural-language examples above against a local server.

Exit codes are `0` for success, `1` for a declined or empty plan, `2` for an error and `130` for interruption.
