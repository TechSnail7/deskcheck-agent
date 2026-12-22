const fs = require("node:fs");
const assert = require("node:assert/strict");
const test = require("node:test");
const {JSDOM} = require("jsdom");
const zip = require("fflate");

function browser(t, replies = []) {
  const read = file => fs.readFileSync("dist/"+file,"utf8");
  const {window:w} = new JSDOM(read("index.html"), {
    url:"https://example.org/", runScripts:"outside-only", pretendToBeVisual:true,
  });
  t.after(()=>w.close());
  w.HTMLCanvasElement.prototype.getContext=()=>null;
  w.HTMLElement.prototype.scrollIntoView=()=>{};
  w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};
  w.HTMLDialogElement.prototype.close=function(){this.open=false;};
  w.sent=[];
  Object.assign(w,{TextDecoder,TextEncoder,Blob,fetch:async (url, options)=>{
    assert.equal(url,"/api/generate");
    w.sent.push(JSON.parse(options.body));
    return {ok:true,json:async()=>({format:replies.shift(),content:replies.shift()})};
  }});
  w.URL.createObjectURL=blob=>{w.saved=blob;return "blob:https://example.org/123";};
  for (const name of ["fflate.js","jspdf.js"]) w.eval(read(name));
  w.eval(["generation.js","demo.js","app.js"].map(read).join("\n")+"\nwindow.api=api;");
  return w;
}
const decide = (w,review,approve=true)=>w.api("decision",{ticket:review.ticket,approve});

test("workspace approval, cancellation and replay protection",async t=>{
  const w=browser(t);
  const plan=()=>w.api("plan",{request:"Add a task to verify deployment"});
  const declined=(await plan()).review;
  await decide(w,declined,false);
  await assert.rejects(decide(w,declined));
  assert.equal((await w.api("board")).tasks.length,0);
  await decide(w,(await plan()).review);
  assert.equal((await w.api("board")).tasks[0].title,"verify deployment");
});

test("model can return different content without task creation",async t=>{
  const w=browser(t,["chat","Draft","html","<html><body>Example</body></html>",
    "zip","=== FILE: ../bad.py ===\nprint(1)"]);
  const ask = async request=>decide(w,(await w.api("plan",{request})).review);
  const first = await w.api("plan",{request:"Write a brief"});
  assert.equal(first.review.tool,"cloud_request");
  await decide(w,first.review,false);
  assert.equal(w.sent.length,0);
  assert.equal((await ask("Write a brief")).results[0].data.answer,"Draft");
  assert.deepEqual(w.sent,[{request:"Write a brief",source:""}]);
  const plan=await ask("Create a task manager app");
  assert.equal(plan.review.fields.format,"html");
  assert.equal(w.saved,undefined);
  await decide(w,plan.review);
  assert.match(await w.saved.text(),/Content-Security-Policy/);
  assert.equal((await w.api("board")).tasks.length,0);
  await assert.rejects(ask("Build a CLI project"),/Invalid project path/);
});

test("DOCX to PDF stays local and waits for review",async t=>{
  const w=browser(t);
  const xml='<w:document xmlns:w="urn:test"><w:p><w:t>Demo text</w:t></w:p></w:document>';
  const bytes=zip.zipSync({"word/document.xml":zip.strToU8(xml)});
  const {review}=await w.api("plan",{request:"Convert this Word document to PDF",
    attachment:{name:"sample.docx",base64:Buffer.from(bytes).toString("base64")}});
  assert.equal(w.saved,undefined);
  await decide(w,review);
  assert.equal(w.sent.length,0);
  assert.match(await w.saved.text(),/^%PDF-[\s\S]*Demo text/);
});

test("gateway restricts requests and keeps credentials server-side",async t=>{
  const handler=require("./api/generate.js");
  const req={method:"POST",headers:{host:"example.org",origin:"https://example.org",
    "content-type":"application/json","x-vercel-oidc-token":"test-token"},
    body:{request:"Write a haiku",source:""}};
  const res={setHeader(){},status(code){this.code=code;return this;},json(body){this.body=body;}};
  let calls=0;
  t.mock.method(global,"fetch",async (url,options)=>{
    calls++;
    assert.equal(url,"https://ai-gateway.vercel.sh/v1/chat/completions");
    assert.equal(JSON.parse(options.body).max_tokens,5000);
    return {ok:true,json:async()=>({choices:[{finish_reason:"stop",message:{content:"chat\nRain"}}]})};
  });
  await handler({...req,body:{...req.body,model:"other"}},res);
  assert.equal(res.code,400);
  await handler({...req,headers:{...req.headers,origin:"https://other.org"}},res);
  assert.equal(res.code,403);
  assert.equal(calls,0);
  await handler(req,res);
  assert.deepEqual(res.body,{format:"chat",content:"Rain"});
});
