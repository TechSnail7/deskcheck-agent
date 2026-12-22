"use strict";
const demoRequest = (() => {
  const dbKey = "deskcheck-demo-v1";
  const builds = [];
  let pending;
  const load = () => JSON.parse(localStorage.getItem(dbKey) || '{"tasks":[],"notes":[]}');
  const done = (tool, fields, data) => ({ results: [{ tool, fields, data }] });
  function review(tool, fields, run) {
    const ticket = crypto.randomUUID();
    pending = {ticket, run, expires: Date.now() + 300000};
    return {results: [], review: {ticket, tool, fields, remaining: []}};
  }
  function saveFile(fields, make, notice) {
    return review("save_file", fields, () => {
      const file = {id:crypto.randomUUID(), title:fields.title, ext:fields.format,
                    url:URL.createObjectURL(make())};
      if (fields.format==="html") previews.set(file.id,fields.preview);
      builds.unshift(file);
      return done("save_file", fields, {...file, notice});
    });
  }
  function readText(file) {
    const bytes = Uint8Array.from(atob(file.base64), c => c.charCodeAt(0));
    if (/\.(txt|md|csv|html|js|py|json|css|ts)$/i.test(file.name)) return new TextDecoder().decode(bytes);
    if (!/\.docx$/i.test(file.name)) throw Error("Attach a DOCX, TXT, CSV or Markdown file.");
    const part = "word/document.xml";
    const xml = fflate.unzipSync(bytes, {filter:e => e.name===part && e.originalSize < 6000000})[part];
    if (!xml) throw Error("Choose a smaller, unencrypted Word document.");
    const doc = new DOMParser().parseFromString(new TextDecoder().decode(xml), "application/xml");
    return Array.from(doc.getElementsByTagNameNS("*","p"), p =>
      Array.from(p.getElementsByTagNameNS("*","t"), t=>t.textContent).join("")).join("\n");
  }
  function pdf(text) {
    const file = new jspdf.jsPDF();
    file.setFontSize(11);
    let y = 20;
    for (const line of file.splitTextToSize(text, 170)) {
      if (y > 275) {file.addPage(); y=20;}
      file.text(line,20,y);
      y += 6;
    }
    return file.output("blob");
  }
  function repositories(user="TechSnail7") {
    const fields = {scope:"Public GitHub repositories for " + user};
    return review("list_repos", fields, async () => {
      const items = [];
      for (let page=1; page<=10; page++) {
        const result = await fetch("https://api.github.com/users/"+encodeURIComponent(user)+"/repos?per_page=100&page="+page,{credentials:"omit"});
        if (!result.ok) throw Error("GitHub could not load this account. Check the username or try later.");
        const rows = await result.json();
        for (const row of rows) items.push({name:row.full_name,visibility:"public"});
        if (rows.length < 100) break;
      }
      return done("list_repos", fields, items);
    });
  }
  function workspace({tool, ...fields}) {
    const {tasks, notes} = load();
    if (tool === "list_repos") return repositories();
    if (tool === "list_tasks") return done(tool, fields, tasks);
    if (tool === "list_notes") return done(tool, fields, notes);
    if (tool === "search_notes") return done(tool, fields, notes.filter(n=>n.text.toLowerCase().includes(fields.query.toLowerCase())));
    if (tool === "complete_task") {
      const row = tasks.find(t=>t.id===fields.id && !t.done);
      if (!row) throw Error("Open task not found.");
      fields.title = row.title;
    } else if (!["add_task","save_note"].includes(tool)) throw Error("Publishing is disabled in this demo.");
    if ((fields.text || fields.title).length > 1000) throw Error("Use up to 1,000 characters.");
    return review(tool, fields, () => {
      const db = load();
      if (tool === "complete_task") {
        const task = db.tasks.find(t=>t.id===fields.id && t.title===fields.title && !t.done);
        if (!task) throw Error("Task changed. Refresh and try again.");
        task.done=true;
      } else {
        const list = tool==="add_task" ? db.tasks : db.notes;
        list.unshift({id:(list[0]?.id || 0)+1,...fields});
      }
      localStorage.setItem(dbKey, JSON.stringify(db));
      return done(tool, fields, {});
    });
  }
  async function generate(request, source="") {
    const run = () => compose(request, source, saveFile, done, pdf);
    if (engine || (window.LanguageModel && await LanguageModel.availability() === "available"))
      return run();
    if (!navigator.gpu || !await navigator.gpu.requestAdapter())
      throw Error("This browser needs WebGPU or an installed browser AI model. Try desktop Chrome or Edge with hardware acceleration enabled, or run the local Python agent.");
    return review("load_model", {
      title:"Qwen3.5 2B · roughly 1–2 GB on first use",
      description:"Download model files from Hugging Face and GitHub. Your prompt and documents stay in this browser."
    }, async () => {
      await loadEngine();
      return run();
    });
  }
  async function plan({request,attachment}) {
    if (attachment) {
      const text = readText(attachment);
      if (!text.trim() || text.length>150000) throw Error("Choose a document with 1–150,000 readable characters.");
      const title = attachment.name.replace(/\.[^.]+$/, "");
      if (/^(?:please )?(?:convert|save|export|turn|change|make)\b(?: (?:the|a|this|attached|my|word|docx|text|file|document))* (?:as|into|to) (?:a )?pdf[.!?]*$/i.test(request)) return saveFile({title,format:"pdf",source:attachment.name,conversion:true},
        ()=>pdf(text),"Text-only PDF. Check special characters and line breaks.");
      if (/\b(extract|convert|export)\b.*\b(text|txt)\b/i.test(request))
        return saveFile({title,format:"txt",source:attachment.name,conversion:true},()=>new Blob([text]),"Text extracted.");
      return generate(request,text);
    }
    const words = request.trim().replace(/^(?:please |can you )/i,"");
    let m;
    if ((m=words.match(/^(?:list|show)(?: all)?(?: my)? (tasks|notes)[?.!]*$/i)))
      return workspace({tool:"list_"+m[1].toLowerCase()});
    if (/^(?:create|make|write) (?:a )?(?:task|note) (?!to |for ).*\b(?:app|application|tool|manager|website|dashboard|tracker)\b/i.test(words))
      return generate(request);
    if ((m=words.match(/^(?:add|create|make) (?:a )?task(?: to)?[: ]+(.+)$/i)))
      return workspace({tool:"add_task",title:m[1]});
    if ((m=words.match(/^(?:(?:save|add|write) (?:a )?note|remember)(?: that)?[: ]+(.+)$/i)))
      return workspace({tool:"save_note",text:m[1]});
    if ((m=words.match(/^(?:find|search) notes(?: about| for)? (.+)$/i)))
      return workspace({tool:"search_notes",query:m[1]});
    if ((m=words.match(/^(?:finish|complete) task #?(\d+)$/i)))
      return workspace({tool:"complete_task",id:Number(m[1])});
    if ((m=words.match(/^(?:list|show|get)\b.*\b(?:repos?|repositories)(?: (?:for|of) ([a-z0-9-]{1,39}))?(?: from my github)?[?.!]*$/i)))
      return repositories(m[1]);
    return generate(request,"");
  }
  return async (path, data) => {
    if (path==="board") return {...load(),builds,model:engine ? modelId : "Uses built-in browser AI or loads Qwen with approval on WebGPU devices."};
    if (path==="plan") return plan(data);
    if (path==="action") return workspace(data.action);
    const saved=pending;
    pending=null;
    if (!saved || saved.ticket!==data.ticket || Date.now()>saved.expires) throw Error("Review expired. Submit again.");
    return data.approve===true ? saved.run() : {declined:true,results:[]};
  };
})();
