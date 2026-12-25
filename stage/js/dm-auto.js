/* ══ Stage B: 弹幕→指令 自动匹配 / ⭐Top10 / 确认条 ══
   UI: 快捷指令面板的 #autoRow(开关+模式) / #topChips(常用 Top10) / 右下角 #confirmBar。
   API(后端 src/dm_router.py, 桥每 3s 被本页轮询):
     GET  /api/dmcmd/state    → {enabled, mode, top[], pending[]}
     POST /api/dmcmd/toggle   → {enabled} 或 {mode: confirm|auto}
     POST /api/dmcmd/confirm  → {id} 直发待确认指令
     POST /api/dmcmd/dismiss  → {id} 忽略
   off=纯手点(用户拍板) · confirm=T0直发+T2结果进确认条 · auto=T2结果也直发。
   计数在桥端 /api/cmd 与路由触发处统一进行, 1 天滚动排序。 */
import { $, api, toast } from "./core.js";

let autoState = { enabled:false, mode:"confirm", top:[], pending:[] };
export async function loadAutoState(){
  try{
    autoState = await api("/api/dmcmd/state");
    const chk = $("autoMatchChk"), sel = $("autoModeSel");
    if (document.activeElement !== chk) chk.checked = !!autoState.enabled;
    sel.style.display = autoState.enabled ? "" : "none";
    if (document.activeElement !== sel) sel.value = autoState.mode === "auto" ? "auto" : "confirm";
    renderTop();
    renderConfirmBar();
  }catch(e){ /* 桥未起/旧版本: 静默 */ }
}
export function renderTop(){
  const box = $("topChips"); if (!box) return;
  box.replaceChildren();
  const top = autoState.top || [];
  if (!top.length){
    const s = document.createElement("span"); s.style.cssText = "color:var(--dim); font-size:12px";
    s.textContent = "今天还没有触发记录 —— 弹幕命中或手点会自动计数";
    box.appendChild(s); return;
  }
  for (const it of top){
    const b = document.createElement("button");
    b.className = "chip"; b.dataset.cmd = it.text;
    b.textContent = it.text + " ";
    const n = document.createElement("span"); n.style.cssText = "color:#c4b5fd; font-size:11px";
    n.textContent = "×" + it.count; b.appendChild(n);
    box.appendChild(b);
  }
}
function renderConfirmBar(){
  const bar = $("confirmBar"); if (!bar) return;
  const list = autoState.pending || [];
  if (!list.length){ bar.style.display = "none"; bar.replaceChildren(); return; }
  bar.style.display = "flex"; bar.replaceChildren();
  for (const p of list){
    const d = document.createElement("div"); d.className = "citem";
    const b1 = document.createElement("b"); b1.textContent = p.nick;
    const line = document.createElement("div");
    line.appendChild(b1); line.appendChild(document.createTextNode("：" + p.content));
    if ((p.count || 1) > 1){
      const bn = document.createElement("span");
      bn.style.cssText = "color:#c4b5fd; font-size:11px; margin-left:6px";
      bn.textContent = "×" + p.count + " 同求";
      line.appendChild(bn);
    }
    d.appendChild(line);
    const row = document.createElement("div"); row.className = "crow";
    const send = document.createElement("button"); send.className = "ok";
    send.textContent = "🎬 直发「" + p.text + "」";
    const no = document.createElement("button"); no.className = "no"; no.textContent = "忽略";
    const src = document.createElement("span"); src.className = "csrc";
    src.textContent = p.source === "T2" ? "编译器建议" : (p.source || "");
    send.addEventListener("click", async ()=>{
      try{ await api("/api/dmcmd/confirm", {method:"POST", body:JSON.stringify({id:p.id})}); }catch(e){ toast("直发失败: "+(e.message||e), true); }
      loadAutoState();
    });
    no.addEventListener("click", async ()=>{
      try{ await api("/api/dmcmd/dismiss", {method:"POST", body:JSON.stringify({id:p.id})}); }catch(e){}
      loadAutoState();
    });
    row.appendChild(send); row.appendChild(no); row.appendChild(src);
    d.appendChild(row);
    bar.appendChild(d);
  }
}
export function initDmAuto(){
  $("autoMatchChk").addEventListener("change", async e=>{
    try{ await api("/api/dmcmd/toggle", {method:"POST", body:JSON.stringify({enabled:e.target.checked})}); }
    catch(err){ toast("开关失败: "+(err.message||err), true); }
    loadAutoState();
  });
  $("autoModeSel").addEventListener("change", async e=>{
    try{ await api("/api/dmcmd/toggle", {method:"POST", body:JSON.stringify({mode:e.target.value})}); }
    catch(err){ toast("切换失败: "+(err.message||err), true); }
    loadAutoState();
  });
  setInterval(loadAutoState, 3000);
  loadAutoState();
}
