/* ══ 🕹 快捷指令面板: chip 网格渲染 / 编辑模式 / 全库懒加载 / 面板开关 / 编排子页签 ══
   partial: partials/panel-cmds.html · CSS: css/cmds.css + panel-common.css
   点击 chip = POST /api/cmd(type9 直发 Vidu, 不经 LLM/TTS/队列, 她默默做动作)。
   动作命中依赖连线时的动作库(config action.enabled=true + library_id)。
   数据层在 cmd-data.js; 🎲 随机表演在 random.js; 自动匹配/Top10 在 dm-auto.js;
   「🎬 编排」子页签在 choreo.js; #kbCmdWrap(口播动作)由 koubo.js 渲染。
   调试入口: ?cmds=1 直接开面板, &edit=1 进编辑模式, ?seed=1 塞英文 id 验证短标签。 */
import { $, api, toast } from "./core.js";
import { sendCmdText, markChipBusy, flashChip } from "./chat.js";
import { CMD_GROUPS, CMD_EDITS, cmdStats, cmdSaveEdits, onCmdEditsSaved,
         cmdLabelFor, cmdSetLabel, cmdDefaults, cmdEffective, cmdRemovedList,
         cmdSetOrder, cmdRemove, cmdRestore, cmdResetGroup, cmdMoveTo, cmdAddNew } from "./cmd-data.js";
import { RND } from "./random.js";
import { renderTop } from "./dm-auto.js";
import { loadChoreo } from "./choreo.js";

let CMD_EDIT = false;
let CMD_DRAG = null;                      // 正在拖的 {cmd, group}(跨组拖拽要它)

