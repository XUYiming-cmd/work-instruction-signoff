"use strict";
let accountPage="",ticketRef="";
roles.qa=["质量人员","Quality engineer"];roles.admin=["账号管理员","Account administrator"];
const accountStatuses={open:["待处理","Open"],approve:["已开通","Approved"],reject:["已驳回","Declined"],resolve:["已处理","Resolved"],disable:["已停用","Disabled"],enable:["已启用","Enabled"],adjust:["已调岗","Reassigned"]};
Object.assign(errors,{
 sameSpec:["当前标准与本批锁定的版本相同。","The current standard matches this lot’s pinned revision."],
 ticket:["请核对工号、姓名和申报内容。","Check the employee ID, name and request."],password:["密码长度须为 8–100 个字符。","Choose a password of 8–100 characters."],
 empUsed:["该工号已有账号或待审申请。","This employee ID already has an account or pending request."],assignee:["请在授权产线范围内选择有效人员。","Select active employees in the document’s line scope."],
 lotFields:["请核对批次编号、工单、数量及产线。","Check the lot, work order, quantity and line."],wrongStation:["实测表的型号或工位与当前任务不符。","The model or station does not match this assignment."],
 incomplete:["全部工位完成后才能结案。","Complete every station before closing the lot."],openIssues:["该表仍有异常，请退回或转交处理。","Resolve the flagged readings before accepting the station."],
 noCandidates:["未识别到含型号、工位和数值范围的参数行。","No parameter lines with a model, station and numeric range were identified."],selectItems:["请选择至少一项可核实的参数。","Select at least one verified candidate."],
 docFields:["请填写文件标题、说明和签署人。","Provide a title, description and signers."],selfReview:["请由另一位授权人员签署审核或批准意见。","A different authorized employee must review or release this document."],
 ink:["请在签名区手写签名后提交。","Add your handwritten signature before submitting."],readConfirm:["请重新打开原件并确认阅读后签名。","Reopen the original and confirm reading before signing."]
});
const byId=(id)=>state.people?.find(p=>p.id===id);
function staffText(id){const p=byId(id);return p?`${p[lang]} · ${p.emp}`:id}
function selectBox(id,opts){return `<select id="${id}">${opts.map(([v,s])=>`<option value="${esc(v)}">${esc(s)}</option>`).join("")}</select>`}
function accountNav(){
  return `<div class="samplelinks">${button("account",""+t("申请账号","Request an account"),"plain",'data-id="apply"')}${button("account",t("账号异常申报","Report account issue"),"plain",'data-id="incident"')}${button("account",t("查受理进度","Track request"),"plain",'data-id="track"')}</div>`;
}
function publicForm(){
  const track=accountPage==="track",apply=accountPage==="apply";
  const department=t("岗位","Role");
  const title=track?t("查询受理进度","Track request"):apply?t("申请车间账号","Request an account"):t("账号异常申报","Report account issue");
  return `<section class="panel narrow"><div class="sectionhead"><h2>${title}</h2>${button("account",t("返回登录","Back to sign-in"),"tiny",'data-id=""')}</div>
  <form id="accountRequest" class="fields">${field(t("工号","Employee ID"),'<input id="emp" required pattern="[0-9]{4,10}" maxlength="10" placeholder="1001">')}
  ${track?field(t("受理编号","Request reference"),`<input id="ref" value="${esc(ticketRef)}" required>`):
  `${field(t("姓名","Full name"),'<input id="pname" required maxlength="50">')}
  ${apply?`<div class="twocol">${field(department,selectBox("requestedRole",Object.keys(roles).filter(k=>k!=="admin").map(k=>[k,roleName(k)])))}${field(t("所属产线","Assigned line"),selectBox("requestedLine",["A","B"].map(k=>[k,lineName(k)])))}</div>${field(t("设置登录密码","Choose sign-in password"),'<input type="password" minlength="8" maxlength="100" id="newPw" autocomplete="new-password" required>')}`:""}
  ${field(t("部门及申请原因／异常详情","Department and request details"),'<textarea id="requestNote" required maxlength="500"></textarea>')}`}
  <button class="primary">${track?t("查询","Look up"):t("提交申请单","Submit request")}</button></form><div id="ticketResult" role="status"></div></section>`;
}
async function accountSubmit(){
  if(accountPage==="track"){
    const r=await api("account/status",{emp:$("emp").value,ref:$("ref").value.trim()});
    $("ticketResult").innerHTML=`<p class="note">${esc(r.ref)} · ${t(...accountStatuses[r.status])}<br>${esc(r.resolution)}</p>`;return;
  }
  const r=await api("account/ticket",{kind:accountPage,emp:$("emp").value,name:$("pname").value,role:$("requestedRole")?.value||"operator",line:$("requestedLine")?.value||"A",note:$("requestNote").value,password:$("newPw")?.value});
  ticketRef=r.ref;accountPage="track";render();$("ticketResult").innerHTML=`<p class="note">${t("请保存受理编号","Save your tracking reference")} <b>${esc(r.ref)}</b></p>`;
}
function adminDesk(){
  const open=state.tickets.filter(r=>r.status==="open");
  return `<div class="metrics">${metric(t("待处理","Open requests"),open.length)}${metric(t("开通申请","Account requests"),state.tickets.filter(r=>r.kind==="apply").length)}${metric(t("异常申报","Incident reports"),state.tickets.filter(r=>r.kind==="incident").length)}</div>`+state.tickets.map(r=>`<section class="panel"><div class="sectionhead"><h3>${esc(r.name)} · ${esc(r.emp)}</h3>${badge(t(...accountStatuses[r.status]),r.status==="open"?"warn":"good")}</div><small>${esc(r.ref)} · ${r.kind==="apply"?t("申请账号","Access request"):t("异常申报","Account incident")} · ${roleName(r.role)} · ${lineName(r.line)} · ${dt(r.created)}</small><p>${esc(r.note)}</p>
  ${r.status==="open"?`<form id="resolve-${r.ref}" class="fields"><div class="twocol">${field(t("处理动作","Decision"),`<select name="action">${(r.kind==="apply"?["approve","reject"]:["resolve","disable","enable","adjust"]).map(k=>`<option value="${k}">${t(...accountStatuses[k])}</option>`).join("")}</select>`)}${field(t("处理说明","Resolution"),'<input name="resolution" maxlength="500" required>')}</div>${r.kind==="incident"?`<div class="twocol">${field(t("调岗时指定岗位","Role for reassignment"),`<select name="role">${Object.keys(roles).filter(k=>k!=="admin").map(k=>`<option value="${k}">${roleName(k)}</option>`).join("")}</select>`)}${field(t("调岗时指定产线","Line for reassignment"),'<select name="line"><option>A</option><option>B</option></select>')}</div>`:""}<button class="blue">${t("登记处理结果","Save decision")}</button></form>`:`<div class="note">${esc(r.resolution)} · ${esc(r.agent)} · ${dt(r.stamp)}</div>`}</section>`).join("")+(!state.tickets.length?`<div class="panel">${empty()}</div>`:"");
}
