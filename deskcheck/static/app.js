"use strict";
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const paths = {
  clip: "m20 12-8 8a6 6 0 0 1-8.5-8.5l9-9a4 4 0 1 1 5.7 5.7l-9.1 9.1a2 2 0 1 1-2.8-2.8l8.5-8.5",
  repo: "M5 3h14v18H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM3 19a2 2 0 0 1 2-2h14M8 3v8l3-2 3 2V3",
  issue: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  spark: "M10 3Q10 12 1 13Q10 14 10 23Q11 14 20 13Q11 12 10 3Z M19 1V7M16 4H22",
  task: "M20 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h10M8 11l4 4L22 4",
  note: "M5 3h14a2 2 0 0 1 2 2v10l-6 6H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM15 21v-6h6M8 8h8M8 12h4",
  history: "M3 11a9 9 0 1 1 2 7M3 4v7h6M12 7v5l3 2",
  gear: "M10 2h4l.7 2.5 2 1.1 2.5-.6 2 3.5-1.7 2v3l1.7 2-2 3.5-2.5-.6-2 1.1L14 22h-4l-.7-2.5-2-1.1-2.5.6-2-3.5 1.7-2v-3l-1.7-2 2-3.5 2.5.6 2-1.1Z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
  shield: "M12 2l8 3v7q0 6-8 10-8-4-8-10V5zM8.5 12l2.5 2.5 5-5",
  send: "M21.5 2.5 3 10l7.5 3.5L14 21zM10.5 13.5l11-11",
  plusBox: "M6 3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3V6q0-3 3-3M12 8v8M8 12h8",
  pen: "M13 4H5q-2 0-2 2v13q0 2 2 2h13q2 0 2-2v-8M17 4l3 3M10 11l9-9 3 3-9 9-4 1Z",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
  list: "M3 6l1.5 1.5L7 4M10 6h11M3 13l1.5 1.5L7 11M10 13h11M3 20l1.5 1.5L7 18M10 20h11",
  sync: "M20 11a8 8 0 0 0-14-4L3 10M3 5v5h5M4 13a8 8 0 0 0 14 4l3-3M21 19v-5h-5",
  close: "M6 6l12 12M18 6 6 18",
  arrow: "M4 12h16M14 6l6 6-6 6",
  circle: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0",
  check: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6",
};
const labels = {
  cloud_request: "Send to cloud AI?",
  save_file: "Save a new file",
  reply: "Local answer",
  add_task: "Add task",
  save_note: "Save note",
  complete_task: "Complete task",
  list_tasks: "List tasks",
  list_notes: "List notes",
  list_repos: "List GitHub repositories",
  search_notes: "Find notes",
  publish_task: "Create GitHub issue",
  create_issue: "Create GitHub issue",
};
const modes = {
  add_task: ["title", 160, "What needs to be done?"],
  save_note: ["text", 1000, "Write a note to save…"],
  search_notes: ["query", 80, "What would you like to find?"],
};
function el(tag, cls = "", text = "") {
  const node = document.createElement(tag);
  node.className = cls;
  node.textContent = text;
  return node;
}
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", paths[name]);
  svg.append(path);
  const attrs = {
    viewBox: "0 0 24 24",
    width: 19,
    height: 19,
    fill: "none",
    stroke: "currentColor",
    "stroke-width": 1.85,
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "aria-hidden": "true",
  };
  for (const [key, value] of Object.entries(attrs)) svg.setAttribute(key, value);
  return svg;
}
function button(text, cls, click, symbol) {
  const item = el("button", cls, text);
  item.type = "button";
  item.onclick = click;
  if (symbol) item.prepend(icon(symbol));
  return item;
}
function iconButton(label, symbol, click) {
  const item = button("", "iconBtn", click, symbol);
  item.title = label;
  item.setAttribute("aria-label", label);
  return item;
}
$$("[data-icon]").forEach((node) => node.prepend(icon(node.dataset.icon)));

let board = { tasks: [], notes: [] },
  activity = [],
  mode = "",
  busy = false,
  review,
  toastTimer;
let receipts = [];
let attachedFile = null;
const input = $("#request"),
  response = $("#response"),
  dialog = $("#review");
