"use strict";
// Only this trusted wrapper has access to the dashboard origin. Each app gets
// one isolated storage slot, never a key or URL chosen by generated code.
const frame = document.querySelector("iframe");
const key = "deskcheck:app:" + location.pathname.split("/").pop();
const statusLine = document.querySelector("#storageStatus");
try {
  frame.name = localStorage.getItem(key) || "[]";
} catch {
  statusLine.textContent = "Preview storage is unavailable.";
}
window.addEventListener("message", ({ source, origin, data }) => {
  if (source !== frame.contentWindow || origin !== "null" || typeof data !== "string") return;
  if (data.length > 256000) {
    statusLine.textContent = "Preview storage full. Changes will be lost on reload.";
    return;
  }
  try {
    const entries = JSON.parse(data);
    if (!Array.isArray(entries) || !entries.every((pair) =>
      Array.isArray(pair) && pair.length === 2 && pair.every((v) => typeof v === "string"))) return;
    localStorage.setItem(key, data);
  } catch {
    statusLine.textContent = "Couldn't save preview state.";
  }
});
frame.src = location.pathname + "/preview";
