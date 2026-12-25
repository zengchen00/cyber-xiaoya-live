/* ══ 🎬 固定编排(2026-11-01): 多组动作随机轮播, 走动作通道不影响放歌 ══
   partial: partials/panel-choreo.html(嵌套在快捷指令面板里, 子页签切换见 cmds.js cmdsShowTab)
   CSS: css/choreo.css
   API(后端 bridge.py /api/choreo*, 引擎侧按组内/组间间隔轮播):
     GET  /api/choreo          → {groups, step_gap_s, group_gap_s, step_order, state}
     POST /api/choreo/save     → 落盘(添加组/挑选动作后自动保存)
     POST /api/choreo/start    → 开始轮播(先停 🎲 随机表演, 避免两边抢动作)
     POST /api/choreo/stop     → 停止
     POST /api/choreo/run_once → 单组试跑
   「🎯 从现有动作挑选」复用 cmd-data.js 的出厂分组, 不另建一套数据。 */
import { $, api, toast } from "./core.js";
import { CMD_GROUPS, cmdDefaults } from "./cmd-data.js";
import { RND } from "./random.js";

let CH = { groups: [], step_gap_s: 2, group_gap_s: 15, state: {} };

function chEsc(x){ return String(x == null ? "" : x).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])); }

export async function loadChoreo(){
  try{
    const d = await api("/api/choreo");
    CH = Object.assign(CH, d);
    if (document.activeElement !== $("chStepGap"))  $("chStepGap").value  = d.step_gap_s ?? 2;
    if (document.activeElement !== $("chGroupGap")) $("chGroupGap").value = d.group_gap_s ?? 15;
    if ($("chOrder") && document.activeElement !== $("chOrder"))
      $("chOrder").value = (d.step_order === "order") ? "order" : "random";
    const st = d.state || {};
    $("chState").textContent = st.running
      ? `运行中 · 「${st.group || "-"}」第 ${st.step || 0} 步 · 已跑 ${st.runs || 0} 组`
      : `未运行 · ${(d.groups || []).length} 组 / ${(d.groups || []).reduce((n,g)=>n+((g.steps||[]).length),0)} 步`;
    renderChoreo();
  }catch(e){ $("chState").textContent = "加载失败: " + (e.message || e); }
}

function renderChoreo(){
  chPickSources();
  chPickTargets();
  chPickRender();
  const box = $("chGroups"); if (!box) return;
  box.replaceChildren();
  const groups = CH.groups || [];
  if (!groups.length){
    const d = document.createElement("div");
    d.style.cssText = "color:var(--dim);font-size:12px";
    d.textContent = "还没有动作组 —— 下面填组名 + 每行一条动作，点「＋ 添加组」。";
    box.appendChild(d); return;
  }
  for (const g of groups){
    const row = document.createElement("div");
    row.style.cssText = "border:1px solid var(--line);border-radius:10px;padding:8px;background:rgba(10,14,24,.5)";
    const head = document.createElement("div");
    head.style.cssText = "display:flex;align-items:center;gap:6px;margin-bottom:4px";
    const nm = document.createElement("b"); nm.style.cssText = "color:#DFBE96;font-size:13px";
    nm.textContent = g.name || g.id;
    const cnt = document.createElement("span"); cnt.style.cssText = "color:var(--dim);font-size:11px";
    cnt.textContent = `${(g.steps || []).length} 步`;
    const sp = document.createElement("span"); sp.style.flex = "1";
    const bRun = document.createElement("button"); bRun.className = "ghost"; bRun.textContent = "▶ 试跑"; bRun.style.fontSize = "11px";
    const bDel = document.createElement("button"); bDel.className = "ghost"; bDel.textContent = "🗑"; bDel.style.fontSize = "11px";
    bRun.addEventListener("click", async ()=>{
      try{ await api("/api/choreo/run_once", {method:"POST", body: JSON.stringify({group_id: g.id})}); toast(`试跑「${g.name||g.id}」`); }
      catch(e){ toast("试跑失败: " + (e.message||e), true); }
      setTimeout(loadChoreo, 1500);
    });
    bDel.addEventListener("click", ()=>{
      if (!confirm(`删除动作组「${g.name || g.id}」?`)) return;
      CH.groups = CH.groups.filter(x => x.id !== g.id);
      renderChoreo(); saveChoreo(); toast("已删除并保存");
    });
    head.append(nm, cnt, sp, bRun, bDel);
    const steps = document.createElement("div");
    steps.className = "chips";
    for (const st of (g.steps || [])){
      const c = document.createElement("span");
      c.className = "chip"; c.style.cursor = "default"; c.style.fontSize = "11px";
      c.textContent = st.cmd;
      steps.appendChild(c);
    }
    row.append(head, steps);
    box.appendChild(row);
  }
}

/* 🎯 从现有动作挑选(2026-11-01 用户要求): 不用手打命令, 直接点面板里已有的动作 */
const CH_PICK = { src: "", dirty: false };

