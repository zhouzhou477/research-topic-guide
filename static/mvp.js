"use strict";
const steps=["导入文献","确认范围","核查缺口","比较选题","导出简报"];
const $=q=>document.querySelector(q);
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const selected=readSession();
let state=null, draft=null, v=null, step=selected.step, message="", tone="", uploading=false, busy=false;
let saves=Promise.resolve(), saveTimer=null;

function readSession(){
  try{return JSON.parse(sessionStorage.getItem("topic-mvp-view"))||{step:0,id:null}}catch{return {step:0,id:null}}
}
function remember(){
  try{sessionStorage.setItem("topic-mvp-view",JSON.stringify({step,id:v?.id??null}))}catch{/* optional */}
}
const btn=(label,a,style="",id="",data="")=>`<button class="btn ${style}" data-action="${a}" data-id="${esc(id)}" ${data}>${esc(label)}</button>`;
const tag=(label,style="")=>`<span class="pill ${style}">${esc(label)}</span>`;
const statusNames={readable:"可纳入",partial:"部分可读",failed:"无法解析",duplicate:"重复"};
const fields={question:"研究问题",object:"对象或材料",method:"方法",finding:"主要发现",limitation:"局限"};
const comparison={question:"研究问题",scope:"范围",value:"价值",data:"数据或材料",method:"方法",time:"时间",novelty_check:"创新性待核",next_step:"补查动作"};
const stateStyle={readable:"green",partial:"amber",failed:"red",duplicate:"amber"};
const conditionsText={yes:"可取得",no:"不可取得",unknown:"待核"};
const options=(o,value)=>Object.entries(o).map(([id,label])=>`<option value="${esc(id)}" ${String(id)===String(value)?"selected":""}>${esc(label)}</option>`).join("");
const getDoc=id=>state.documents.find(d=>d.id===id);
const active=()=>v?.status==="completed";
const different=(a,b)=>JSON.stringify([...a.ids].sort())!==JSON.stringify([...b.ids].sort()) ||
  a.topic!==b.topic||["data_access","weeks","methods"].some(k=>String(a.conditions[k]??"")!==String(b.conditions[k]??""));
const hasChanges=()=>active()&&different(v,draft);