function cmdFlashSaved(){
  const t = $("cmdEditTip"); if (!t) return;
  const st = cmdStats();
  const txt = (st.groups ? `已自动保存 ✓ 自定义 ${st.groups} 组 · 隐藏 ${st.removed} · 新增/移入 ${st.added} · 改序 ${st.reordered} 组`
                         : "已自动保存 ✓（无自定义）");
  t.textContent = txt; t.style.color = "#DFBE96";
  clearTimeout(cmdFlashSaved._t);
  cmdFlashSaved._t = setTimeout(()=>{ t.style.color = ""; cmdSyncEditUI(); }, 2200);
}
function cmdSyncEditUI(){
  const b = $("btnCmdEdit"), t = $("cmdEditTip");
  if (b){ b.classList.toggle("on", CMD_EDIT); b.textContent = CMD_EDIT ? "✏️ 编辑中" : "✏️ 编辑"; }
  if (t) t.textContent = CMD_EDIT ? "拖拽排序 · 点 × 隐藏 · 点 chip 不会发送" : "关 = 点一下即发送";
}
export function renderCmdGrid(){
  const grid = $("cmdGrid");
  if (!grid) return;
  grid.replaceChildren();
  grid.classList.toggle("editing", CMD_EDIT);
  for (const [title] of CMD_GROUPS){
    const eff = cmdEffective(title);
    const addedSet = new Set((((CMD_EDITS[title] || {}).added) || []).map(x => typeof x === "string" ? x : x.cmd));
    const g = document.createElement("div"); g.className = "cgroup";
    const h = document.createElement("h4"); h.textContent = title; g.appendChild(h);
    if (CMD_EDIT){
      const rst = document.createElement("button"); rst.className = "ghost mini"; rst.type = "button";
      rst.textContent = "↺ 恢复本组"; rst.title = "这一组回到出厂顺序/显示";
      rst.addEventListener("click", ()=>{ cmdResetGroup(title); renderCmdGrid(); toast("已恢复：" + title); });
      h.appendChild(rst);
    }
    // 🎲 「拟人化动作」组专属: 随机表演开关 + 间隔 + 权重偏好(池子=本组当前顺序, 顺序即优先级)
    if (title.indexOf("🎭") === 0){
      RND.pool = eff.map(x => x.cmd);
      h.classList.add("rndh");
      const rb = document.createElement("button");
      rb.id = "rndBtn"; rb.type = "button";
      // 2026-10-29 修(用户反馈"按钮像隐藏了"): 原来这里不给文字, 全靠 RND.sync() 填;
      // 而 sync() 在 grid.appendChild(g) 之前就调用 → $("rndBtn") 还查不到 → 空白小方块。
      rb.textContent = "🎲 随机表演";
      rb.title = "从本组按权重随机挑一条执行（先连线）";
      const se = document.createElement("select"); se.id = "rndEvery"; se.title = "间隔";
      for (const s of [6, 8, 10, 15, 20, 30, 45, 60]){
        const o = document.createElement("option"); o.value = String(s); o.textContent = s + "秒"; se.appendChild(o);
      }
      const sb = document.createElement("select"); sb.id = "rndBias"; sb.title = "权重偏好";
      for (const [v, t] of [["strong","越前越常出"], ["soft","中等偏好"], ["flat","均等"]]){
        const o = document.createElement("option"); o.value = v; o.textContent = t; sb.appendChild(o);
      }
      h.appendChild(rb); h.appendChild(se); h.appendChild(sb);
      rb.addEventListener("click", ()=> RND.on ? RND.stop() : RND.start());
      se.addEventListener("change", ()=>{
        RND.every = parseInt(se.value, 10) || 10; RND.save();
        if (RND.on){ RND.stop(); RND.start(); }        // 立即按新间隔重排
      });
      sb.addEventListener("change", ()=>{ RND.bias = sb.value; RND.save(); RND.sync(); });
      RND.sync();
    }
    const row = document.createElement("div"); row.className = "chips";
    for (const it of eff){
      const wrap = document.createElement("span"); wrap.className = "chipwrap" + (addedSet.has(it.cmd) ? " chipadded" : "");
      const b = document.createElement("button");
      b.className = "chip"; b.dataset.cmd = it.cmd;
      b.textContent = cmdLabelFor(title, it.cmd, it.label);
      b.title = (it.label && it.label !== it.cmd) ? (it.label + "（命令：" + it.cmd + "）") : it.cmd;
      wrap.appendChild(b);
      if (CMD_EDIT){
        wrap.draggable = true; wrap.dataset.cmd = it.cmd; wrap.dataset.group = title;
        const del = document.createElement("button");
        del.className = "chipdel"; del.type = "button"; del.textContent = "×";
        del.title = "从面板移除（可恢复）"; del.dataset.cmd = it.cmd; del.dataset.group = title;
        wrap.appendChild(del);
      }
      row.appendChild(wrap);
    }
    if (CMD_EDIT){
      const nb = document.createElement("button");
      nb.className = "chip chipnew"; nb.type = "button"; nb.textContent = "＋ 新建";
      nb.title = "在本组新增一条自定义动作（原样发给 Vidu）";
      nb.dataset.new = "1"; nb.dataset.group = title;
      row.appendChild(nb);
    }
    if (!eff.length) row.innerHTML = '<span style="color:var(--dim); font-size:12px">（本组已清空，点「↺ 恢复本组」可还原）</span>';
    g.appendChild(row);
    const rm = cmdRemovedList(title);
    if (rm.length){
      const r2 = document.createElement("div"); r2.className = "chips hiddenrow";
      const tip = document.createElement("span"); tip.className = "hint";
      tip.textContent = `已隐藏 ${rm.length} 条（点一下恢复）：`; r2.appendChild(tip);
      for (const c of rm){
        const b = document.createElement("button");
        b.className = "chip ghostchip"; b.type = "button"; b.textContent = c;
        b.title = "点一下恢复到面板"; b.dataset.restore = c; b.dataset.group = title;
        r2.appendChild(b);
      }
      g.appendChild(r2);
    }
    grid.appendChild(g);
  }
  // 📚 全库动态组(2026-10-12 用户要求默认折叠): 点击标题展开, 首次展开才拉取(懒加载)
  const lg = document.createElement("div"); lg.className = "cgroup";
  const lh = document.createElement("h4"); lh.textContent = "📚 全库动作（自建库 · 点击展开）";
  lh.style.cursor = "pointer"; lg.appendChild(lh);
  const lc = document.createElement("div"); lc.className = "chips"; lc.id = "libChips";
  lc.style.display = "none"; lg.appendChild(lc);
  grid.appendChild(lg);
  lh.addEventListener("click", ()=>{
    const shown = lc.style.display !== "none";
    lc.style.display = shown ? "none" : "";
    lh.textContent = shown ? "📚 全库动作（自建库 · 点击展开）" : "📚 全库动作（自建库 · 点击收起）";
    // 2026-10-16 改: 每次展开都重新拉库 —— 桥端新入库的动作不必刷新页面就能出现在这里
    if (!shown) refreshLibChips();
  });
  // ⭐ 常用 Top10(近1天 · 弹幕命中/手点自动计数, 1天滚动) — Stage B 动态组
  //   2026-10-21 用户要求: 从面板**最上面**挪到**最底部**(计数随时变, 摆在顶部会把常用组挤下去)
  const tg = document.createElement("div"); tg.className = "cgroup";
  const th = document.createElement("h4"); th.textContent = "⭐ 常用 Top10（近 1 天 · 自动排序）"; tg.appendChild(th);
  const tc = document.createElement("div"); tc.className = "chips"; tc.id = "topChips"; tg.appendChild(tc);
  grid.appendChild(tg);
  try { renderTop(); } catch (e) {}        // 重绘后回填 Top10(原 window.__renderTop, 拆分后直接 import)
  try { RND.sync(); } catch (e) {}         // 元素此时已在 DOM, 回填随机表演状态
}