function chPickSources(){
  // 面板里的分组(CMD_GROUPS) —— 复用快捷指令的数据, 不需要另建一套
  const box = $("chPickSrc"); if (!box) return;
  const cur = box.value || CH_PICK.src;
  box.innerHTML = CMD_GROUPS.map(g => `<option value="${chEsc(g[0])}">${chEsc(g[0])}</option>`).join("");
  // 默认优先拟人化
  const prefer = CMD_GROUPS.find(g => String(g[0]).indexOf("拟人化") >= 0);
  box.value = cur || (prefer ? prefer[0] : (CMD_GROUPS[0] || [""])[0]);
  CH_PICK.src = box.value;
}

function chPickTargets(){
  const box = $("chPickDst"); if (!box) return;
  const cur = box.value;
  const opts = ['<option value="__new__">新组（草稿）</option>']
    .concat((CH.groups || []).map(g => `<option value="${chEsc(g.id)}">${chEsc(g.name || g.id)}</option>`));
  box.innerHTML = opts.join("");
  if (cur && [...box.options].some(o => o.value === cur)) box.value = cur;
}

function chPickRender(){
  const box = $("chPickChips"); if (!box) return;
  const title = ($("chPickSrc") || {}).value || CH_PICK.src;
  const items = cmdDefaults(title);
  box.replaceChildren();
  if (!items.length){
    const t = document.createElement("span");
    t.style.cssText = "color:var(--dim);font-size:12px";
    t.textContent = "这一组没有可选动作";
    box.appendChild(t); return;
  }
  for (const it of items){
    const b = document.createElement("button");
    b.className = "chip"; b.type = "button";
    b.style.fontSize = "11px";
    b.textContent = it.label || it.cmd;
    b.title = it.cmd;
    b.addEventListener("click", ()=> chPickAdd(it.cmd));
    box.appendChild(b);
  }
}

function chPickAdd(cmd){
  if (!cmd) return;
  const dst = ($("chPickDst") || {}).value || "__new__";
  if (dst === "__new__"){
    const ta = $("chSteps"); if (!ta) return;
    ta.value = (ta.value.trim() ? ta.value.replace(/\s+$/, "") + "\n" : "") + cmd;
    ta.scrollTop = ta.scrollHeight;
    toast("已加入草稿：" + cmd);
  }else{
    const g = (CH.groups || []).find(x => String(x.id) === String(dst));
    if (!g) return;
    g.steps = (g.steps || []).concat([{cmd, gap_s: null}]);
    renderChoreo();
    saveChoreo();
    toast(`已加入并保存「${g.name || g.id}」：${cmd}`);
  }
}

async function saveChoreo(){
  try{
    const payload = {
      groups: CH.groups || [],
      step_gap_s: Number($("chStepGap").value) || 2,
      group_gap_s: Number($("chGroupGap").value) || 15,
      step_order: ($("chOrder") && $("chOrder").value) || "random",
    };
    const r = await api("/api/choreo/save", {method:"POST", body: JSON.stringify(payload)});
    toast(`已保存 ${r.groups} 组 / ${r.steps} 步`);
    await loadChoreo();
  }catch(e){ toast("保存失败: " + (e.message||e), true); }
}

export function initChoreo(){
  // ✕ 收起(chX) 的点击在 cmds.js 里绑定 → cmdsShowTab("act")(要恢复动作网格/编辑行的显示)
  $("chPickSrc") && $("chPickSrc").addEventListener("change", ()=>{ CH_PICK.src = $("chPickSrc").value; chPickRender(); });
  $("chSave") && $("chSave").addEventListener("click", saveChoreo);
  $("chAdd") && $("chAdd").addEventListener("click", async ()=>{
    const name = ($("chName").value || "").trim();
    const raw = ($("chSteps").value || "").split("\n").map(x => x.trim()).filter(Boolean);
    if (!name) return toast("先填组名", true);
    if (!raw.length) return toast("先填步骤（每行一条动作）", true);
    CH.groups = (CH.groups || []).concat([{
      id: "g" + Date.now().toString(36),
      name,
      steps: raw.map(c => ({cmd: c, gap_s: null})),
    }]);
    $("chName").value = ""; $("chSteps").value = "";
    renderChoreo();
    await saveChoreo();                       // 2026-11-01: 添加后立刻落盘, 不用再点保存
    toast("已添加并保存：" + name);
  });
  $("chStart") && $("chStart").addEventListener("click", async ()=>{
    try{
      if (RND && RND.on){ RND.stop(); toast("已先停掉 🎲 随机表演（避免两边抢动作）"); }
      await saveChoreo(); const r = await api("/api/choreo/start", {method:"POST", body:"{}"});
      toast(`🎬 编排开始（${r.groups} 组 · 组内${(($("chOrder")||{}).value === "order") ? "按顺序" : "随机"}）`);
      setTimeout(loadChoreo, 300);
    }catch(e){ toast("启动失败: " + (e.message||e), true); }
  });
  $("chStop") && $("chStop").addEventListener("click", async ()=>{
    try{ const r = await api("/api/choreo/stop", {method:"POST", body:"{}"});
         toast(`🎬 编排已停（本场跑了 ${r.runs} 组）`); setTimeout(loadChoreo, 200); }
    catch(e){ toast("停止失败: " + (e.message||e), true); }
  });
  setInterval(()=>{ if ($("choreo") && $("choreo").style.display !== "none") loadChoreo(); }, 2500);
}
