/* ══ 📝 口播工作台(2026-10-26): 长文切分 / 分段合成 / 顺序连播 ══
   partial: partials/panel-koubo.html · CSS: css/koubo.css + panel-common.css
   「🎬 口播动作」折叠区(#kbCmdWrap)挂在快捷指令面板里, 但渲染/点击逻辑在这里。
   API(后端 src/koubo.py, 状态落盘 data/koubo.json):
     GET  /api/koubo/state        → {text, max_chars, segments[], playing, play_idx, tts_job}
     POST /api/koubo/split        → 按标点切分(英文/数字/百分比/URL 不切断)
     POST /api/koubo/seg          → 保存某段文本(清掉该段已合成音频)
     POST /api/koubo/tts          → 合成单段(可多次, 生成多个 take)
     POST /api/koubo/tts_all      → 批量合成(only_missing=true 只补缺)
     POST /api/koubo/select       → 选用第 k 个 take
     POST /api/koubo/action       → LLM 为该段生成动作描述
     POST /api/koubo/actions_all  → 批量生成动作
     POST /api/koubo/play         → 播放单段(走引擎开口通道)
     POST /api/koubo/play_all     → 顺序连播(gap 秒间隔)
     POST /api/koubo/stop         → 停止连播
     GET  /api/koubo/audio/{name} → 试听 WAV(浏览器直接播, 不进会话)
   口播动作 chip 点击 = POST /api/cmd(与快捷指令同通道, chat.js sendCmdText)。 */
import { $, api, toast } from "./core.js";
import { sendCmdText, markChipBusy } from "./chat.js";

const kb = { state: null, timer: null };

function kbEsc(s){ return String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])); }

async function kbLoad(force){
  if (!force && !$("koubo").classList.contains("open")) { kbRenderCmds(); return; }
  try { kb.state = await api("/api/koubo/state"); } catch(e){ return; }
  if (!$("kbText").matches(":focus")) $("kbText").value = kb.state.text || "";
  if (!$("kbMax").matches(":focus")) $("kbMax").value = kb.state.max_chars || 60;
  kbRender();
  kbRenderCmds();
}

function kbRender(){
  const st = kb.state; if (!st) return;
  const segs = st.segments || [];
  const tj = st.tts_job || {};
  $("kbStatus").textContent = `${segs.length} 段` + (st.playing ? ` · 连播中 ${st.play_idx || ""}` : "") +
    (tj.running ? ` · 合成中 ${tj.done}/${tj.total}${tj.idx ? " (" + tj.idx + ")" : ""}` : "");
  const tb = $("kbTtsAll"); if (tb) tb.disabled = !!tj.running;
  const list = $("kbList");
  if (!segs.length){ list.innerHTML = '<div style="color:var(--dim);padding:12px">粘贴长文后点「切分」。</div>'; return; }
  list.innerHTML = segs.map((s, i) => {
    const takes = s.takes || [];
    const opts = takes.map((t, k) => `<option value="${k}" ${s.selected === k ? "selected" : ""}>v${k + 1} · ${t.dur}s</option>`).join("");
    const sel = takes.length ? `<select class="kbTake" data-id="${s.id}">${opts}</select>` : '<span style="color:var(--dim);font-size:12px">未合成</span>';
    return `<div class="kbseg ${st.play_idx === s.id ? "playing" : ""}" data-id="${s.id}">
      <div class="kbhead"><b>${s.id}</b><span>${(s.text || "").length} 字</span>${s.status ? " · " + kbEsc(s.status) : ""}</div>
      <textarea class="kbText" data-id="${s.id}">${kbEsc(s.text)}</textarea>
      <div class="kbrow">${sel}
        <button data-act="tts" data-id="${s.id}">${takes.length ? "再合成" : "合成"}</button>
        <button data-act="save" data-id="${s.id}">保存文本</button>
        <button data-act="action" data-id="${s.id}">生成动作</button>
        <button data-act="play" data-id="${s.id}">播放</button>
        <button data-act="audition" data-id="${s.id}">试听</button>
      </div>
      ${s.action ? `<div class="kbact">🎬 ${kbEsc(s.action)}</div>` : ""}
    </div>`;
  }).join("");
}

/* 2026-10-29 口播动作默认折叠(用户要求): 它是一长串口播稿动作描述, 展开会盖住
   真正的快捷指令分组。状态记 localStorage, 下次打开保持。 */
const KB_CMD_OPEN_KEY = "s2s.stage.kbCmdOpen";
let KB_CMD_OPEN = (()=>{ try{ return localStorage.getItem(KB_CMD_OPEN_KEY) === "1"; }catch(e){ return false; } })();
function kbCmdApplyOpen(count){
  const box = $("kbCmdChips"), ar = $("kbCmdArrow"), hint = $("kbCmdHint");
  if (box) box.style.display = KB_CMD_OPEN ? "flex" : "none";
  if (ar) ar.textContent = KB_CMD_OPEN ? "▾" : "▸";
  if (hint) hint.textContent = KB_CMD_OPEN ? "(点标题收起)" : (count ? `(${count} 条 · 点标题展开)` : "(点标题展开)");
}

function kbRenderCmds(){
  const st = kb.state; const wrap = $("kbCmdWrap"); const box = $("kbCmdChips");
  const items = ((st && st.segments) || []).filter(s => s.action);
  wrap.style.display = items.length ? "" : "none";
  kbCmdApplyOpen(items.length);
  box.innerHTML = items.map(s => `<button class="chip" data-cmd="${kbEsc(s.action)}" title="${kbEsc(s.text)}">${s.id} ${kbEsc(s.action.slice(0, 18))}</button>`).join("");
}

