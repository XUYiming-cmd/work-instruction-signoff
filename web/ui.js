"use strict";
let lang = localStorage.getItem("linework.lang") === "en" ? "en" : "zh";
let user = null, state = {}, view = "home", selected = null, loginRole = "operator";
const $ = id => document.getElementById(id);
const t = (zh,en) => lang === "zh" ? zh : en;
const esc = v => String(v ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const roles = {tech:["技术人员","Technician"],lead:["产线组长","Line lead"],manager:["管理人员","Manager"],operator:["作业人员","Operator"]};
const roleName = r => t(...roles[r]);
const lineName = l => l==="*" ? t("全部产线","All lines") : t("产线 ","Line ")+l;
const dt = s => s ? new Date(s).toLocaleString(lang==="zh"?"zh-CN":"en-GB",{year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false}) : "—";
const badge = (label,cls="") => `<span class="badge ${cls}">${esc(label)}</span>`;
const button = (action,label,cls="",extra="") => `<button type="button" data-act="${action}" class="${cls}" ${extra}>${esc(label)}</button>`;
const apiRoot = new URL("api/", document.baseURI).pathname;
const sampleLink = (name,label) => `<a download href="${apiRoot}sample/${name}">${esc(label)} ↓</a>`;
const field = (label,control) => {
  const file = control.includes('type="file"');
  return `<label class="field${file ? " upload-field" : ""}">${esc(label)}${control}${file ? '<span class="file-name">'+t("选择文件…","Choose file…")+'</span>' : ""}</label>`;
};
const metric = (label,value) => `<div class="metric"><span>${esc(label)}</span><b>${esc(value)}</b></div>`;
const table = (headers,rows) => `<div class="scroll"><table class="data"><thead><tr>${headers.map(s=>`<th>${esc(s)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
const td = x=>`<td>${x}</td>`;
const tr = cells=>`<tr>${cells.map(td).join("")}</tr>`;
const empty = () => `<div class="empty">${t("当前没有记录。","No records in this view.")}</div>`;
const lineSelect = () => `<select id="line">${(user.line==="*"?["A","B"]:[user.line]).map(l=>`<option value="${l}">${lineName(l)}</option>`).join("")}</select>`;
const errors = {
  previewPage:["所选页码超出文件范围。","This page is outside the document."],
  access:["当前账号没有此项权限。","Your account does not have permission."],login:["账号或密码不正确。","Incorrect username or password."],
  session:["登录已过期，请重新登录。","Your session has expired. Please sign in again."],missing:["记录不存在。","Record not found."],
  format:["数据格式无法读取。","The request could not be read."],server:["服务未能完成请求，请刷新后重试。","The service could not finish the request. Refresh and try again."],
  size:["每个文件须大于 0 且不超过 8 MB。","Choose a non-empty file up to 8 MB."],line:["请选择有效产线。","Select a valid line."],
  xlsx:["请选择可读取的 .xlsx 工作簿。","Choose a readable .xlsx workbook."],sheetSize:["首张表最多支持 5,000 条数据和 128 列。","The first sheet supports up to 5,000 data rows and 128 columns."],
  headers:["表头缺失或重复，请对照样例的第一行。","Required headers are missing or duplicated. Check row 1 against the samples."],
  key:["型号、工位、参数必须填写为固定值。","Model, station and parameter must contain literal values."],empty:["标准表没有数据行。","The standard sheet is empty."],
  refDuplicate:["标准表中出现重复的型号、工位和参数组合。","The standard contains duplicate model, station and parameter keys."],
  refLimits:["检查标准表的单位和上下限。上下限必须为数字且下限不高于上限。","Check standard units and numeric limits. The minimum must not exceed the maximum."],
  label:["请输入 1–80 字的批次名称。","Enter a batch name of 1–80 characters."],note:["请填写有效的变更说明或复核意见。","Enter a valid revision summary or review note."],
  conflict:["记录状态已改变或已处理，请刷新。","This action was completed or the record has changed. Refresh the view."],
  pdf:["文件无法解析为有效 PDF。","The file could not be parsed as a valid PDF."],encrypted:["请使用未加密的 PDF。","Use an unencrypted PDF."],
  pdfPages:["PDF 应包含 1–60 页。","The PDF must contain 1–60 pages."],pdfMeta:["PDF 首页的 Document、Revision 或 Line 与表单不一致，或文字无法提取。","Document, Revision or Line on page one does not match the form or cannot be extracted."],
  version:["版本号请使用 1.0、1.1 等数字格式。","Use a numeric revision such as 1.0 or 1.1."],versionOrder:["新版本号必须高于该文档的已有版本。","The revision must be newer than all existing revisions of this document."],
  activeDraft:["该产线已有待审核或待发布版本，请先处理。","This line already has a revision awaiting review or release."],
  openFirst:["请先打开该版本 PDF 原件。","Open this revision’s PDF first."],digest:["文件指纹不匹配，请重新核对原件。","The file fingerprint does not match. Check the original again."],
  confirm:["请先确认已阅读该版本。","Confirm that you have read this revision."],network:["本地服务连接失败，请检查启动窗口。","Local service unavailable. Check the launcher window."],
  file:["请选择文件或使用内置样例。","Choose a file or use the built-in example."]
};
let noticeText=null;
function notifyPair(zh,en,bad=false){
  notify(t(zh,en),bad);
  noticeText=[zh,en];
}
function notify(msg,bad=false){
  noticeText=null;
  const el=$("notice");el.hidden=false;el.className=bad?"error":"";el.textContent=msg;
  clearTimeout(notify.timer);notify.timer=setTimeout(()=>el.hidden=true,bad?8000:3500);
}
function fail(err){notifyPair(...(errors[err.message]||errors.network),true)}
async function api(path,body,binary=false){
  const options=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
  const res=await fetch(apiRoot+path,options);
  if(!res.ok){
    const payload=await res.json();
    if(payload.error==="session"){user=null;resetDetail();render()}
    throw Error(payload.error);
  }
  return binary?res.blob():res.json();
}
function file64(file){
  if(!file)throw Error("file");
  if(file.size===0||file.size>8388608)throw Error("size");
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result.split(",")[1]);
    reader.onerror=()=>reject(Error("file"));
    reader.readAsDataURL(file);
  });
}
async function reload(){
  state=await api("state");if(user.role!=="admin")await syncDetail();render();
}
function header(){
  return `<header><div class="bar"><div class="brand"><i class="mark" aria-hidden="true"></i><strong>Linework</strong><span class="divider">${t("车间数字化工作台","Shop-floor workspace")}</span></div>
    <div class="actions">${user?`<span class="account">${esc(user[lang])} · ${roleName(user.role)} · ${esc(user.emp)}</span>`:""}${button("lang",t("English","中文"),"tiny")}${user?button("logout",t("切换账号","Switch account"),"tiny"):""}</div></div></header>`;
}
function loginForm(){
  const entries=Object.keys(roles).map(key=>button("role",roleName(key),"role",`data-id="${key}" aria-pressed="${loginRole===key}"`)).join("");
  return `<section class="login"><div class="cover"><div><div class="eyebrow">${appConfig.series()}</div><h1>${appConfig.title()}</h1><p>${appConfig.description()}</p></div>${illustration()}</div><div class="loginform"><h2>${t("登录工作台","Workspace sign-in")}</h2><div class="hint">${t("选择一个演示身份，体验该岗位的工作流程。","Choose a demo role to explore its workflow.")}</div>
  <div class="roles">${entries}</div><form id="login" class="fields">${field(t("账号","Account"),`<input id="uid" required autocomplete="username" value="${loginRole}">`)}
  ${field(t("密码","Password"),'<input id="pw" required type="password" autocomplete="current-password" value="LineDemo26!">')}
  <small>${t("本地演示密码","Local demo password")} · <code>LineDemo26!</code></small>
  <button class="primary block" type="submit">${t("进入工作台","Enter workspace")} →</button></form>${accountNav()}</div></section>`;
}
function render(){
  document.documentElement.lang=lang==="zh"?"zh-CN":"en";document.title=appConfig.title()+" · Linework";
  const navView=view==="document"?"home":view;
  const content=!user?(accountPage?publicForm():loginForm()):`
  <div class="titlebar"><div><div class="eyebrow">${appConfig.series()}</div><h1>${user.role==="admin"?t("账号服务台","Account service desk"):appConfig.title()}</h1></div><div class="title-actions"><small>${lineName(user.line)}</small>${button("reload",t("刷新记录","Refresh records"),"tiny")}</div></div>
  <nav class="nav workspace-nav" aria-label="${t("工作台导航","Workspace navigation")}">${(user.role==="admin"?[]:tabs()).map(([id,title])=>button("tab",title,navView===id?"active":"",`data-id="${id}" ${navView===id?'aria-current="page"':""}`)).join("")}</nav>${user.role==="admin"?adminDesk():screen()}`;
  $("app").innerHTML=header()+`<main>${content}</main><footer>Yiming Xu (Ian) &nbsp;·&nbsp; ${t("个人作品 · 模拟产线数据","Independent portfolio · Synthetic production data")}</footer>`;
}
function rerenderLanguage(){
  const scroll = [window.scrollX, window.scrollY];
  const inputs=[...document.querySelectorAll("main form input, main form select, main form textarea")].map(el=>({
    id:el.id,form:el.form?.id,name:el.name,type:el.type,files:el.files,value:el.value,checked:el.checked
  }));
  lang=lang==="zh"?"en":"zh";localStorage.setItem("linework.lang",lang);render();
  for(const f of inputs){
    const el=f.id?$(f.id):Array.from($(f.form)?.elements||[]).find(e=>e.name===f.name&&(f.type!=="checkbox"||e.value===f.value));
    if(!el)continue;
    if(f.type==="file"){if(f.files?.length)el.files=f.files}
    else if(f.type==="checkbox"){el.checked=f.checked}
    else{el.value=f.value;if(["docKind","docLine","line"].includes(el.id))el.dispatchEvent(new Event("change",{bubbles:true}))}
  }
  document.querySelectorAll('input[type=file]').forEach(updateFileLabel);
  if(noticeText) $("notice").textContent=t(...noticeText);
  else $("notice").hidden=true;
  window.scrollTo(...scroll);
  document.dispatchEvent(new Event("languagechange"));
}
function updateFileLabel(input) {
  const label = input.nextElementSibling;
  if(label?.classList.contains("file-name")) label.textContent = input.files[0]?.name || t("选择文件…","Choose file…");
}
document.addEventListener("change", event => {
  if(event.target.type === "file") updateFileLabel(event.target);
});
document.addEventListener("invalid", event => {
  const el=event.target;
  el.setCustomValidity("");
  const v=el.validity;
  let message;
  if(v.valueMissing) message=t("请填写或选择此项。","Complete this field.");
  else if(v.rangeUnderflow || v.rangeOverflow) message=t("请输入范围内的数值。","Enter a value within the allowed range.");
  else if(v.patternMismatch || v.tooShort) message=t("请检查此项的格式和长度。","Check the format and length of this field.");
  else message=t("请检查输入值。","Check this value.");
  el.setCustomValidity(message);
}, true);
document.addEventListener("input", event => event.target.setCustomValidity?.(""));
document.addEventListener("click",async event=>{
  const el=event.target.closest("button[data-act]");if(!el)return;
  const act=el.dataset.act;el.disabled=true;
  try{
    if(act==="account"){accountPage=el.dataset.id;render()}
    else if(act==="lang"){rerenderLanguage()}
    else if(act==="role"){loginRole=el.dataset.id;render()}
    else if(act==="logout"){await api("logout",{});user=null;accountPage="";state={};view="home";resetDetail();render()}
    else if(act==="reload"){await reload()}
    else if(act==="tab"){view=el.dataset.id;await reload()}
    else{await onAction(act,el.dataset.id)}
  }catch(err){fail(err)}finally{el.disabled=false}
});
document.addEventListener("submit",async event=>{
  event.preventDefault();const submit=event.submitter;if(submit)submit.disabled=true;
  try{
    if(event.target.id==="login"){
      user=await api("login",{id:$("uid").value,password:$("pw").value});view="home";await reload();
    }else if(event.target.id==="accountRequest"){await accountSubmit()}
    else if(event.target.id.startsWith("resolve-")){
      const form=Object.fromEntries(new FormData(event.target));
      await api("account/resolve",{...form,ref:event.target.id.slice(8)});await reload()
    }else{await onForm(event.target.id,submit?.value)}
  }catch(err){fail(err)}finally{if(submit)submit.disabled=false}
});
document.addEventListener("DOMContentLoaded",async()=>{
  try{user=await api("me");if(user)await reload();else render()}catch(err){render();fail(err)}
});

document.addEventListener("visibilitychange",async()=>{
  if(document.visibilityState!=="visible"||!user||document.querySelector("dialog[open]"))return;
  const readOnly=view==="files"||view==="history"||(view==="home"&&!document.querySelector("main textarea, main input:not(#query):not([type=checkbox])"));
  if(readOnly){try{await reload()}catch(err){fail(err)}}
});

document.addEventListener("click", async event => {
  const link=event.target.closest("a[download]");
  if(!link || !link.hasAttribute("href") || link.protocol==="blob:") return;
  event.preventDefault();
  try {
    const response=await fetch(link.href);
    if(!response.ok) throw Error((await response.json()).error || "file");
    const url=URL.createObjectURL(await response.blob());
    const name=response.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/);
    const target=document.createElement("a");
    target.href=url;
    target.download=name?.[1] || link.download || "linework-export";
    document.body.append(target);
    target.click();
    target.remove();
    setTimeout(()=>URL.revokeObjectURL(url), 30000);
  } catch(error) { fail(error); }
});