const page = () =>
  ["tasks", "notes", "activity"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "agent";
function toast(message) {
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#toast").hidden = true), 3500);
}
const hosted = typeof demoRequest === "function";
async function api(endpoint, data = {}) {
  if (hosted) return demoRequest(endpoint, data);
  const res = await fetch("/api/" + endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Deskcheck": $("meta[name=csrf]").content },
    body: JSON.stringify(data),
  });
  const payload = await res.json();
  if (!res.ok) throw new Error(payload.error || "Request failed.");
  return payload;
}
async function refresh() {
  board = await api("board");
  $("#newIssue").hidden = !board.repo;
  $("#repos").hidden = !board.repo && !hosted;
  if (!mode) input.placeholder = promptHint();
  $("#status").classList.toggle("online", board.online);
  $("#status span").textContent = hosted ? "Cloud AI" : board.online ? "Model online" : "Model offline";
  render();
}
function promptHint() {
  return attachedFile ? "What would you like me to do with this file?" : "Describe what you want to create or change…";
}
function setMode(next) {
  if (next && attachedFile) return toast("Remove the attachment to use a workspace shortcut.");
  mode = next;
  const [key, limit, hint] = modes[next] || ["", 12000, promptHint()];
  $("#mode").hidden = !next;
  if (next)
    $("#mode").replaceChildren(
      labels[next],
      iconButton("Use natural language", "close", () => setMode("")),
    );
  input.placeholder = hint;
  input.maxLength = limit;
  $("#send span").textContent = !next ? "Send" : key === "query" ? "Find" : "Review";
  $$("[data-mode]").forEach((b) => b.classList.toggle("active", b.dataset.mode === next));
  if (page() !== "agent") location.hash = "agent";
  requestAnimationFrame(() => input.focus());
}
function row(kind, item, controls = true) {
  const node = el("div", "entry");
  const body = el("div", "body");
  if (kind === "tasks") {
    const title = el("span", item.done ? "done" : "", item.title);
    const status = item.done ? "Completed" : "Open";
    body.append(title, el("small", "", "Task #" + item.id + " · " + status));
    if (!item.done && controls)
      node.append(
        iconButton("Complete task " + item.id, "circle", () =>
          submit("action", { action: { tool: "complete_task", id: item.id } }),
        ),
      );
    else node.append(icon(item.done ? "check" : "circle"));
    node.append(body);
    if (item.repo)
      body.append(
        el("small", "", item.repo + (item.issue ? " #" + item.issue : " · Publication unconfirmed")),
      );
    else if (board.repo && controls)
      node.append(
        button("Create issue", "publish", () =>
          submit("action", { action: { tool: "publish_task", id: item.id } }),
        ),
      );
  } else if (kind === "notes") {
    body.append(item.text, el("small", "", "Note #" + item.id));
    node.append(icon("note"), body);
  } else {
    body.append(item.name, el("small", "", item.when + " · " + item.state));
    node.append(icon("history"), body);
  }
  return node;
}
function illustration(tasks) {
  const art = el("div");
  // Static artwork only. User and model output always go through textContent.
  const paper = tasks
    ? '<rect x="30" y="14" width="48" height="62" rx="7" fill="#c3b7ff" stroke="#9680e4"/><rect x="35" y="19" width="38" height="50" rx="4" fill="#fff"/><rect x="44" y="10" width="20" height="10" rx="4" fill="#9678f3"/><path d="M50 33h16M50 44h16M50 55h9" stroke="#cfc4f5" stroke-width="3"/><path d="m40 32 2 2 4-5m-6 14 2 2 4-5m-6 14 2 2 4-5" stroke="#8761ea" stroke-width="2" fill="none"/><circle cx="73" cy="62" r="13" fill="#795be7" stroke="white" stroke-width="2"/><path d="m67 62 4 4 8-9" fill="none" stroke="white" stroke-width="2.6"/>'
    : '<rect x="33" y="15" width="47" height="61" rx="6" fill="#edaa48"/><rect x="33" y="12" width="45" height="61" rx="6" fill="#ffdf9e" stroke="#f9bf62"/><path d="M41 12v61" stroke="#efb350" stroke-width="2"/><path d="M30 24h6m-6 11h6m-6 11h6m-6 11h6" stroke="#bf884c" stroke-width="3"/><path d="M48 28h22M48 36h19M48 44h11" stroke="#fff" stroke-width="3"/><g transform="rotate(27 74 52)"><rect x="69" y="27" width="10" height="40" rx="3" fill="#ee9d47"/><path d="M69 65h10l-5 10z" fill="#b77040"/><path d="M69 33h10" stroke="#fff1d2" stroke-width="4"/></g>';
  const color = tasks ? "#b1a0ef" : "#edb766";
  art.innerHTML =
    '<svg viewBox="0 0 110 90" aria-hidden="true" stroke-linecap="round"><ellipse cx="54" cy="77" rx="38" ry="5" fill="' +
    color +
    '" opacity=".15"/><circle cx="55" cy="45" r="38" fill="' +
    color +
    '" opacity=".13"/><path d="M17 21v10m-5-5h10m65-11v8m-4-4h8M15 58v5m-3-2h6M97 43v6m-3-3h6" stroke="' +
    color +
    '" stroke-width="2"/><g transform="rotate(' +
    (tasks ? -10 : 9) +
    ' 54 43)">' +
    paper +
    "</g></svg>";
  return art.firstChild;
}
function empty(kind) {
  const box = el("div", "empty");
  if (kind === "activity") {
    box.append(
      icon("history"),
      el("strong", "", "No activity yet"),
      el("p", "", "Actions in this tab will appear here."),
    );
  } else {
    const tasks = kind === "tasks";
    box.append(
      illustration(tasks),
      el("strong", "", "No " + kind + " yet"),
      el("p", "", tasks ? "Tasks you create will appear here." : "Saved notes will appear here."),
    );
  }
  return box;
}
function panel(kind, compact) {
  const box = el("article", "panel" + (compact ? "" : " full"));
  const tasks = kind === "tasks",
    log = kind === "activity";
  const data = log ? activity : board[kind];
  const list = el("div");
  const filter = el("input"),
    status = el("select");
  filter.type = "search";
  filter.placeholder = "Search " + kind;
  filter.setAttribute("aria-label", filter.placeholder);
  status.setAttribute("aria-label", "Task status");
  for (const key of ["All tasks", "Open", "Completed"]) status.add(new Option(key));
  function display() {
    const query = filter.value.toLowerCase();
    const visible = data.filter(
      (item) =>
        (item.title || item.text || item.name).toLowerCase().includes(query) &&
        (!status.selectedIndex || item.done === status.selectedIndex - 1),
    );
    list.replaceChildren();
    if (!data.length) list.append(empty(kind));
    else if (!visible.length) list.append(el("p", "caption", "No matching " + kind + "."));
    else visible.slice(0, compact ? 4 : 50).forEach((item) => list.append(row(kind, item)));
  }
  if (compact) {
    const head = el("div", "row panelHead");
    const title = el("h3");
    const marker = el("span", tasks ? "taskColor" : "noteColor");
    marker.append(icon(tasks ? "task" : "note"));
    title.append(marker, tasks ? "Tasks" : "Notes", el("span", "count", data.length));
    const link = el("a", "link", "View all");
    link.href = "#" + kind;
    link.append(icon("arrow"));
    head.append(title, link);
    box.append(head);
  } else {
    const tools = el("div", "filters");
    tools.append(filter);
    if (tasks) tools.append(status);
    if (!log)
      tools.append(
        button(
          tasks ? "Add task" : "Save note",
          "primary",
          () => setMode(tasks ? "add_task" : "save_note"),
          "plusBox",
        ),
      );
    filter.oninput = status.onchange = display;
    box.append(tools);
    box.append(
      el(
        "p",
        "caption",
        log
          ? "Up to 50 actions in this tab. Cleared on reload."
          : "Showing up to 50 recent " + kind + ".",
      ),
    );
  }
  display();
  box.append(list);
  return box;
}
function render() {
  const current = page(),
    home = current === "agent";
  $("#home").hidden = !home;
  for (const link of $$("nav a")) {
    if (link.hash === "#" + current) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  $(".titlebar h2").textContent = home ? "Your workspace" : current[0].toUpperCase() + current.slice(1);
  $("#panels").replaceChildren(
    ...(home ? [panel("tasks", true), panel("notes", true)] : [panel(current, false)]),
  );
  const files = $("#builds");
  files.hidden = !home || !board.builds?.length;
  if (!files.hidden) {
    files.replaceChildren(el("h3", "", "Generated files"));
    board.builds.forEach((file) => files.append(fileLinks(file)));
  }
}
function fileLinks({id, title, ext, url: blobUrl}) {
  const line = el("div", "entry fileLine");
  const app = ext === "html";
  const open = el(app ? "a" : "span", "body", title);
  const url = "/apps/" + id;
  if (app && hosted) {
    open.href = "#preview";
    open.onclick = (event) => {
      event.preventDefault();
      demoPreview(id);
    };
    open.append(" · Preview ↗");
  } else if (app) {
    open.href = url;
    open.target = "_blank";
    open.rel = "noopener noreferrer";
    open.title = "Open isolated app preview";
    open.append(" ↗");
  }
  const download = el("a", "link", "Download " + ext.toUpperCase());
  download.href = hosted ? blobUrl : url + "/download";
  download.download = hosted ? title + "." + ext : "";
  line.append(icon("note"), open, download);
  return line;
}
function fields(pairs) {
  const box = el("div", "fields");
  for (const [label, text] of pairs) box.append(el("label", "", label), el("div", "", text));
  return box;
}
function openReview(item) {
  review = item;
  const f = item.fields,
    external = item.tool === "publish_task" || item.tool === "create_issue";
  $("#reviewHeading").textContent = labels[item.tool];
  const pairs = [];
  const listing = item.tool === "list_repos";
  const saving = item.tool === "save_file";
  if (item.tool === "cloud_request") {
    pairs.push(["Request", f.request]);
    if (f.source) pairs.push(["Extracted text", f.source]);
  } else if (saving) {
    if (f.source) pairs.push(["Original file", f.source]);
    pairs.push(["New file", f.title + "." + f.format]);
    if (f.conversion) $("#reviewHeading").textContent = "Convert a copy";
    if (f.preview) pairs.push(["Review content", f.preview]);
  } else if (listing) {
    pairs.push(["Read-only access", f.scope]);
  } else if (external) {
    pairs.push(["Repository", f.repository]);
    if (f.task) pairs.push(["Task ID", f.task]);
    pairs.push(["Issue title", f.payload.title]);
    if (f.payload.body) pairs.push(["Description", f.payload.body]);
  } else {
    if (f.id) pairs.push(["Task ID", f.id]);
    pairs.push([f.text ? "Note" : "Task title", f.text || f.title]);
  }
  const details = $("#details");
  details.replaceChildren(
    fields(pairs),
    el(
      "p",
      external ? "error" : "",
      item.tool === "cloud_request" ? "This sends the text above through Vercel AI Gateway to Google Gemini. Avoid sharing secrets." : saving
        ? (f.conversion ? "Only convert trusted documents. Your original stays unchanged. Text conversion may change layout."
          : "Save a new local file. Generated code can contain errors. Inspect it before running it outside the preview.")
        : external
        ? "This will post to GitHub. The issue may be public and notify others."
        : listing
          ? (hosted ? "Fetch public repository names from api.github.com. No private access." : "Fetch names and visibility from GitHub, including accessible private repositories. No task or issue will be created.")
          : "This change will be saved to your local workspace.",
    ),
  );
  if ((saving && f.preview) || (item.tool === "cloud_request" && f.source)) details.querySelector(".fields div:last-child").classList.add("filePreview");
  if (item.remaining.length) {
    details.append(el("p", "", "Next in this request"));
    for (const next of item.remaining)
      details.append(
        el(
          "p",
          "caption",
          labels[next.tool] +
            " · " +
            (next.title || next.text || next.query || (next.id ? "#" + next.id : "Local read")),
        ),
      );
  }
  $("#approve").textContent = external ? "Approve & publish" : listing ? "Approve & list" : "Approve";
  if (saving) $("#approve").textContent = f.conversion ? "Approve & convert" : "Approve & save";
  if (item.tool === "cloud_request") $("#approve").textContent = "Approve & send";
  $("#decline").disabled = false;
  dialog.showModal();
  // A second click on a previous step must not approve the new preview.
  setTimeout(() => {
    if (review === item && !busy) $("#approve").disabled = false;
  }, 500);
}
function record(name, state) {
  activity.unshift({
    name,
    state,
    when: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
  });
  activity.length = Math.min(50, activity.length);
}
function report(message, error = false) {
  response.hidden = false;
  const head = el("div", "row");
  head.append(
    el("strong", error ? "error" : "", message),
    iconButton("Dismiss", "close", () => (response.hidden = true)),
  );
  response.replaceChildren(head);
}
function repositoryList(data) {
  const group = el("div");
  const filter = el("input");
  filter.type = "search";
  filter.placeholder = "Filter repositories";
  filter.setAttribute("aria-label", filter.placeholder);
  const count = el("strong");
  const tools = el("div", "row filters");
  tools.append(count, filter);
  const list = el("div", "repoList");
  group.append(tools, list);
  function display() {
    const query = filter.value.trim().toLowerCase();
    const matches = data.filter((repo) => repo.name.toLowerCase().includes(query));
    count.textContent = "GitHub repositories · " + (query ? matches.length + " of " : "") + data.length;
    list.replaceChildren();
    if (!matches.length) list.append(el("p", "caption", query ? "No matching repositories." : "No accessible repositories."));
    for (const repo of matches) {
      const entry = el("div", "entry");
      const link = el("a", "body", repo.name);
      link.href = "https://github.com/" + repo.name;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      entry.append(icon("repo"), link, el("span", "count", repo.visibility), icon("arrow"));
      list.append(entry);
    }
  }
  filter.oninput = display;
  display();
  return group;
}
function showResult({ tool, data, fields: f }) {
  const read = Array.isArray(data);
  const name = labels[tool] + " · " + (read ? data.length + " results" : f.title || f.text || data.issue);
  record(name, read || tool === "reply" ? "Read" : "Approved");
  const group = el("div");
  if (tool === "save_file") {
    group.append(el("p", "caption", data.notice || "Saved to your local workspace."), fileLinks(data));
  } else if (tool === "reply") {
    group.append(el("div", "answer", data.answer));
  } else if (tool === "list_repos") {
    group.append(repositoryList(data));
  } else if (read) {
    const tasks = tool === "list_tasks";
    group.append(
      el(
        "p",
        "caption",
        tasks
          ? "Tasks found (" + data.length + ")"
          : tool === "list_notes"
            ? "Notes found (" + data.length + ")"
            : "Notes matching “" + f.query + "” (" + data.length + ")",
      ),
    );
    data.forEach((item) => group.append(row(tasks ? "tasks" : "notes", item, false)));
  } else if (data.issue) {
    const link = el("a", "link", "View issue on GitHub");
    link.href = data.issue;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.append(icon("arrow"));
    group.append(el("p", "caption", "Issue created · " + f.payload.title), link);
    if (tool === "create_issue") $("#issueForm").reset();
  } else {
    const messages = {
      add_task: "Task added",
      save_note: "Note saved",
      complete_task: "Task completed",
    };
    group.append(el("p", "caption", messages[tool] + " · " + (f.title || f.text)));
  }
  receipts.push(group);
}
async function submit(endpoint, body) {
  if (busy) return;
  busy = true;
  $("#send").disabled = true;
  $("#approve").disabled = $("#decline").disabled = true;
  const decision = endpoint === "decision";
  if (decision && body.approve && review.tool === "cloud_request") {
    dialog.close();
    report("Generating with cloud AI…");
  }
  if (decision && body.approve && review.tool === "list_repos") $("#approve").textContent = "Loading…";
  if (decision && body.approve && review.tool === "save_file") $("#approve").textContent = "Working…";
  if (!decision) receipts = [];
  const original = input.value;
  if (!decision && page() === "agent")
    report(endpoint === "plan" && !hosted ? "Working locally… Generating code can take a few minutes." : "Checking your request…");
  response.classList.add("working");
  try {
    const result = await api(endpoint, body);
    if (dialog.open) dialog.close();
    if (!decision && input.value === original && (endpoint === "plan" || body.action?.tool === mode)) {
      input.value = "";
      if (endpoint === "plan") setAttachment(null);
      setMode("");
    }
    if (result.declined) {
      record(labels[review.tool], "Declined");
      if (receipts.length) {
        report("Stopped after the previous actions");
        response.append(...receipts);
      } else response.hidden = true;
      toast("Declined. No further actions will run.");
    } else {
      if (page() === "agent") {
        report(result.review ? "Waiting for approval" : "Request complete");
      }
      result.results.forEach(showResult);
      response.append(...receipts);
      if (result.stopped) response.append(el("p", "error", result.stopped));
      if (result.review) openReview(result.review);
      else if (page() === "agent") response.scrollIntoView({ block: "nearest" });
      else toast("Action complete");
    }
  } catch (error) {
    if (dialog.open) dialog.close();
    if (page() === "agent") {
      report(error.message, true);
      response.append(...receipts);
    } else toast(error.message);
  } finally {
    busy = false;
    response.classList.remove("working");
    $("#send").disabled = false;
    refresh().catch((e) => toast(e.message));
  }
}
function decide(approve) {
  submit("decision", { ticket: review.ticket, approve });
}
$("#approve").onclick = () => decide(true);
$("#decline").onclick = () => decide(false);
dialog.oncancel = (e) => {
  e.preventDefault();
  decide(false);
};
function setAttachment(file) {
  if (file && (busy || !file.size || file.size > 8 * 1024 * 1024))
    return toast(busy ? "Wait for the current request." : "Use a nonempty file up to 8 MB.");
  attachedFile = file;
  const tag = $("#attached");
  tag.hidden = !file;
  $("#attachment").value = "";
  if (file) tag.replaceChildren(icon("note"), el("span", "", file.name),
    iconButton("Remove attachment", "close", () => setAttachment(null)));
  else tag.replaceChildren();
  setMode("");
}
$("#attachment").onchange = (event) => setAttachment(event.target.files[0] || null);
const composer = $("#composer");
composer.ondragover = (event) => {
  event.preventDefault();
  composer.classList.add("drag");
};
composer.ondragleave = () => composer.classList.remove("drag");
composer.ondrop = (event) => {
  event.preventDefault();
  composer.classList.remove("drag");
  if (event.dataTransfer.files.length === 1) setAttachment(event.dataTransfer.files[0]);
  else toast("Drop one file at a time.");
};
input.onpaste = (event) => {
  if (event.clipboardData.files.length) {
    event.preventDefault();
    setAttachment(event.clipboardData.files[0]);
  }
};
composer.onsubmit = (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text || busy) return input.focus();
  if (mode) return submit("action", { action: { tool: mode, [modes[mode][0]]: text.replace(/[\r\n]+/g, " ") } });
  const file = attachedFile;
  if (!file) return submit("plan", { request: text });
  const reader = new FileReader();
  reader.onerror = () => toast("Couldn't read the selected file.");
  reader.onload = () => {
    if (file !== attachedFile || text !== input.value.trim()) return;
    submit("plan", {request: text, attachment: {name: file.name, base64: reader.result.split(",")[1]}});
  };
  reader.readAsDataURL(file);
};
input.onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("#composer").requestSubmit();
  }
};
$$("[data-mode]").forEach(
  (b) => (b.onclick = () => setMode(mode === b.dataset.mode ? "" : b.dataset.mode)),
);
$("#list").onclick = () => submit("action", { action: { tool: "list_tasks" } });
$("#repos").onclick = () => submit("action", { action: { tool: "list_repos" } });
$("#newIssue").onclick = () => {
  if (busy || !board.repo) return;
  $("#destination").textContent = board.repo;
  $("#draft").showModal();
};
$("#cancelDraft").onclick = $("#draft .iconBtn").onclick = () => $("#draft").close();
$("#issueForm").onsubmit = (event) => {
  event.preventDefault();
  const title = $("#issueTitle").value.trim();
  if (!title || busy) return $("#issueTitle").focus();
  const body = $("#issueBody").value;
  $("#draft").close();
  submit("action", { action: { tool: "create_issue", title, body } });
};
$(".refresh").onclick = () =>
  refresh()
    .then(() => toast("Workspace refreshed"))
    .catch((e) => toast(e.message));
$("#settings").onclick =
  $("#status").onclick =
  $(".assurance").onclick =
    () => {
      $("#config").replaceChildren(
        fields([
          [hosted ? "Cloud model" : "Local model", hosted ? board.model : board.online ? board.model + " · Online" : "Offline · Shortcuts available"],
          ["GitHub", hosted ? "Public repositories only. Publishing is disabled." : board.repo || "Disabled · Start with --github to enable"],
          ...(hosted ? [["Storage", "Tasks and notes stay in this browser. Downloads expire on reload."],
                        ["PDF export", "Text only. Images and layout are omitted."]] : []),
        ]),
      );
      $("#preferences").showModal();
    };
$("#preferences button").onclick = () => $("#preferences").close();
$("#scenery").checked = localStorage.getItem("landscape") !== "off";
$("#scenery").onchange = () => {
  document.body.classList.toggle("plain", !$("#scenery").checked);
  localStorage.setItem("landscape", $("#scenery").checked ? "on" : "off");
};
$("#scenery").onchange();
window.onhashchange = () => {
  render();
  window.scrollTo(0, 0);
};
render();
refresh().catch((e) => toast(e.message));