async function kbSplit(){
  const text = $("kbText").value;
  const max = parseInt($("kbMax").value || "60", 10);
  try { const r = await api("/api/koubo/split", {method:"POST", body: JSON.stringify({text, max_chars: max})});
        toast("已切分 " + r.count + " 段"); await kbLoad(true); }
  catch(e){ toast("切分失败: " + e.message, true); }
}

async function kbTts(id){
  toast("合成中…");
  try { await api("/api/koubo/tts", {method:"POST", body: JSON.stringify({id})}); await kbLoad(true); toast("合成完成"); }
  catch(e){ toast("合成失败: " + e.message, true); }
}

async function kbSave(id){
  const ta = document.querySelector(`.kbText[data-id="${id}"]`);
  try { await api("/api/koubo/seg", {method:"POST", body: JSON.stringify({id, text: ta.value})}); await kbLoad(true); toast("已保存"); }
  catch(e){ toast("保存失败: " + e.message, true); }
}

async function kbAction(id){
  try { await api("/api/koubo/action", {method:"POST", body: JSON.stringify({id})}); await kbLoad(true); }
  catch(e){ toast("动作生成失败: " + e.message, true); }
}

async function kbAudition(id){
  const s = (kb.state.segments || []).find(x => x.id === id);
  if (!s || !s.takes || !s.takes.length) return toast("先合成", true);
  const k = s.selected == null ? 0 : s.selected;
  const a = new Audio("/api/koubo/audio/" + encodeURIComponent(s.takes[k].file));
  a.play();
}

async function kbSelect(id, k){
  try { await api("/api/koubo/select", {method:"POST", body: JSON.stringify({id, take: parseInt(k, 10)})}); await kbLoad(true); }
  catch(e){ toast("切换失败: " + e.message, true); }
}

async function kbPlay(id){
  try { await api("/api/koubo/play", {method:"POST", body: JSON.stringify({id})}); }
  catch(e){ toast("播放失败: " + e.message, true); }
}

async function kbPlayAll(){
  const gap = parseFloat($("kbGap").value || "0");
  try { await api("/api/koubo/play_all", {method:"POST", body: JSON.stringify({gap})}); toast("开始连播"); kbLoad(true); }
  catch(e){ toast("连播失败: " + e.message, true); }
}

async function kbStop(){
  try { await api("/api/koubo/stop", {method:"POST"}); toast("已停止"); } catch(e){}
}

export function initKoubo(){
  $("btnKoubo").addEventListener("click", ()=>{
    const p = $("koubo"); p.classList.toggle("open");
    $("cmds").classList.remove("open"); $("songs").classList.remove("open"); $("refs").classList.remove("open"); $("vpanel").classList.remove("open");
    if (p.classList.contains("open")) kbLoad(true);
  });
  $("btnKouboX").addEventListener("click", ()=>$("koubo").classList.remove("open"));
  // 打开其它面板时顺手收起口播(原版同款互斥)
  ["btnCmds","btnRefs","btnSongs","voicePill"].forEach(id=>{ const el=$(id); if(el) el.addEventListener("click", ()=>$("koubo").classList.remove("open")); });
  $("kbSplit").addEventListener("click", kbSplit);
  $("kbTtsAll").addEventListener("click", async ()=>{
    try { const r = await api("/api/koubo/tts_all", {method:"POST", body: JSON.stringify({only_missing:true})});
          toast(r.total ? `开始合成 ${r.total} 段` : "没有需要合成的段"); await kbLoad(true); }
    catch(e){ toast("批量合成失败: " + e.message, true); }
  });
  $("kbPlayAll").addEventListener("click", kbPlayAll);
  $("kbStop").addEventListener("click", kbStop);
  $("kbActionsAll").addEventListener("click", async ()=>{
    try { const r = await api("/api/koubo/actions_all", {method:"POST"}); toast("动作生成完成" + (r.errors && r.errors.length ? "（部分失败）" : "")); await kbLoad(true); }
    catch(e){ toast("批量失败: " + e.message, true); }
  });
  $("kbList").addEventListener("click", e=>{
    const b = e.target.closest("button[data-act]"); if (!b) return;
    const id = b.dataset.id, act = b.dataset.act;
    if (act === "tts") kbTts(id);
    else if (act === "save") kbSave(id);
    else if (act === "action") kbAction(id);
    else if (act === "play") kbPlay(id);
    else if (act === "audition") kbAudition(id);
  });
  $("kbList").addEventListener("change", e=>{
    const sel = e.target.closest("select.kbTake"); if (!sel) return;
    kbSelect(sel.dataset.id, sel.value);
  });
  $("kbCmdHead") && $("kbCmdHead").addEventListener("click", ()=>{
    KB_CMD_OPEN = !KB_CMD_OPEN;
    try{ localStorage.setItem(KB_CMD_OPEN_KEY, KB_CMD_OPEN ? "1" : "0"); }catch(e){}
    kbCmdApplyOpen(((kb.state && kb.state.segments) || []).filter(s => s.action).length);
  });
  $("kbCmdChips").addEventListener("click", async e=>{
    const b = e.target.closest("button.chip"); if (!b) return;
    b.classList.remove("busy", "merged");
    b.classList.add("sending");
    const r = await sendCmdText(b.dataset.cmd);
    b.classList.remove("sending");
    if (r === "sent") markChipBusy(b);
    else if (r === "deferred"){ b.classList.add("merged"); setTimeout(()=>b.classList.remove("merged"), 900); }
  });

  kb.timer = setInterval(()=>{ if ($("koubo").classList.contains("open") || (kb.state && kb.state.playing)) kbLoad(); }, 2000);
  kbLoad(true);
}