async function api(url, method="GET", data=undefined){
  const headers={};
  if(data!==undefined&&!(data instanceof FormData)){headers["Content-Type"]="application/json";data=JSON.stringify(data)}
  const res=await fetch(url,{method,headers,body:data});
  const value=await res.json().catch(()=>({error:"返回格式不受支持，请重试。"}));
  if(!res.ok)throw Error(value.error||`请求失败 ${res.status}`);
  return value;
}
function announce(text,kind=""){message=text;tone=kind}
function saveLater(){
  clearTimeout(saveTimer);
  saveTimer=setTimeout(saveNow,300);
  $("#save-status").textContent="等待保存草稿";
}
function saveNow(){
  clearTimeout(saveTimer);saveTimer=null;
  const snapshot=JSON.parse(JSON.stringify(draft));
  saves=saves.catch(()=>{}).then(async()=>{
    await api("/api/draft","PATCH",snapshot);
    $("#save-status").textContent="草稿已保存";
  }).catch(ex=>{announce(ex.message,"error");render();throw ex});
  saves.catch(()=>{});
  return saves;
}
async function refresh(){
  state=await api("/api/state");
  draft=structuredClone(state.draft);
}
function move(i){step=i;remember();render();window.scrollTo(0,0);$("#page-title")?.focus({preventScroll:true})}
function page(title,lead,body){
  return `<section class="hero"><div class="eyebrow">论文选题 · ${esc(steps[step])}</div><h1 id="page-title" tabindex="-1">${esc(title)}</h1><p>${esc(lead)}</p></section>`+body;
}
function showDialog(title,html){
  $("#dialog-title").textContent=title;$("#dialog-body").innerHTML=html;if(!$("#dialog").open)$("#dialog").showModal();
}
function noAnalysis(){
  return `<div class="panel"><h2>暂无可查看的完成版本</h2><p class="quiet">确认至少一篇可读的 PDF，然后运行分析。</p>${btn("去确认范围","go","primary",1)}</div>`;
}
function versionBar(){
  if(!state.versions.length)return "";
  const all=Object.fromEntries(state.versions.map(a=>[a.id,`${a.version} · ${a.ids.length} 篇 · ${{completed:"完成",failed:"失败",running:"进行中"}[a.status]}`]));
  return `<div class="panel"><div class="form-row"><label for="versions">分析版本</label><select id="versions"><option value="">选择历史版本</option>${options(all,v?.id)}</select>
   ${v?tag(hasChanges()?"草稿已有更改":"当前快照",hasChanges()?"amber":"blue"):""}</div>
   ${v?`<p class="small quiet">纳入 ${v.ids.length} 篇 · ${v.documents.map(d=>esc(d.title)).join("、")}。主题：${esc(v.topic||"未指定")}。</p>`:""}
   ${hasChanges()?`<p class="banner warning">此版本保留原来的范围和条件。请返回确认范围提交新分析。</p>`:""}
   ${v?.status==="running"?`<p class="banner">该快照正在分析。 ${btn("更新状态","reload-version","mini")}</p>`:""}
   ${v?.status==="failed"?`<p class="banner error">${esc(v.error||"分析未完成。")} ${btn("重试该快照","retry","mini")}</p>`:""}</div>`;
}
function importView(){
  const files=state.documents.map(d=>`<li><div class="filename"><strong>${esc(d.filename)}</strong><div class="small quiet">${d.page_count} 页 · ${esc(d.error||"在本机读取")}</div></div>${tag(statusNames[d.status],stateStyle[d.status])}</li>`).join("");
  return page("从你的 PDF 开始","上传内容只在这台电脑读取。导入后逐篇确认进入本次分析的材料。",`
    <div class="panel drop" id="drop"><h2>导入 PDF 正文</h2><p class="quiet">可多选或拖入。每批最多 ${state.limits.files} 份，单份最多 ${state.limits.bytes/1048576} MiB、${state.limits.pages} 页。纯扫描件或加密件可另存可读副本后重新导入。</p>
    ${btn(uploading?"正在读取 PDF":"选择 PDF 文件","pick","primary","",uploading?"disabled":"")}<input type="file" id="files" accept=".pdf,application/pdf" multiple hidden>
    ${uploading?'<p role="status">正在解析，已入库文件将保留。</p>':""}</div>
    <div class="panel"><h2>文献清单 · ${state.documents.length} 份</h2>${files?`<ul class="files">${files}</ul>`:"<p class='empty'>尚未导入文献。</p>"}
    <div class="controls">${btn("去确认范围","go","primary",1)}</div></div>`);
}
function scopeView(){
  const rows=state.documents.map(d=>{
    const readable=["readable","partial"].includes(d.status);
    return `<tr><td><strong>${esc(d.title)}</strong><div class="small quiet">${esc(d.author||"作者未提取")}</div><div class="small quiet">${esc(d.filename)}</div></td>
    <td>${tag(statusNames[d.status],stateStyle[d.status])}<div class="small">${d.failed_pages.length?`不可读页：${d.failed_pages.join("、")}`:""}</div></td>
    <td class="small">${readable?Object.entries(fields).map(([key,label])=>`<div><b>${label}</b> ${d.profile[key]?`${esc(d.profile[key].quote)}（第 ${d.profile[key].page} 页）`:"未提取"}</div>`).join(""):esc(d.error)}</td>
    <td>${readable?`<label><input class="scope-check" type="checkbox" data-id="${d.id}" ${draft.ids.includes(d.id)?"checked":""}> 纳入</label>`:"不计入"}
    <div class="padded">${btn("删除","delete-check","mini danger",d.id)}</div></td></tr>`;
  }).join("");
  const available=state.documents.filter(d=>["readable","partial"].includes(d.status));
  const unread=state.documents.filter(d=>d.status==="failed");
  const dupe=state.documents.filter(d=>d.status==="duplicate");
  const themes=available.filter(d=>d.title!==d.filename).slice(0,4);
  return page("确认本次分析范围","可单篇或批量纳入。重复件只计作一篇独立证据，未纳入的文献不会用于本次分析。",`
    <div class="panel"><div class="form-row"><label for="topic">研究方向（可留空）</label><input type="text" id="topic" maxlength="180" value="${esc(draft.topic)}" placeholder="例如：研究对象、使用情境或想核对的主题"></div>
    ${themes.length?`<details><summary>从文献标题选择主题线索</summary><div class="actions">${themes.map(d=>btn(d.title,"use-theme","mini",d.id)).join("")}</div></details>`:""}</div>
    <div class="panel"><div class="pills">${tag(`纳入 ${draft.ids.length} 篇`,"green")}${tag(`可读未纳入 ${available.length-draft.ids.length} 篇`)}${tag(`重复 ${dupe.length} 份`,"amber")}${tag(`无法解析 ${unread.length} 份`,"red")}</div>
    <div class="actions padded">${btn("纳入全部可读","all","mini")}${btn("清空纳入范围","none","mini")}</div>
    ${rows?`<div class="scroll padded"><table><thead><tr><th>材料</th><th>读取状态</th><th>文献要点</th><th>范围决定</th></tr></thead><tbody>${rows}</tbody></table></div>`:"<p class='empty'>还没有文献，请先导入 PDF。</p>"}
    <div class="controls actions">${btn("返回导入","go","",0)}${btn(busy?"分析进行中":"确认范围并开始分析","run","primary","","id=run "+(busy?"disabled":""))}</div></div>`);
}
const refButtons=(gap)=>gap.evidence.map((e,i)=>btn(`${e.role} · 第 ${e.page} 页`,"evidence","mini",gap.id+":"+i)).join(" ");
function gapsView(){
  const cards=!active()?"":v.gaps.map(g=>`<article class="card"><div class="pills">${tag(g.type,"blue")}${tag(g.source)}${tag(g.status,"amber")}</div>
    <h3 class="padded">${esc(g.title)}</h3><div class="small quiet">核查维度 · ${esc(g.dimension)}</div><div class="actions padded">${refButtons(g)}</div><p><strong>下一步</strong>　${esc(g.next_step)}</p></article>`).join("");
  return page("核查缺口与原文证据","候选线索只基于本次纳入的文献。可打开原文页核对，对照不同研究的范围和方法。", versionBar()+(active()?`
    <div class="panel stack"><p class="banner">${esc(v.method_note)}</p>
    ${cards||`<p class="empty">没有足够证据支持缺口。${esc(v.follow_up)}</p>`}
    <div class="actions">${btn("返回范围确认","go","",1)}${btn("去比较选题","go","primary",3,"id=compare")}</div></div>`:noAnalysis()));
}
function compareView(){
  if(!active())return page("比较候选选题","按原文证据和可获得的资料比较选题。",versionBar()+noAnalysis());
  const best=v.candidates.find(c=>c.id===v.recommendation);
  const table=v.candidates.length?`<div class="scroll"><table class="compare"><thead><tr><th scope="col">比较维度</th>
    ${v.candidates.map(c=>`<th scope="col">${esc(c.title)}<br>${tag(c.feasibility,c.feasibility==="可行"?"green":c.feasibility==="有条件"?"amber":"red")}</th>`).join("")}</tr></thead><tbody>
    ${Object.entries(comparison).map(([key,label])=>`<tr><th scope="row">${label}</th>${v.candidates.map(c=>`<td>${esc(c[key])}</td>`).join("")}</tr>`).join("")}
    <tr><th scope="row">证据和反证</th>${v.candidates.map(c=>`<td>${refButtons(v.gaps.find(g=>g.id===c.gap_id))}</td>`).join("")}</tr>
    <tr><th scope="row">本人决定</th>${v.candidates.map(c=>`<td>${btn(v.decision?.choice===c.id?"已选为优先题":"选择此题","choose","mini",c.id)}</td>`).join("")}</tr>
    </tbody></table></div>`:`<p class="empty">0 个合格候选。${esc(v.follow_up)}</p>`;
  return page("比较选题与可行性","补充可获得的资料和可投入时间，重新分析后对比优先建议。",versionBar()+`
    <div class="panel"><h2>我的研究条件</h2><div class="form-row padded">
    <label for="data-access">资料可得性</label><select id="data-access">${options(conditionsText,draft.conditions.data_access)}</select>
    <label for="weeks">可投入周数</label><input id="weeks" type="number" min="1" max="520" inputmode="numeric" placeholder="待核" value="${esc(draft.conditions.weeks??"")}">
    <label for="methods">方法条件（可选）</label><input id="methods" type="text" maxlength="180" value="${esc(draft.conditions.methods)}"></div>
    <p class="small quiet">时间为规划参考。方法条件可影响排序，具体适用性由本人核对。</p><div class="padded">${btn(busy?"分析中":"按当前条件重新分析","run","primary","","id=run "+(busy?"disabled":""))}</div></div>
    <div class="panel"><h2>${best?`优先建议 · ${esc(best.title)}`:"建议暂缓选题"}</h2><p>${esc(v.recommendation_reason)}</p>
    ${best?`<div class="actions">${btn("采纳系统建议","choose","primary",best.id)}</div>`:""}</div>
    <div class="panel"><h2>候选比较 · ${v.candidates.length} 题</h2>${table}
    ${v.decision?.choice==="pause"?'<p class="banner">已记录本人决定：暂缓选题。</p>':""}
    <div class="controls actions">${btn("返回缺口","go","",2)}${btn("记录暂缓","choose","","pause")}${btn("查看简报","go","primary",4,"id=export")}</div></div>`);
}
function exportView(){
  if(!active())return page("核对并导出简报","导出带版本、证据和补查动作的 Markdown 简报。",versionBar()+noAnalysis());
  const chosen=v.candidates.find(c=>c.id===v.decision?.choice);
  const selected=chosen?.title||(v.decision?.choice==="pause"||!v.candidates.length?"暂缓选题":"尚未选择");
  const ready=v.decision||!v.candidates.length;
  return page("核对并导出简报","下载文件保留来源页码和原句，可供本人或导师核对。",versionBar()+`
  <div class="panel"><h2>简报预览</h2><p><strong>本人决定</strong>　${esc(selected)}</p>
  <p><strong>系统建议</strong>　${esc(v.candidates.find(c=>c.id===v.recommendation)?.title||"暂缓选题")}</p>
  <p><strong>下一步</strong>　${esc(chosen?.next_step||v.follow_up)}</p>
  ${ready?"":'<p class="banner warning">先在比较页选择一题，或记录暂缓。</p>'}
  <div class="controls actions">${btn("返回比较页","go","",3)}${ready?btn("下载 Markdown","download","primary","","id=download"):""}</div></div>`);
}