/* 📚 全库动作懒加载: GET /api/actions/libs → 取动作最多的自建库 → GET .../actions */
async function refreshLibChips(){
  const box = $("libChips"); if (!box) return;
  box.textContent = "加载中…";
  try{
    const d = await api("/api/actions/libs");
    const lib = (d.items||[]).sort((a,b)=>(b.action_count||0)-(a.action_count||0))[0];
    if (!lib){ box.textContent = "没有自建库"; return; }
    const acts = await api(`/api/actions/libs/${lib.id}/actions`);
    box.replaceChildren();
    for (const it of (acts.items||[])){
      const b = document.createElement("button");
      b.className = "chip"; b.textContent = it.name; b.dataset.cmd = it.name;
      box.appendChild(b);
    }
  }catch(e){ box.textContent = "加载失败: " + (e.message||e); }
}

/* ───────── 🎬 编排子页签切换(2026-11-01 用户要求并入快捷指令) ───────── */
let CMDS_TAB = "act";
export function cmdsShowTab(tab){
  CMDS_TAB = (tab === "choreo") ? "choreo" : "act";
  const isCh = CMDS_TAB === "choreo";
  ["autoRow","cmdEditRow","cmdGrid","kbCmdWrap"].forEach(id => { const e = $(id); if (e) e.style.display = isCh ? "none" : ""; });
  const ch = $("choreo"); if (ch) ch.style.display = isCh ? "block" : "none";
  if ($("tabCmds")) $("tabCmds").style.opacity = isCh ? ".6" : "1";
  if ($("tabChoreo")) $("tabChoreo").style.opacity = isCh ? "1" : ".6";
  if (isCh) loadChoreo();
}

