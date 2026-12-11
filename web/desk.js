"use strict";
function mountDialog(html,onCancel){
  const dialog=document.createElement("dialog");
  dialog.className="signature-dialog";dialog.setAttribute("aria-labelledby","dialogTitle");dialog.innerHTML=button("lang",t("English","中文"),"tiny dialog-language")+html;
  document.body.append(dialog);
  if(typeof dialog.showModal==="function")dialog.showModal();else dialog.setAttribute("open","");
  dialog.addEventListener("cancel",e=>{e.preventDefault();onCancel()});
  dialog.addEventListener("click", event => {
    if(event.target.closest("[data-act=lang]")) {
      event.stopPropagation();
      rerenderLanguage();
      dialog.querySelector(".dialog-language").textContent=t("English","中文");
      dialog.dispatchEvent(new Event("translate"));
    }
  });
  return dialog;
}
async function beginSigning(){
  const v=current(),action=v&&operation(v);
  if(!v||!action||!pdfURL||document.querySelector("dialog[open]"))return;
  const prompt=mountDialog(`<h2 id="dialogTitle">${t("请确认已阅读完相关指导书或文件","Confirm you have read the document")}</h2>
  <p>${esc(docTitle(v))} · ${esc(v.doc)} V${esc(v.version)}</p><div class="note">${t("本次签署用途","Signature purpose")} · ${t(...signTypes[action])}</div>
  <div class="inline"><button type="button" id="backToPdf" autofocus>${t("返回阅读","Return to PDF")}</button><button type="button" class="primary" id="consent">${t("已阅读，开始签名","I have read it. Start signing")}</button></div>`,()=>prompt.remove());
  prompt.addEventListener("translate", () => {
    $("dialogTitle").textContent=t("请确认已阅读完相关指导书或文件","Confirm you have read the document");
    prompt.querySelector("p").textContent=docTitle(v)+" · "+v.doc+" V"+v.version;
    prompt.querySelector(".note").textContent=t("本次签署用途","Signature purpose")+" · "+t(...signTypes[action]);
    $("backToPdf").textContent=t("返回阅读","Return to PDF");
    $("consent").textContent=t("已阅读，开始签名","I have read it. Start signing");
  });
  $("backToPdf").onclick=()=>prompt.remove();
  $("consent").onclick=async e=>{
    e.target.disabled=true;
    try{
      const result=await api(`version/${v.id}/consent`,{confirmed:true,sha:v.sha,action});
      prompt.remove();await signatureBoard(v,action,result.token);
    }catch(err){fail(err);e.target.disabled=false}
  };
}
async function signatureBoard(v,action,token){
  const cc=new Set(),strokes=[];
  let busy=false,active=null,mode="frequent",query="";
  const dialog=mountDialog(`<h2 id="dialogTitle">${t("手写网签","Handwritten signature")}</h2><p>${esc(v.doc)} V${v.version} · ${t(...signTypes[action])} · ${esc(staffText(user.id))}</p>
  <label>${t("请在框内签名","Sign inside the box")}</label>
  <canvas id="inkPad" width="900" height="260" aria-label="${t("手写签名区","Signature pad")}"></canvas>
  <details class="cc-panel" open><summary>${t("抄送人（可选）","Copy recipients (optional)")}</summary><div id="ccChips"></div>
  <div class="inline"><button type="button" id="frequent">${t("常用联系人","Frequent contacts")}</button><button type="button" id="lookup">${t("工号检索","Employee search")}</button></div>
  <input id="ccQuery" placeholder="${t("输入工号或姓名","Enter employee ID or name")}" aria-label="${t("检索抄送人","Find copy recipients")}"><div id="ccList" class="contact-list"></div></details>
  <p id="inkError" class="inline-error" role="alert"></p><div class="inline"><button type="button" id="abandon">${t("放弃本次签名","Abandon signature")}</button>
  <button type="button" class="primary" id="commitInk">${t("提交签名结果","Submit signature")}</button></div>`,()=>abandon());
  const canvas=$("inkPad"),ctx=canvas.getContext("2d");
  function draw(stroke){
    if(!ctx||!stroke.length)return;
    ctx.strokeStyle="#14283c";ctx.lineWidth=3;ctx.lineCap="round";ctx.lineJoin="round";ctx.beginPath();
    stroke.forEach(([x,y],i)=>{if(i)ctx.lineTo(x*canvas.width,y*canvas.height);else ctx.moveTo(x*canvas.width,y*canvas.height)});ctx.stroke();
  }
  function add(e){
    const rect=canvas.getBoundingClientRect();if(!rect.width||!rect.height)return;
    const limit=x=>Number(Math.max(0,Math.min(1,x)).toFixed(4));
    const line=strokes.at(-1),pt=[limit((e.clientX-rect.left)/rect.width),limit((e.clientY-rect.top)/rect.height)];
    if(line.length>=2000||line.length&&line.at(-1)[0]===pt[0]&&line.at(-1)[1]===pt[1])return;
    line.push(pt);draw(line.slice(-2));
  }
  canvas.onpointerdown=e=>{
    if(busy||active!==null||e.button!==0||strokes.length>=120)return;
    e.preventDefault();active=e.pointerId;strokes.push([]);canvas.setPointerCapture?.(e.pointerId);add(e);
  };
  canvas.onpointermove=e=>{if(e.pointerId===active)add(e)};
  canvas.onpointerup=e=>{if(e.pointerId===active){add(e);active=null}};
  canvas.onpointercancel=canvas.onlostpointercapture=()=>{active=null};
  function list(){
    const eligible=peopleFor(v.line).filter(p=>p.id!==user.id&&(v.kind!=="controlled"||action!=="check"||p.role!=="operator"||p.id===v.author));
    const q=query.trim().toLowerCase();
    const matches=eligible.filter(p=>mode==="frequent"?state.favorites.includes(p.id):[p.emp,p.zh,p.en].some(x=>x.toLowerCase().includes(q)));
    $("ccList").innerHTML=matches.map(p=>`<div class="record"><label><input type="checkbox" value="${esc(p.id)}" ${cc.has(p.id)?"checked":""}> ${esc(staffText(p.id))}<br><small>${roleName(p.role)} · ${lineName(p.line)}</small></label><button type="button" class="tiny" data-contact="${esc(p.id)}">${state.favorites.includes(p.id)?t("移出常用","Remove favorite"):t("加入常用","Add favorite")}</button></div>`).join("")||`<small>${t("暂无匹配。可按工号检索并添加常用联系人。","No matches. Search by employee ID to add a frequent contact.")}</small>`;
    $("ccChips").textContent=cc.size?[...cc].map(staffText).join(" · "):t("未选择抄送人","No copy recipients selected");
    $("frequent").className=mode==="frequent"?"blue":"";$("lookup").className=mode==="search"?"blue":"";
  }
  dialog.addEventListener("translate", () => {
    $("dialogTitle").textContent=t("手写网签","Handwritten signature");
    dialog.querySelector("p").textContent=v.doc+" V"+v.version+" · "+t(...signTypes[action])+" · "+staffText(user.id);
    dialog.querySelector("label").textContent=t("请在框内签名","Sign inside the box");
    canvas.setAttribute("aria-label",t("手写签名区","Signature pad"));
    dialog.querySelector("summary").textContent=t("抄送人（可选）","Copy recipients (optional)");
    $("ccQuery").placeholder=t("输入工号或姓名","Enter employee ID or name");
    $("ccQuery").setAttribute("aria-label",t("检索抄送人","Find copy recipients"));
    $("frequent").textContent=t("常用联系人","Frequent contacts");
    $("lookup").textContent=t("工号检索","Employee search");
    $("abandon").textContent=t("放弃本次签名","Abandon signature");
    $("commitInk").textContent=t("提交签名结果","Submit signature");
    const error=Object.values(errors).find(pair=>pair.includes($("inkError").textContent));
    if(error) $("inkError").textContent=t(...error);
    list();
  });
  $("frequent").onclick=()=>{mode="frequent";query="";$("ccQuery").value="";list()};
  $("lookup").onclick=()=>{mode="search";list();$("ccQuery").focus()};
  $("ccQuery").oninput=e=>{query=e.target.value;mode="search";list()};
  $("ccList").onchange=e=>{if(e.target.type==="checkbox"){if(e.target.checked)cc.add(e.target.value);else cc.delete(e.target.value);list()}};
  $("ccList").onclick=async e=>{
    const id=e.target.closest("[data-contact]")?.dataset.contact;if(!id)return;
    try{const add=!state.favorites.includes(id);await api("contacts",{person:id,add});state.favorites=add?[...state.favorites,id]:state.favorites.filter(k=>k!==id);list()}catch(err){$("inkError").textContent=t(...(errors[err.message]||errors.network))}
  };
  async function abandon(){
    if(busy)return;busy=true;
    try{await api(`version/${v.id}/abandon`,{token});dialog.remove();notifyPair("本次笔迹已放弃。","Signature discarded.")}
    catch(err){busy=false;$("inkError").textContent=t(...(errors[err.message]||errors.network))}
  }
  $("abandon").onclick=abandon;
  $("commitInk").onclick=async()=>{
    if(busy)return;
    if(!strokes.some(line=>line.length>=2)){$("inkError").textContent=t(...errors.ink);return}
    busy=true;$("commitInk").disabled=true;
    try{
      await api(`version/${v.id}/${action}`,{token,sha:v.sha,cc:[...cc],strokes});
      dialog.remove();await reload();notifyPair("签名回执已保存，所选人员已收到抄送。","Receipt saved and copies delivered to the selected recipients.");
    }catch(err){busy=false;if(dialog.isConnected){$("commitInk").disabled=false;$("inkError").textContent=t(...(errors[err.message]||errors.network))}else fail(err)}
  };
  list();
}
