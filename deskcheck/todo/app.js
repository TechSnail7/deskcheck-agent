"use strict";
const $ = selector => document.querySelector(selector);
const key = document.documentElement.dataset.key;
const format = new Intl.DateTimeFormat(undefined, {weekday:"long", month:"long", day:"numeric"});
$("#today").textContent = format.format(new Date());
let tasks = [], editing = null, removed = null, view = "All";

function storageWarning() {
  $("#storage").textContent = "Browser storage unavailable. Changes last only in this tab.";
}
try {
  const saved = JSON.parse(localStorage.getItem(key) || "[]");
  if (Array.isArray(saved)) tasks = saved;
} catch { storageWarning(); }

function save() {
  try { localStorage.setItem(key, JSON.stringify(tasks)); }
  catch { storageWarning(); }
  render();
}
function control(text, handler) {
  const node = document.createElement("button");
  node.textContent = text;
  node.onclick = handler;
  return node;
}
function changeView(next) {
  view = next;
  document.querySelectorAll("[data-view]").forEach(node =>
    node.setAttribute("aria-pressed", String(node.dataset.view === view)));
  render();
}
function resetEditor() {
  editing = null;
  $("#editor").reset();
  $("#submit").textContent = "+ Add task";
  $("#cancel").hidden = true;
}
function edit(task) {
  editing = task;
  $("#title").value = task.title;
  $("#due").value = task.due;
  $("#priority").value = task.priority;
  $("#submit").textContent = "Save changes";
  $("#cancel").hidden = false;
  $("#title").focus();
}
function remove(task) {
  if (editing === task) resetEditor();
  const index = tasks.indexOf(task);
  removed = {task, index};
  tasks.splice(index, 1);
  $("#undoBar").hidden = false;
  save();
}
function row(task) {
  const item = document.createElement("li");
  item.classList.toggle("done", task.done);
  const toggle = document.createElement("input");
  toggle.type = "checkbox";
  toggle.checked = task.done;
  toggle.setAttribute("aria-label", (task.done ? "Reopen " : "Complete ") + task.title);
  toggle.onchange = () => { task.done = toggle.checked; save(); };
  const info = document.createElement("div");
  info.className = "info";
  const label = document.createElement("span");
  label.textContent = task.title;
  info.append(label);
  const meta = document.createElement("small");
  const details = [];
  if (task.priority !== "Normal") details.push(task.priority + " priority");
  const due = task.due && new Date(task.due + "T00:00:00");
  const late = due && due < new Date().setHours(0,0,0,0);
  if (due) details.push((late && !task.done ? "Overdue · " : "Due ") + due.toLocaleDateString());
  if (!task.done && (late || task.priority === "High")) meta.className = "urgent";
  meta.textContent = details.join("   ·   ");
  if (details.length) info.append(meta);
  const actions = document.createElement("div");
  actions.className = "ops";
  actions.append(control("Edit", () => edit(task)), control("Delete", () => remove(task)));
  item.append(toggle, info, actions);
  return item;
}
function render() {
  const done = tasks.filter(task => task.done).length;
  $("#status").textContent = done + " of " + tasks.length + " completed";
  $("#progress").max = tasks.length || 1;
  $("#progress").value = done;
  const visible = tasks.filter(task => view === "All" || task.done === (view === "Completed"));
  $("#list").replaceChildren(...visible.map(row));
  $("#empty").hidden = visible.length > 0;
  $("#message").textContent = !tasks.length ? "A fresh start" :
    view === "Active" ? "All caught up" : "No completed tasks yet";
  $("#hint").textContent = !tasks.length ? "Add your first task above." :
    view === "Active" ? "Every task is complete." : "Check off a task to see it here.";
}
$("#editor").onsubmit = event => {
  event.preventDefault();
  const title = $("#title").value.trim();
  if (!title) return $("#title").focus();
  const values = {title, due: $("#due").value, priority: $("#priority").value};
  if (editing) Object.assign(editing, values);
  else {
    tasks.unshift({...values, done:false});
    if (view === "Completed") changeView("All");
  }
  resetEditor();
  save();
  $("#title").focus();
};
$("#cancel").onclick = resetEditor;
$("#undo").onclick = () => {
  if (!removed) return;
  tasks.splice(removed.index, 0, removed.task);
  removed = null;
  $("#undoBar").hidden = true;
  changeView("All");
  save();
};
document.querySelectorAll("[data-view]").forEach(node => node.onclick = () => changeView(node.dataset.view));
render();
