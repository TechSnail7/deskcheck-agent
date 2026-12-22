"use strict";
function archive(source) {
  const parts = source.split(/^===[ \t]*FILE:[ \t]*([^\r\n]+?)[ \t]*===[ \t]*\r?$/gim);
  if (parts.length<3 || parts.length>65) throw Error("Incomplete project. Try a smaller request.");
  const files = Object.create(null);
  const seen = new Set();
  for (let i=1;i<parts.length;i+=2) {
    const name = parts[i].trim();
    if (name.length>140 || seen.has(name.toLowerCase()) || name.split("/").some(
      p=>!/^[-a-z0-9_@+][a-z0-9_@+.-]*$/i.test(p) || p.endsWith(".") ||
      /^(con|prn|nul|aux|lpt\d|com\d)(\.|$)/i.test(p))) throw Error("Invalid project path.");
    seen.add(name.toLowerCase());
    const code = parts[i+1].trim().replace(/^\x60{3}[^\n]*\n([\s\S]*)\n\x60{3}$/, "$1");
    if (!code) throw Error("Empty project file.");
    files[name] = fflate.strToU8(code);
  }
  if (Object.keys(files).every(n=>/\.(md|txt)$/i.test(n))) throw Error("No source code returned.");
  return fflate.zipSync(files);
}

const appPolicy = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; base-uri 'none'; form-action 'none'\">";
const previews = new Map();
function demoPreview(id) {
  const box = document.createElement("dialog");
  box.style.cssText = "width:94vw;max-width:none;height:92vh;padding:12px";
  const frame = document.createElement("iframe");
  frame.title = "Isolated application preview";
  frame.style.cssText = "border:0;width:100%;height:calc(100% - 48px)";
  frame.setAttribute("sandbox","allow-scripts");
  frame.referrerPolicy = "no-referrer";
  // Stand in for localStorage inside the opaque frame for this preview only.
  const adapter = "const data=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,String(v)),removeItem:k=>data.delete(k),clear:()=>data.clear()}})";
  frame.srcdoc = "<!doctype html>"+appPolicy+"<script>(()=>{"+adapter+"})()</script>"+previews.get(id);
  const close = document.createElement("button");
  close.textContent = "Close preview";
  close.onclick = () => box.close();
  box.onclose = () => box.remove();
  const bar = document.createElement("div");
  bar.append(close,"  Isolated preview · Temporary data");
  box.append(bar,frame);
  document.body.append(box);
  box.showModal();
}

async function compose(request, source, saveFile, done, pdf) {
  const response = await fetch("/api/generate", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({request,source}),
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error || "Cloud service unavailable.");
  const ext = result.format;
  let content = result.content;
  if (!content) throw Error("The model returned an empty response.");
  if (ext==="chat") return done("reply",{title:"Cloud AI"},{answer:content});
  let notice = "Download your generated file below.";
  let make = () => new Blob([content], {type:"application/octet-stream"});
  if (ext==="html") {
    const html = content.match(/<html\b[\s\S]*<\/html>/i)?.[0];
    if (!html || !/<\/body>/i.test(html)) throw Error("Incomplete app. Try a smaller request.");
    content = '<!doctype html><meta charset="utf-8">'+appPolicy+html;
    notice = "Open the isolated preview or review the source before running your download.";
  } else if (ext==="zip") {
    const bytes = archive(content);
    make = () => new Blob([bytes],{type:"application/zip"});
    notice = "Inspect the source and dependencies before running the project.";
  } else if (ext==="pdf") make = () => pdf(content);
  else if (ext==="json") JSON.parse(content);
  return saveFile({title:ext==="html"?"Application":ext==="zip"?"Project":"Document",format:ext,preview:content},make,notice);
}