function cmdEditWiring(){
  const grid = $("cmdGrid");
  if (!grid) return;
  grid.addEventListener("click", async e=>{
    const rs = e.target.closest("button[data-restore]");
    if (rs){ cmdRestore(rs.dataset.group, rs.dataset.restore); renderCmdGrid(); return; }
    const nw = e.target.closest("button[data-new]");
    if (nw){
      const t = prompt("新增一条动作（会原样发给 Vidu，例：原地转一圈）");
      if (t && cmdAddNew(nw.dataset.group, t)){ renderCmdGrid(); toast("已新增：" + t.trim()); }
      return;
    }
    const del = e.target.closest("button.chipdel");
    if (del){ cmdRemove(del.dataset.group, del.dataset.cmd); renderCmdGrid(); toast("已隐藏：" + del.dataset.cmd); return; }
    if (CMD_EDIT) return;                      // 编辑模式: 点 chip 不发送, 防直播误点
    const b = e.target.closest("button.chip"); if (!b) return;
    const _cmd = b.dataset.cmd;
    b.classList.remove("busy", "merged");
    b.classList.add("sending");                       // ① 立刻反馈"按下了"
    const _r = await sendCmdText(_cmd);
    b.classList.remove("sending");
    if (_r === "sent") markChipBusy(b);               // ② 已发出 → 等它演
    else if (_r === "deferred") flashChip(_cmd, _r);  // 被合并成"最新优先"
  });
  // 编辑模式双击 chip: 只改显示名(发送内容不变)
  grid.addEventListener("dblclick", e=>{
    if (!CMD_EDIT) return;
    const w = e.target.closest(".chipwrap"); if (!w) return;
    const b = w.querySelector("button.chip"); if (!b) return;
    e.preventDefault();
    const cur = b.textContent;
    const t = prompt("给这个动作起个短名字（只改显示，发送内容还是 " + w.dataset.cmd + "）", cur);
    if (t === null) return;
    cmdSetLabel(w.dataset.group, w.dataset.cmd, (t || "").trim().slice(0, 6));
    renderCmdGrid(); toast("已改名：" + (t || "").trim());
  });
  // 拖拽排序(编辑模式)
  grid.addEventListener("dragstart", e=>{
    const w = e.target.closest(".chipwrap"); if (!CMD_EDIT || !w) return;
    CMD_DRAG = { cmd: w.dataset.cmd, group: w.dataset.group };
    e.dataTransfer.setData("text/plain", w.dataset.cmd); e.dataTransfer.effectAllowed = "move";
    w.classList.add("dragging");
  });
  grid.addEventListener("dragend", e=>{ const w = e.target.closest(".chipwrap"); if (w) w.classList.remove("dragging"); CMD_DRAG = null; });
  grid.addEventListener("dragover", e=>{
    if (!CMD_EDIT) return;
    const w = e.target.closest(".chipwrap"); if (!w) return;
    e.preventDefault(); w.classList.add("dropover");
  });
  grid.addEventListener("dragleave", e=>{ const w = e.target.closest(".chipwrap"); if (w) w.classList.remove("dropover"); });
  grid.addEventListener("drop", e=>{
    if (!CMD_EDIT) return;
    const dst = e.target.closest(".chipwrap"); if (!dst) return;
    e.preventDefault(); dst.classList.remove("dropover");
    const group = dst.dataset.group;
    const src = (CMD_DRAG && CMD_DRAG.cmd) || e.dataTransfer.getData("text/plain");
    const srcGroup = (CMD_DRAG && CMD_DRAG.group) || group;
    if (!src || !group) return;
    const base = cmdEffective(group).map(x => x.cmd).filter(c => c !== src);
    const idx = base.indexOf(dst.dataset.cmd);
    if (idx < 0) return;
    const rect = dst.getBoundingClientRect();
    const before = (e.clientX - rect.left) < rect.width / 2;
    const order = base.slice();
    order.splice(idx + (before ? 0 : 1), 0, src);
    if (srcGroup !== group){                                  // 跨组: 归到目标组(源组里隐藏)
      if (cmdMoveTo(srcGroup, group, src, order)){ renderCmdGrid(); toast(`已移到「${group}」`); }
      return;
    }
    cmdSetOrder(group, order); renderCmdGrid(); toast("顺序已保存");
  });
}

