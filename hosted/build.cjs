// Only ship the shared UI and browser libraries. Never copy the workspace.
const fs = require("node:fs");
const ui = "../deskcheck/static/";
fs.mkdirSync("dist/api", {recursive:true});
fs.copyFileSync("api/generate.js", "dist/api/generate.js");
for (const stale of ["webllm.js","webllm-LICENSE.txt"]) {
  if (fs.existsSync("dist/"+stale)) fs.unlinkSync("dist/"+stale);
}
for (const name of ["app.js", "style.css", "hills.svg"]) fs.copyFileSync(ui+name, "dist/"+name);
for (const name of ["demo.js","generation.js"]) fs.copyFileSync(name, "dist/"+name);
for (const [pkg, file, name] of [
  ["fflate","umd/index.js","fflate"],
  ["jspdf","dist/jspdf.umd.min.js","jspdf"],
]) {
  fs.copyFileSync("node_modules/"+pkg+"/"+file,"dist/"+name+".js");
  fs.copyFileSync("node_modules/"+pkg+"/LICENSE","dist/"+name+"-LICENSE.txt");
}
const page = fs.readFileSync(ui+"index.html","utf8")
  .replace('<meta name="csrf" content="__CSRF__" />','')
  .replace("Deskcheck · Workspace", "Deskcheck · Cloud AI")
  .replace('<script src="/app.js" defer></script>',
    ["fflate","jspdf","generation","demo","app"].map(name=>'<script src="/'+name+'.js" defer></script>').join("\n"))
  .replace("Build an app, draft something, or drop a file here to work with it.",
           "Build an app or draft text with cloud AI. Word-to-PDF conversion stays local.")
  .replace("Attach a document, text, code or image up to 8 MB","Attach a DOCX or text file up to 8 MB")
  .replace(">List repos<",">Public repos<");
fs.writeFileSync("dist/index.html",page);
