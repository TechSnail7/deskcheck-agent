// Only ship the shared UI and browser libraries. Never copy the workspace.
const fs = require("node:fs");
const ui = "../deskcheck/static/";
fs.mkdirSync("dist", {recursive:true});
for (const name of ["app.js", "style.css", "hills.svg"]) fs.copyFileSync(ui+name, "dist/"+name);
for (const name of ["demo.js","generation.js"]) fs.copyFileSync(name, "dist/"+name);
for (const [pkg, file, name] of [
  ["fflate","umd/index.js","fflate"],
  ["jspdf","dist/jspdf.umd.min.js","jspdf"],
  ["@mlc-ai/web-llm","lib/index.js","webllm"],
]) {
  fs.copyFileSync("node_modules/"+pkg+"/"+file,"dist/"+name+".js");
  fs.copyFileSync("node_modules/"+pkg+"/LICENSE","dist/"+name+"-LICENSE.txt");
}
const page = fs.readFileSync(ui+"index.html","utf8")
  .replace('<meta name="csrf" content="__CSRF__" />','')
  .replace("Deskcheck · Workspace", "Deskcheck · Browser demo")
  .replace('<script src="/app.js" defer></script>',
    ["fflate","jspdf","generation","demo","app"].map(name=>'<script src="/'+name+'.js" defer></script>').join("\n"))
  .replace("Build an app, draft something, or drop a file here to work with it.",
           "Build an app, draft text or convert a DOCX to PDF. Files stay in your browser.")
  .replace("Attach a document, text, code or image up to 8 MB","Attach a DOCX or text file up to 8 MB")
  .replace(">List repos<",">Public repos<");
fs.writeFileSync("dist/index.html",page);