function render(){
  if(!state){$("#main").innerHTML=`<div class="panel"><p>${esc(message||"正在读取本机项目…")}</p>${btn("重试连接","boot","primary")}</div>`;return}
  $("#steps").innerHTML=steps.map((label,i)=>`<button class="step" data-action="go" data-step="${i}" data-id="${i}" ${i===step?'aria-current="step"':""}><span>${i+1}</span><span>${label}</span></button>`).join("");
  $("#side-meta").innerHTML=`<h3>项目状态</h3><p>文献 ${state.documents.length} 份 · 草稿纳入 ${draft.ids.length} 篇</p><p>${v?`正在查看 ${v.version}`:"尚未完成分析"}</p><p>PDF 与分析保存在本机。</p>`;
  $("#main").innerHTML=(message?`<div class="banner ${tone}" role="status">${esc(message)}</div>`:"")+(busy?'<div role="status" class="banner">正在提取证据并生成选题线索。</div>':"")+
    [importView,scopeView,gapsView,compareView,exportView][step]();
}

async function upload(files){
  if(!files.length||uploading)return;
  const form=new FormData();
  for(const file of files)form.append("files",file);
  uploading=true;announce("");render();
  try{
    await saveNow();
    const result=await api("/api/documents","POST",form);
    await refresh();
    const successes=result.documents.filter(x=>["partial","readable"].includes(x.status)).length;
    announce(`收到 ${result.documents.length} 份，其中 ${successes} 份可读或部分可读。请在下一步确认范围。`,successes?"good":"warning");
  }finally{uploading=false;render()}
}
async function run(retry=false){
  if(busy)return;
  if(!retry&&!draft.ids.length){announce("还没有纳入可分析的文献。","warning");render();return}
  const input=structuredClone(retry&&v?{ids:v.ids,topic:v.topic,conditions:v.conditions}:draft);
  busy=true;announce("");render();
  try{
    await saveNow();
    let output=await api("/api/analyze","POST",input);
    for(let i=0;output.status==="running"&&i<100;i++){
      await new Promise(resolve=>setTimeout(resolve,300));
      output=await api(`/api/versions/${output.id}`);
    }
    state.versions=(await api("/api/state")).versions;
    if(output.status!=="completed")throw Error(output.error||"分析未完成，可查看当前任务后重试。");
    if(!retry&&different(output,draft)){
      await saveNow();
      announce(`${output.version} 已完成，并已保留在历史版本中。当前草稿已修改。`,"good");
    }else{
      v=output;
      if(retry)await saveNow();
      announce(`${v.version} 已完成。纳入 ${v.ids.length} 篇，生成 ${v.candidates.length} 个合格候选。`,"good");
      move(2);
    }
  }catch(err){
    state.versions=(await api("/api/state")).versions;
    if(!v&&state.versions.some(x=>x.status==="failed")){
      const failed=state.versions.find(x=>x.status==="failed");
      v=await api(`/api/versions/${failed.id}`);
      move(2);
    }
    throw err;
  }finally{busy=false;render()}
}
async function boot(){
  announce("");
  await refresh();
  const versionId=selected.id||state.versions.find(x=>x.status==="completed")?.id;
  if(versionId&&state.versions.some(x=>x.id===versionId))v=await api(`/api/versions/${versionId}`);
  render();
}

