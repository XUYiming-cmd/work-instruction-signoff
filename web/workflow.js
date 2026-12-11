"use strict";
const appConfig={title:()=>t("电子作业指导书签核台","Work instruction sign-off"),series:()=>t("文件控制  /  WI","DOCUMENT CONTROL  /  WI"),
description:()=>t("打开原件，核对版本，完成手写签署。按工号追溯签名、抄送与修订记录。","Review the original PDF and sign by hand. Trace signatures, copies and revisions by employee ID.")};
const stageNames={completed:["已全部签署","All signatures received"],draft:["待组长审核","Line review"],checked:["待管理批准","Awaiting release"],released:["已发布","Released"],archived:["已归档","Archived"]};
const kindNames={controlled:["受控指导书","Controlled instruction"],handover:["交接单","Shift handover"],training:["培训确认","Training confirmation"],joint:["普通会签","Joint sign-off"]};
const signTypes={check:["审核通过","Line approval"],publish:["批准发布","Release approval"],sign:["已阅签收","Read and acknowledged"]};
const events={draft:["提交受控修订","Revision submitted"],checked:["组长审核通过","Line review completed"],released:["批准发布","Released"],issued:["发起会签","Signature request issued"],signed:["签收","Acknowledged"]};
let pdfPage=1;
let pdfURL="",query="",filter="pending",deepLink=new URLSearchParams(location.hash.slice(1));
let signature=null,contactQuery="",readerRequest=0;
function illustration(){
  return `<div class="specimen sign-spec"><div class="spec-top"><span class="eyebrow">WI-017 / V1.0</span><small>LOT-A-001</small></div>
  <div class="spec-sheet"><span aria-hidden="true" class="file-tile">PDF</span><div><b>${t("装配记录核对作业指导书","Assembly record verification")}</b><small>${t("受控指导书 · A 线","Controlled instruction · Line A")}</small></div></div>
  <div class="sign-steps">${t("阅读确认","Confirm reading")} <i aria-hidden="true">→</i> ${t("手写签名","Sign by hand")} <i aria-hidden="true">→</i> ${t("签名回执","Receipt")}</div></div>`;
}
function clearPdf(){pdfPage=1;readerRequest++;if(pdfURL)URL.revokeObjectURL(pdfURL);pdfURL=""}
function resetDetail(){clearPdf();selected=null;signature=null;query="";contactQuery="";filter="pending"}
function current(){return state.versions.find(v=>v.id===selected)}
function docTitle(v){return v.title||t("装配记录核对作业指导书","Assembly record verification")}
function operation(v){
  if(v.stage==="released"&&v.assignments.some(a=>a.uid===user.id&&!a.signed_at))return "sign";
  if(v.author!==user.id&&v.kind==="controlled"){
    if(v.stage==="draft"&&user.role==="lead")return "check";
    if(v.stage==="checked"&&user.role==="manager")return "publish";
  }
  return "";
}
function syncDetail(){
  if(deepLink.toString()){
    let match=state.versions.find(v=>String(v.id)===deepLink.get("vid")||(v.doc===deepLink.get("doc")&&v.version===deepLink.get("rev")));
    if(deepLink.get("compose")){view="new";composeLot=deepLink.get("lot")||""}
    else if(match){if(selected!==match.id)clearPdf();selected=match.id;view="document"}
    deepLink=new URLSearchParams();
  }
  if(!current()){clearPdf();selected=state.versions.find(operation)?.id||state.versions[0]?.id}
}
window.addEventListener("hashchange",async()=>{
  deepLink=new URLSearchParams(location.hash.slice(1));
  if(user&&user.role!=="admin"){
    try{await reload()}catch(err){fail(err)}
  }
});
function tabs(){return [["home",t("文件收件箱","Document inbox")],["new",t("发起签字文件","Request signatures")],["contacts",t("常用联系人","Contacts")]]}
let composeLot="";
function peopleFor(line){return state.people.filter(p=>p.line==="*"||p.line===line)}
function lotOptions(line){return state.lots.filter(l=>l.line===line).map(l=>`<option ${composeLot===l.code?"selected":""}>${esc(l.code)}</option>`).join("")}
function members(line){return peopleFor(line).map(p=>`<label><input type="checkbox" name="signer" value="${esc(p.id)}"> ${esc(staffText(p.id))} · ${roleName(p.role)}</label>`).join("")}
function compose(){
  const line=user.line==="B"||composeLot.startsWith("LOT-B")?"B":"A";
  return `<section class="panel narrow"><div class="sectionhead"><h2>${t("发起签字文件","Request signatures")}</h2></div>
  <form id="compose" class="fields"><div class="twocol">${field(t("文件类型","Document type"),selectBox("docKind",Object.keys(kindNames).map(k=>[k,t(...kindNames[k])])))}${field(t("产线","Line"),`<select id="docLine">${(user.line==="*"?["A","B"]:[user.line]).map(l=>`<option ${line===l?"selected":""}>${l}</option>`).join("")}</select>`)}</div>
  <div class="twocol">${field(t("关联生产批次","Production lot"),`<select id="docLot">${lotOptions(line)}</select>`)}${field(t("指导书版本","Instruction revision"),`<input id="revision" value="1.1" maxlength="7">`)}</div>
  ${field(t("文件标题","Title"),'<input id="docTitle" maxlength="100">')}
  ${field(t("变更说明 / 签署事项","Change summary / purpose"),'<textarea id="summary" maxlength="400" required></textarea>')}
  <div id="signerBlock" hidden><b>${t("指定签署人","Assign signers")}</b><div id="signers" class="contact-list">${members(line)}</div></div>
  ${field(t("PDF 原件","Original PDF"),'<input id="pdf" type="file" accept=".pdf">')}
  <small id="kindHelp">${t("受控指导书须经组长审核、管理人员批准，随后生成本线作业员签收任务。","Controlled instructions require line and management approval before operator acknowledgement.")}</small>
  <div class="inline"><button class="primary" value="upload">${t("提交文件","Submit file")}</button><button value="sample" formnovalidate>${t("使用模拟 PDF 发起","Use sample PDF")}</button></div></form>
  <div class="samplelinks">${sampleLink("WI-017_v1.0.pdf","WI-017 V1.0")}${sampleLink("WI-017_v1.1.pdf","WI-017 V1.1")}${sampleLink("WI-018_v1.1.pdf","WI-018 V1.1")}</div></section>`;
}
const inboxNames={pending:["待我签字","Awaiting my signature"],sent:["我发起的","Sent"],cc:["抄送我的","Copied to me"],all:["全部可见","All visible"]};
function signActionLabel(action){
  if(action==="check")return t("去审核签字","Review and sign");
  if(action==="publish")return t("去批准签字","Approve and sign");
  return t("去签字","Read and sign");
}
function inboxRow(v){
  const action=operation(v);
  return `<li class="inbox-document"><span class="file-tile" aria-hidden="true">PDF</span><div><strong>${esc(docTitle(v))}</strong>
    <div class="mono">${esc(v.doc)} V${esc(v.version)} · ${esc(v.lot)}</div>
    <small>${t(...kindNames[v.kind])} · ${t(...stageNames[v.stage])} · ${t("发起人","Sender")} ${esc(staffText(v.author))}</small></div>
    ${button("pick",action?signActionLabel(action):t("查看文件","View document"),action?"primary":"",`data-id="${v.id}"`)}</li>`;
}
function inboxEmpty(q){
  if(q)return `<p>${t("当前筛选下没有匹配文件。","No documents match this search.")}</p>${button("clearSearch",t("清除搜索","Clear search"),"tiny")}`;
  if(filter!=="pending")return empty();
  return `<p>${t("工号","Employee")} ${esc(user.emp)} · ${t("当前没有待签任务。可以查看已发布文件和签署进度。","No signatures are due. View documents to check their signing status.")}</p>${button("filter",t("查看全部可见文件","View all visible documents"),"tiny",'data-id="all"')}`;
}
function signatureStatus(v){
  if(v.assignments.some(a=>a.uid===user.id&&a.signed_at))return t("你已签收此版本。签收时间见下方记录。","You have signed this revision. Your acknowledgement time is listed below.");
  if(v.stage==="archived")return t("此版本已归档。请到「待我签字」查看当前任务。","This revision is archived. Open your pending signatures to see current tasks.");
  if(v.stage==="completed")return t("指定人员已全部签署。","All assigned signers have signed.");
  if(v.stage==="draft")return t("当前等待所属产线的另一位组长审核签字。","Awaiting signature by an eligible line lead.");
  if(v.stage==="checked")return t("当前等待管理人员批准签字。","Awaiting a manager’s release signature.");
  if(v.receipts.some(r=>r.copied))return t("你收到的是抄送，可在下方查看回执。","You received a copy. See the receipt below.");
  return t("此文件的签署名单未包含当前工号。","Your employee ID is not on this document’s signer list.");
}
function inbox(){
  const all=state.versions;
  const sets={pending:all.filter(operation),sent:all.filter(v=>v.author===user.id),cc:all.filter(v=>v.receipts.some(r=>r.copied)),all};
  const q=query.trim().toLowerCase();
  const list=sets[filter].filter(v=>[v.doc,v.version,v.lot,docTitle(v),v.author,...v.assignments.flatMap(a=>[a.zh,a.en,a.emp])].some(k=>String(k).toLowerCase().includes(q)));
  return `<div class="metrics">${metric(t("待我签字","Awaiting my signature"),sets.pending.length)}${metric(t("我发起的文件","Sent documents"),sets.sent.length)}${metric(t("抄送给我","Copied to me"),sets.cc.length)}</div>
  <section class="panel"><div class="sectionhead"><h2>${t("文件收件箱","Document inbox")}</h2><form id="search" class="inline"><input id="query" aria-label="${t("查询文件","Find document")}" placeholder="${t("批次、文号、版本、工号","Lot, document, revision, employee")}" value="${esc(query)}"><button>${t("查询","Search")}</button></form></div>
  <div class="nav">${Object.keys(sets).map(k=>button("filter",`${t(...inboxNames[k])}  ${sets[k].length}`,k===filter?"active":"",`data-id="${k}"`)).join("")}</div>
  ${list.length?`<ul class="inbox-documents">${list.map(inboxRow).join("")}</ul>`:inboxEmpty(q)}</section>`;
}
function docPage(){
  const v=current();if(!v)return empty();
  const act=operation(v);
  const assign=v.assignments.map(a=>tr([esc(a[lang]),esc(a.emp),a.signed_at?badge(t("已签收","Signed"),"good"):badge(v.stage==="archived"?t("归档时未签","Unsigned at archive"):t("待签","Pending"),"warn"),dt(a.signed_at)]));
  return `<section class="lot-banner"><div><span>${lineName(v.line)}　/　${esc(v.lot)}</span><h2>${esc(v.doc)} <small>V${esc(v.version)}</small></h2><div>${esc(docTitle(v))}</div></div><div><span>${t(...kindNames[v.kind])}</span><b>${t(...stageNames[v.stage])}</b></div></section>
  <div class="grid"><div><section class="panel"><div class="sectionhead"><h2>${t("PDF 原件与网签","PDF and online signature")}</h2><span class="mono">${v.pages} ${t("页","pages")}</span></div><p>${esc(v.summary==="首次发布 / Initial release"?t("首次发布","Initial release"):v.summary)}</p><div class="inline">${act?button("online",pdfURL?t("在线签名","Sign online"):t("阅读原件并签字","Read PDF to sign"),"primary"):""}${(!act||pdfURL)?button("open",t("打开 PDF 原件","Open original PDF"),act?"":"blue"):""}${pdfURL?`<a href="${pdfURL}" class="btn" download="${esc(v.doc)}.pdf">${t("下载原件","Download PDF")}</a>`:""}</div>
  <p class="${act?"hint":"note"}">${act?(pdfURL?t("阅读下方 PDF 后，点「在线签名」。","Read the PDF below, then select Sign online."):t("先打开此版本原件，再确认阅读并手写签名。","Open this revision, read it, then confirm and sign."))+" · "+t(...signTypes[act]):signatureStatus(v)}</p>
  ${pdfURL?`<div class="inline"><button data-act="prevPage" ${pdfPage<=1?"disabled":""}>${t("上一页","Previous page")}</button><span>${t("页码","Page")} ${pdfPage} / ${v.pages}</span><button data-act="nextPage" ${pdfPage>=v.pages?"disabled":""}>${t("下一页","Next page")}</button></div><img class="pdf-page" src="${apiRoot}version/${v.id}/page/${pdfPage}" alt="${t("原始 PDF 第 ","Original PDF page ")}${pdfPage}">`:""}</section>
  <section class="panel"><h2>${t("签名回执","Signature receipts")}</h2>${v.receipts.length?v.receipts.map(r=>`<div class="receipt"><div class="sectionhead"><b>#${r.id}　${esc(staffText(r.uid))}</b>${badge(t(...signTypes[r.action]),"good")}</div><div>${dt(r.stamp)}</div><small>${t("抄送","CC")} · ${esc(r.cc.map(c=>staffText(c.recipient)).join(", ")||"—")}</small><p><a class="btn tiny" href="${apiRoot}receipt/${r.id}/pdf?lang=${lang}" download>${t("下载带手写签名的 PDF","Download PDF with signature")} ↓</a></p></div>`).join(""):empty()}</section>
  <section class="panel"><h2>${t("指派与签收","Assigned signers")}</h2>${assign.length?table([t("人员","Name"),t("工号","Employee ID"),t("状态","Status"),t("确认时间","Signed at")],assign):empty()}</section></div>
  <aside><section class="panel"><h3>${t("流转记录","Document timeline")}</h3><ol class="timeline">${v.events.map(e=>`<li><b>${t(...events[e.action])}</b><small>${esc(staffText(e.actor))} · ${dt(e.stamp)}</small></li>`).join("")}</ol><hr class="line"><small>SHA-256</small><div class="mono">${v.sha}</div></section>
  <section class="panel"><h3>${t("疑问与更正","Questions and corrections")}</h3>${v.notes.map(n=>`<p>${esc(n.note)}<br><small>${esc(staffText(n.actor))} · ${dt(n.stamp)}</small></p>`).join("")}<form id="docNote" class="fields">${selectBox("noteKind",[["question",t("反馈疑问","Ask a question")],...(v.receipts.some(r=>r.uid===user.id)?[["correction",t("追加签后更正说明","Append correction")]]:[])])}<textarea id="noteText" required maxlength="500" aria-label="${t("反馈内容","Feedback")}"></textarea><button>${t("追加记录","Add note")}</button></form></section></aside></div>`;
}
function contactPage(){
  return `<section class="panel narrow"><div class="sectionhead"><h2>${t("常用联系人","Frequent contacts")}</h2><span>${state.favorites.length}</span></div>
  ${field(t("按工号或姓名检索人员","Search by employee ID or name"),`<input id="contactSearch" value="${esc(contactQuery)}" placeholder="2001">`)}<div id="contactResults" class="contact-list">${contactRows()}</div></section>`;
}
function contactRows(){
  const q=contactQuery.trim().toLowerCase();
  const matches=state.people.filter(p=>p.id!==user.id&&(q?[p.emp,p.zh,p.en].some(x=>x.toLowerCase().includes(q)):state.favorites.includes(p.id)));
  return matches.map(p=>`<div class="record"><span><b>${esc(staffText(p.id))}</b><br><small>${roleName(p.role)} · ${lineName(p.line)}</small></span>${button("favorite",state.favorites.includes(p.id)?t("移出常用","Remove"):t("加入常用","Add contact"),"tiny",`data-id="${esc(p.id)}"`)}</div>`).join("")||`<div class="empty">${t("输入工号或姓名查找联系人。","Enter an employee ID or name to find contacts.")}</div>`;
}
function screen(){return view==="new"?compose():view==="document"?docPage():view==="contacts"?contactPage():inbox()}
document.addEventListener("input",e=>{if(e.target.id==="contactSearch"){contactQuery=e.target.value;$("contactResults").innerHTML=contactRows()}});
document.addEventListener("change",e=>{
  if(e.target.id==="docKind"){const controlled=e.target.value==="controlled";$("signerBlock").hidden=controlled;$("revision").disabled=!controlled;$("kindHelp").textContent=controlled?t("组长审核后由管理人员批准发布。","Line review precedes management release."):t("发起后立即投递给指定签署人。","The file goes directly to the assigned signers.")}
  if(e.target.id==="docLine"){const l=e.target.value;$("docLot").innerHTML=lotOptions(l);$("signers").innerHTML=members(l);$("revision").value="1.1"}
});
async function openOriginal(){
  const v=current(),owner=user.id,request=++readerRequest;
  const blob=await api(`version/${v.id}/open`,{},true);
  if(request!==readerRequest||view!=="document"||user?.id!==owner||current()?.id!==v.id)return;
  clearPdf();pdfURL=URL.createObjectURL(blob);render();
}
async function onAction(a,id){
  if(a==="filter"){filter=id;render();return}
  if(a==="clearSearch"){query="";render();return}
  if(a==="pick"){
    clearPdf();selected=Number(id);view="document";render();
    if(current()&&operation(current()))await openOriginal();
    return;
  }
  if(a==="prevPage" || a==="nextPage"){
    pdfPage=Math.max(1, Math.min(current().pages, pdfPage+(a==="nextPage"?1:-1)));
    render();return;
  }
  if(a==="open"){await openOriginal();return}
  if(a==="favorite"){const add=!state.favorites.includes(id);await api("contacts",{person:id,add});state.favorites=add?[...state.favorites,id]:state.favorites.filter(k=>k!==id);$("contactResults").innerHTML=contactRows();return}
  if(a==="online"){
    if(pdfURL)await beginSigning();
    else await openOriginal();
  }
}
async function onForm(id,mode){
  if(id==="search"){query=$("query").value;render();return}
  if(id==="docNote"){await api(`version/${selected}/note`,{kind:$("noteKind").value,note:$("noteText").value});await reload();return}
  if(id==="compose"){
    const sample=mode==="sample",kind=$("docKind").value;
    const body={kind,line:$("docLine").value,lot:$("docLot").value,version:$("revision").value,title:$("docTitle").value,summary:$("summary").value,sample,signers:[...document.querySelectorAll('[name="signer"]:checked')].map(e=>e.value)};
    if(sample){body.summary||=t("批次记录与第二人核对","Batch record and second-person check");if(!body.title&&kind!=="controlled")body.title=t(...kindNames[kind])+" · "+body.lot}
    else body.file=await file64($("pdf").files[0]);
    const result=await api("version",body);clearPdf();selected=result.id;view="document";await reload();notifyPair("已提交文件。","Document submitted.");
  }
}
