/* ══ 📊 本场统计(2026-11-01): token / Vidu积分 / 钻石 / 记忆轮数 ══
   partial: video-area.html 里的 #statsBar · CSS: css/stats.css
   数据: /api/live/status 的 stats 段(tokens/credits/gifts/diamonds/memory),
   由 poll.js 每轮调 renderStats(st)。顶栏 📊 pill 开关(localStorage 记忆);
   面板可拖动(位置记忆), 双击复位; 数字变化走 easeOutCubic 补间 + 呼吸放大。 */
import { $, api, toast } from "./core.js";

let STATS_ON = (localStorage.getItem("s2s.stage.stats") !== "0");

function statsApply(){
  const bar = $("statsBar"), pill = $("statsPill");
  if (bar) bar.style.display = STATS_ON ? "flex" : "none";
  if (pill){ pill.textContent = STATS_ON ? "📊 统计 开" : "📊 统计 关";
             pill.style.opacity = STATS_ON ? "1" : ".55"; }
}

/* 数字补间: 从当前显示值平滑过渡到目标值(easeOutCubic), 变化时加一次呼吸放大 */
const ST_ANIM = { tokens: 0, credits: 0, gifts: 0, diamonds: 0, memLeft: 0 };

/* 千分位: 1234567 → 1,234,567 (2026-11-01 用户要求传统阅读习惯) */
function stFmt(n){
  const v = Math.round(Number(n) || 0);
  return String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

function stBump(el){
  if (!el) return;
  el.classList.remove("stbump");
  void el.offsetWidth;              // 强制重排, 让动画重播
  el.classList.add("stbump");
  clearTimeout(el._stbT);
  el._stbT = setTimeout(()=>el.classList.remove("stbump"), 700);
}

function stSetNum(id, key, target, suffix){
  const el = $(id); if (!el) return;
  const to = Math.max(0, Math.round(Number(target) || 0));
  const from = Number(ST_ANIM[key] || 0);
  ST_ANIM[key] = to;
  if (from === to){ el.textContent = stFmt(to) + (suffix || ""); return; }
  const t0 = (typeof performance !== "undefined" ? performance.now() : Date.now());
  const dur = Math.min(620, 240 + Math.abs(to - from) * 1.2);   // 变化越大越慢一点
  const tick = (now)=>{
    const t = now || (typeof performance !== "undefined" ? performance.now() : Date.now());
    const p = Math.min(1, (t - t0) / dur);
    const e = 1 - Math.pow(1 - p, 3);                              // easeOutCubic
    const v = Math.round(from + (to - from) * e);
    el.textContent = stFmt(v) + (suffix || "");
    if (p < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
  stBump(el);
}

export function renderStats(st){
  const s = (st && st.stats) || {};
  const tk = s.tokens || {};
  const mem = s.memory || {};
  const cr = (s.credits) || {};
  const el = (id) => $(id);
  // 2026-11-01 版式三块 + 数字补间动效(用户要求"变化时丝滑")
  if (el("stTokens")) stSetNum("stTokens", "tokens", tk.total, "");
  if (el("stCredits")) stSetNum("stCredits", "credits", cr.spent, "");
  if (el("stCalls")) el("stCalls").textContent =
    `${stFmt(tk.calls)} 次调用 · 提示${stFmt(tk.prompt)} / 生成${stFmt(tk.completion)}`;
  if (el("stGifts")) stSetNum("stGifts", "gifts", s.gifts, " 份");
  if (el("stDiamonds")) stSetNum("stDiamonds", "diamonds", s.diamonds, "");
  if (el("stMemory")){
    const total = mem.total || 15;
    const left = Math.max(0, total - (mem.used || 0));
    stSetNum("stMemory", "memLeft", left, "/" + total + " 轮");
  }
}

/* 📊 统计面板可拖动(2026-11-01 用户要求): 拖动记位置, 双击复位 */
const STATS_POS_KEY = "s2s.stage.statsPos";

function statsApplyPos(){
  const el = $("statsBar"); if (!el) return;
  let p = null;
  try{ p = JSON.parse(localStorage.getItem(STATS_POS_KEY) || "null"); }catch(e){ p = null; }
  if (p && typeof p.left === "number" && typeof p.top === "number"){
    el.style.left = Math.max(0, p.left) + "px";
    el.style.top = Math.max(0, p.top) + "px";
  }else{
    el.style.left = ""; el.style.top = "";      // 回到 CSS 默认
  }
}

function statsInitDrag(){
  const el = $("statsBar"); if (!el || el._dragReady) return;
  el._dragReady = true;
  el.style.pointerEvents = "auto";
  el.style.cursor = "grab";
  el.style.userSelect = "none";
  el.title = "可以拖动到我想要的任意位置（双击复位）";

  let sx = 0, sy = 0, ox = 0, oy = 0, dragging = false;
  el.addEventListener("pointerdown", (ev)=>{
    if (ev.button !== 0) return;
    const r = el.getBoundingClientRect();
    const host = el.offsetParent ? el.offsetParent.getBoundingClientRect() : { left: 0, top: 0 };
    dragging = true;
    sx = ev.clientX; sy = ev.clientY;
    ox = r.left - host.left; oy = r.top - host.top;
    el.style.left = ox + "px"; el.style.top = oy + "px";
    el.style.cursor = "grabbing";
    try{ el.setPointerCapture(ev.pointerId); }catch(e){}
    ev.preventDefault();
  });
  el.addEventListener("pointermove", (ev)=>{
    if (!dragging) return;
    const host = el.offsetParent || document.body;
    const hw = host.clientWidth, hh = host.clientHeight;
    const w = el.offsetWidth, h = el.offsetHeight;
    let nx = ox + (ev.clientX - sx);
    let ny = oy + (ev.clientY - sy);
    nx = Math.max(0, Math.min(nx, Math.max(0, hw - w)));
    ny = Math.max(0, Math.min(ny, Math.max(0, hh - h)));
    el.style.left = nx + "px";
    el.style.top = ny + "px";
  });
  const stop = (ev)=>{
    if (!dragging) return;
    dragging = false;
    el.style.cursor = "grab";
    try{
      const host = el.offsetParent ? el.offsetParent.getBoundingClientRect() : { left: 0, top: 0 };
      const r = el.getBoundingClientRect();
      localStorage.setItem(STATS_POS_KEY, JSON.stringify({
        left: Math.round(r.left - host.left), top: Math.round(r.top - host.top) }));
    }catch(e){}
  };
  el.addEventListener("pointerup", stop);
  el.addEventListener("pointercancel", stop);
  el.addEventListener("dblclick", ()=>{
    try{ localStorage.removeItem(STATS_POS_KEY); }catch(e){}
    statsApplyPos();
    toast("统计面板位置已复位");
  });
  window.addEventListener("resize", ()=>{ statsApplyPos(); });
}

export function initStats(){
  $("statsPill") && $("statsPill").addEventListener("click", ()=>{
    STATS_ON = !STATS_ON;
    try{ localStorage.setItem("s2s.stage.stats", STATS_ON ? "1" : "0"); }catch(e){}
    statsApply();
    statsInitDrag(); statsApplyPos();
    if (!STATS_ON) return;
    api("/api/live/status").then(renderStats).catch(()=>{});
  });
  statsApply();
  statsInitDrag(); statsApplyPos();
}