const actions={
  boot,
  go:id=>{if(saveTimer)saveNow();announce("");move(Number(id))},
  pick:()=>$("#files")?.click(),
  all:()=>{draft.ids=state.documents.filter(x=>["readable","partial"].includes(x.status)).map(x=>x.id);saveLater();render()},
  none:()=>{draft.ids=[];saveLater();render()},
  run:()=>run(),
  retry:()=>run(true),
  "reload-version":async ()=>{v=await api(`/api/versions/${v.id}`);state.versions=(await api("/api/state")).versions;render()},
  "use-theme":id=>{draft.topic=getDoc(id)?.title.slice(0,180)||"";saveLater();render()},
  close:()=>$("#dialog").close(),
  evidence:id=>{
    const [gap,i]=id.split(":");const e=v.gaps.find(g=>g.id===gap)?.evidence[Number(i)];
    if(!e)return;
    showDialog("回查原文证据",`<div class="pills">${tag(e.role,"blue")}${tag(`PDF 第 ${e.page} 页`)}</div><article class="paper"><h3>${esc(e.title)}</h3><p class="quote">${esc(e.quote)}</p></article><a class="btn" data-pdf href="${esc(e.url)}" target="_blank" rel="noopener">打开原文页</a>`);
  },
  choose:async id=>{
    v=await api(`/api/versions/${v.id}/decision`,"POST",{choice:id});
    announce(id==="pause"?"已记录暂缓决定。":"已记录你的优先选题。","good");render();
  },
  download:async ()=>{
    const res=await fetch(`/api/versions/${v.id}/export`);
    if(!res.ok){const err=await res.json().catch(()=>({}));throw Error(err.error||"导出未完成，可以重试。")}
    const url=URL.createObjectURL(await res.blob());
    const a=document.createElement("a");a.href=url;a.download=`选题简报-${v.version}.md`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1200);
    announce("已发起下载。","good");render();
  },
  manage:()=>showDialog("项目管理","<p>本机保存文献、证据和快照。删除项目后，原文和版本无法重新打开。已下载的简报由持有者自行管理。</p>"+btn("删除项目","ask-reset","danger")),
  "ask-reset":()=>showDialog("确认删除项目","<p>将清除全部 PDF、分析及草稿。请先保存需要留存的简报。</p>"+btn("确认删除项目","reset","danger")+" "+btn("取消","close")),
  reset:async ()=>{
    await saves.catch(()=>{});clearTimeout(saveTimer);
    await api("/api/project","DELETE");v=null;await refresh();$("#dialog").close();announce("项目已清空。","good");move(0);
  },
  "delete-check":async id=>{
    const affected=await api(`/api/documents/${id}/impact`);
    showDialog("确认删除文献",`<p>即将删除《${esc(getDoc(id)?.title)}》。${affected.versions.length?`下列历史结果也会撤销：${esc(affected.versions.join("、"))}。`:"没有关联的历史分析。"}</p>`+
      btn("确认删除文献","delete","danger",id)+" "+btn("取消","close"));
  },
  delete:async id=>{
    await saveNow();
    const result=await api(`/api/documents/${id}`,"DELETE");
    if(result.revoked.includes(v?.id))v=null;
    await refresh();remember();$("#dialog").close();announce("已删除材料并撤销受影响的版本。","good");render();
  },
};
function onError(err){
  if($("#dialog").open)$("#dialog").close();
  announce(err.message||"本次操作未完成，请重试。","error");render();
}
document.addEventListener("click",event=>{
  const element=event.target.closest("[data-action]");
  if(element&&actions[element.dataset.action])Promise.resolve().then(()=>actions[element.dataset.action](element.dataset.id)).catch(onError);
});
document.addEventListener("change",event=>{
  const e=event.target;
  if(e.id==="files")return void upload([...e.files]).catch(onError);
  if(e.id==="versions"){
    const id=e.value;
    (id?api(`/api/versions/${id}`):Promise.resolve(null)).then(value=>{v=value;remember();announce("");render()}).catch(onError);
    return;
  }
  if(e.classList.contains("scope-check")){
    draft.ids=e.checked?[...new Set([...draft.ids,e.dataset.id])]:draft.ids.filter(x=>x!==e.dataset.id);saveLater();render();
  }
});
document.addEventListener("input",event=>{
  const e=event.target;
  if(e.id==="topic")draft.topic=e.value.trim();
  else if(e.id==="data-access")draft.conditions.data_access=e.value;
  else if(e.id==="weeks")draft.conditions.weeks=e.value===""?null:Number(e.value);
  else if(e.id==="methods")draft.conditions.methods=e.value.trim();
  else return;
  saveLater();
});
for(const name of ["dragover","dragleave","drop"])document.addEventListener(name,event=>{
  const zone=event.target.closest("#drop");if(!zone)return;event.preventDefault();
  zone.classList.toggle("drag",name==="dragover");
  if(name==="drop")upload([...event.dataTransfer.files]).catch(onError);
});
boot().catch(onError);