export function initCmds(){
  onCmdEditsSaved(cmdFlashSaved);
  renderCmdGrid();
  cmdSyncEditUI();
  cmdEditWiring();
  $("btnCmdEdit").addEventListener("click", ()=>{ CMD_EDIT = !CMD_EDIT; cmdSyncEditUI(); renderCmdGrid(); });
  $("btnCmdExport") && $("btnCmdExport").addEventListener("click", async ()=>{
    const txt = JSON.stringify(CMD_EDITS, null, 1);
    try { await navigator.clipboard.writeText(txt); toast("已复制到剪贴板（" + txt.length + " 字符）"); }
    catch (e) { prompt("复制下面这段：", txt); }
  });
  $("btnCmdImport") && $("btnCmdImport").addEventListener("click", ()=>{
    const t = prompt("粘贴导出的配置 JSON：");
    if (!t) return;
    try {
      const obj = JSON.parse(t);
      for (const k of Object.keys(CMD_EDITS)) delete CMD_EDITS[k];
      Object.assign(CMD_EDITS, obj || {});
      cmdSaveEdits(); renderCmdGrid(); toast("已导入");
    } catch (e) { toast("导入失败: " + (e.message || e), true); }
  });
  $("btnCmdResetAll").addEventListener("click", ()=>{
    for (const k of Object.keys(CMD_EDITS)) delete CMD_EDITS[k];
    cmdSaveEdits(); renderCmdGrid(); toast("已全部恢复成出厂顺序");
  });
  $("btnCmds").addEventListener("click", ()=>{
    cmdsShowTab("act");
    const p = $("cmds"); p.classList.toggle("open");
    if (p.classList.contains("open")){ $("songs").classList.remove("open"); $("vpanel").classList.remove("open"); }
    // 全库组已改懒加载: 首次点击「📚 全库动作」标题才拉取
  });
  $("btnCmdsX").addEventListener("click", ()=>$("cmds").classList.remove("open"));
  /* ⏹ 中断当前动作(2026-10-28 用户点单): 清掉排队 + 停话; 已在 Vidu 播的动作撤不回 */
  $("btnActStop") && $("btnActStop").addEventListener("click", async ()=>{
    const b = $("btnActStop"); if (b) b.disabled = true;
    try{
      const r = await api("/api/act/interrupt", {method:"POST", body:"{}"});
      toast("⏹ 已中断动作" + (r && r.cleared ? "（清掉 " + r.cleared + " 条排队）" : ""));
    }catch(e){ toast("中断失败: " + (e.message||e), true); }
    finally{ if (b) b.disabled = false; }
  });
  /* 🧹 清空: 只清待发队列, 不打断正在说的话 */
  $("btnCmdClear").addEventListener("click", async ()=>{
    try{ const r = await api("/api/cmd/clear", {method:"POST"}); toast("已清空 "+r.cleared+" 条待发动作"); }
    catch(e){ toast("失败: "+(e.message||e), true); }
  });
  /* 编排子页签按钮 */
  $("tabCmds") && $("tabCmds").addEventListener("click", ()=> cmdsShowTab("act"));
  $("tabChoreo") && $("tabChoreo").addEventListener("click", ()=> cmdsShowTab("choreo"));
  $("chX") && $("chX").addEventListener("click", ()=> cmdsShowTab("act"));   // ✕ 收起编排, 回到动作列表
  cmdsShowTab("act");   // 初始停在「动作」页签(#choreo 已静态嵌套在 #cmds 内, 无需运行时搬运)
  // 便于自测/截图: ?cmds=1 直接开面板, &edit=1 顺带进编辑模式(2026-10-20)
  try{
    const _q = new URLSearchParams(location.search);
    // ?seed=1: 预览用 —— 把几个英文 id 塞进拟人化组, 验证标签是否变成短中文
    if (_q.get("seed") === "1"){
      const g = "🎭 拟人化动作";
      for (const id of ["fingerHeart","okSign","palmFistGreeting","pawPose","rabbitPose",
                        "threeFingerSalute","doubleV","rockOn","hand-over-heart","vulcan salute"]){
        cmdAddNew(g, id);
      }
      renderCmdGrid();
    }
    if (_q.get("cmds") === "1"){
      $("cmds").classList.add("open");
      if (_q.get("edit") === "1" && !CMD_EDIT){ CMD_EDIT = true; cmdSyncEditUI(); renderCmdGrid(); }
    }
  }catch(e){}
}
