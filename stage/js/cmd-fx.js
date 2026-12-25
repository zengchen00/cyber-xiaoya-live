/* ══ 动作指令特效(2026-10-14 用户要求) ══
   partial: video-area.html 里的 #cmdFx · CSS: css/cmd-fx.css
   画面中间偏右: 把「从弹幕里精简出来的指令」做滚动展示, 最近真正命中的那条
   高亮放大 + 一点点小礼花(克制)。数据来自 /api/live/status 的 dm_feed
   (dm_router 记账: fire=已执行 / suggest=进确认条 / blocked=被闸门拦下 / deny=红线拒绝)。
   ⚠️ 内容签名不变就不重画, 否则 1 秒一次的轮询会把命中动画每秒重播一遍。
   开关: 顶栏 🎬 特效 pill, 状态存 localStorage; ?fx=0/1 覆盖; ?fxdemo=1 纯前端演示。 */
import { $, toast } from "./core.js";

let cmdFxLastHit = 0, cmdFxEnterTs = 0, fxWasActive = false, fxDemoOn = false;
/* 动作特效开关(2026-10-17 用户要求"能不能关掉"): 顶栏那颗 🎬 特效 药丸控制,
   状态存 localStorage(刷新/重连后保持)。关掉时不渲染、并把已有行清空。 */
const _fxq = new URLSearchParams(location.search).get("fx");     // ?fx=0/1 调试用(覆盖记忆值)
let FX_ON = (_fxq === "0") ? false : ((_fxq === "1") ? true : (localStorage.getItem("s2s.stage.cmdFx") !== "0"));
function fxApply(){
  const box = $("cmdFx"), pill = $("fxPill");
  if (box) box.style.display = FX_ON ? "" : "none";
  if (pill) pill.textContent = FX_ON ? "🎬 特效 开" : "🎬 特效 关";
  if (!FX_ON) cmdFxClear();
}
function fxToggle(){
  FX_ON = !FX_ON;
  try { localStorage.setItem("s2s.stage.cmdFx", FX_ON ? "1" : "0"); } catch(e){}
  fxApply();
  toast(FX_ON ? "动作特效已开（画面右侧滚动条）" : "动作特效已关（画面右侧不再显示）");
}
const fxRows = new Map();     // ts → {el, born, kind, hit, idx}  (增量维护, 消散动画不被打断)
const FX_KEEP = 7;            // 同时可见的历史指令条数上限
const FX_GAP = 3;             // 行间距(px)

function cmdFxMakeRow(it){
  const d = document.createElement("div");
  d.className = "row " + it.kind;
  const mark = it.kind === "fire" ? ""                                  // 真正执行: 不加符号(用户 2026-10-14)
             : (it.kind === "suggest" ? "🧐 " : (it.kind === "deny" ? "🙅 " : ""));
  d.textContent = mark + (it.name || it.text || "");
  return d;
}

/* 命中牌内的"逐字浮现"(第 2 个华丽特效, 用户 2026-10-14): 每个字依次淡入(间隔 60ms) */
function cmdFxType(el, text){
  const t = (text || "").trim();
  if (!t) return;
  el.textContent = "";
  [...t].forEach((ch, i)=>{
    const s = document.createElement("span");
    s.className = "ch";
    s.textContent = ch;
    s.style.animationDelay = (i * 0.06).toFixed(2) + "s";
    el.appendChild(s);
  });
}
function cmdFxBurst(el){
  /* 命中爆发(用户 2026-10-14 多次调整): 环形冲击波 + 26 颗粒子(环形均匀迸发 + 下坠弧线)
     + 两种形状(圆点 / 四角星✦) + 三色轮转(暖金 / 暖白 / 浅粉)
     + **掺一点点暗红 #970804 当"余烬"**(用户觉得这个色好看但做边框太抢眼 → 放进粒子里, 每 6 颗 1 颗) */
  const COLORS = ["#ffd98a", "#fffaf0", "#ffc9dd"];
  const EMBER = "#970804";
  const ring = document.createElement("i");
  ring.className = "ring";
  el.appendChild(ring);
  setTimeout(()=>ring.remove(), 700);

  const N = 26;
  for (let i = 0; i < N; i++){
    const s = document.createElement("i");
    s.className = "spark";
    // 环形均匀分布 + 抖动(避免随机角度一侧空)
    const base = (360 / N) * i;
    const a = (base + (Math.random() * 2 - 1) * 12) * Math.PI / 180;
    const r = 20 + Math.random() * 42;
    const dy = Math.sin(a) * r + 6 + Math.random() * 10;      // 略带回坠(像真礼花)
    s.style.setProperty("--dx", (Math.cos(a) * r).toFixed(1) + "px");
    s.style.setProperty("--dy", dy.toFixed(1) + "px");
    const isEmber = (i % 6 === 3);                            // 26 颗里约 4 颗暗红余烬
    const c = isEmber ? EMBER : COLORS[i % COLORS.length];
    s.style.color = c;
    const size = (3.5 + Math.random() * 3.5).toFixed(1) + "px";
    if (i % 4 === 0){                                         // 每 4 颗一颗四角星
      s.textContent = "✦";
      s.style.fontSize = (7 + Math.random() * 4).toFixed(1) + "px";
      s.style.background = "none";
      s.style.textShadow = "0 0 6px currentColor";
    } else {
      s.style.width = size; s.style.height = size;
      s.style.background = c;
      // 暗红本身很暗, 用亮一档的红做辉光, 才有"余烬"感而不是黑点
      s.style.boxShadow = isEmber ? "0 0 9px #d8452f" : "0 0 7px currentColor";
    }
    s.style.animationDelay = (Math.random() * 0.10).toFixed(2) + "s";
    if (i % 3 === 0) s.classList.add("trail");                // 拖尾(第 3 个华丽特效): 约 1/3 的粒子带光尾
    el.appendChild(s);
    setTimeout(()=>s.remove(), 1100);
  }
}
export function cmdFxRender(feed){
  const box = $("cmdFx"); if (!box || !feed) return;
  if (!FX_ON) return;                          // 开关关掉时不渲染(用户 2026-10-17)
  const recent = (feed.recent || []).slice(-FX_KEEP);
  const last = feed.last || {};
  const now = Date.now() / 1000;
  const live = new Set();
  // ① 新增(节点**就地增量添加**, 不整块重画 → 位置/消散动画不被打断)
  for (const it of recent){
    live.add(it.ts);
    if (!fxRows.has(it.ts)){
      const el = cmdFxMakeRow(it);
      // 入场交给逐帧插值(从下方滑入+淡入), 不再用 CSS 动画 —— CSS 动画的 transform/opacity 会
      // 覆盖内联样式(fill-mode: both), 正是"跳"和"看不见消散"的根因(2026-10-14 两次踩坑)
      fxRows.set(it.ts, {el, born: now, kind: it.kind, hit: false, idx: 0, y: null, o: null, s: null});
      box.appendChild(el);
    }
  }
  // ② 命中: 最近一次 fire 是新出现的 → 高亮放大 + 礼花(2.6s 后也让它消散, 别一直显眼)
  const lastTs = last.ts || 0;
  if (lastTs > cmdFxLastHit){
    cmdFxLastHit = lastTs;
    const r = fxRows.get(lastTs);
    if (r){ r.hit = true; r.hitUntil = now + 2.6; r.born = now; r.s = 0.80;
            r.el.className = "row hit"; cmdFxType(r.el, r.el.textContent); cmdFxBurst(r.el); }
  }
  // ③ 掉出窗口的行: 交给逐帧循环消散(不硬删, 否则会"啪"地消失)
  for (const [ts, r] of [...fxRows]){
    if (live.has(ts)) continue;
    r.gone = true;
  }
  // ④ 防御: 万一有泄漏, 只保留最近 12 行(正常只会有 7 行左右)
  if (fxRows.size > 12){
    const ks = [...fxRows.keys()].sort((a, b) => a - b);
    for (const ts of ks.slice(0, fxRows.size - 12)){
      const r = fxRows.get(ts); if (r) r.el.remove();
      fxRows.delete(ts);
    }
  }
}

/* ── 逐帧动效循环(2026-10-14 改): 位置/缩放/透明度全部用 lerp 逼近目标 → 60fps 丝滑上浮。
   根因: 原来用 150ms 定时器 + flex 瞬时重排, 看着是"跳"不是"滑"。 ── */
function fxFrame(){
  // 生产环境优化: 页面切到后台/最小化时不烧 CPU(rAF 本身会被节流, 这里再兜一层)
  if (document.hidden){ requestAnimationFrame(fxFrame); return; }
  const box = $("cmdFx");
  if (box && fxRows.size){
    const H = box.clientHeight || 172;
    const now = Date.now() / 1000;
    const list = [...fxRows.entries()].sort((a, b) => a[0] - b[0]);   // 旧 → 新
    const n = list.length;
    let cursor = H;                                                   // 从底部往上排(最新在底)
    for (let i = n - 1; i >= 0; i--){                                 // 新 → 旧
      const [ts, r] = list[i];
      const idx = n - 1 - i;                                          // 0 = 最新
      const h = r.el.offsetHeight || 21;
      const targetY = cursor - h;
      let targetO, targetS = 1, extraUp = 0;
      if (r.hit){                                                     // 命中牌: 高亮 2.6s → 消散
        if (now >= (r.hitUntil || 0)){
          // 消散时长 5.8s(2026-10-14 用户反馈"命中牌比普通指令消失得快"→ 统一为总寿命 ≈8.4s:
          // 普通最新条 = 2.2s 清晰 + 6.2s 消散; 命中牌 = 2.6s 高亮 + 5.8s 消散)
          const hp = Math.min(1, (now - r.hitUntil) / 5.8);
          r.fading = true;
          targetO = Math.max(0, 1 - hp); extraUp = -hp * 14; targetS = 1.06 - hp * 0.10;
          if (Math.random() < 0.10 + hp * 0.75) cmdFxDust(r.el);
          if (hp >= 1){ r.el.remove(); fxRows.delete(ts); cursor = targetY - FX_GAP; continue; }
        } else { targetO = 1; targetS = 1.06; }
      } else {                                                        // 普通 / 历史行
        const age = now - r.born;
        const life = r.gone ? 0.6 : Math.max(1.8, 6.2 - idx * 0.9);   // 越靠上寿命越短
        const hold = idx === 0 ? 2.2 : (idx === 1 ? 0.8 : 0);
        const p = Math.min(1, Math.max(0, (age - hold) / life));
        const base = idx === 0 ? 1 : (idx === 1 ? 0.78 : (idx === 2 ? 0.6 : 0.44));
        targetO = Math.max(0, base * (1 - p)); extraUp = -p * 14; targetS = 1 - p * 0.10;
        if (p > 0 && Math.random() < 0.10 + p * 0.75 + idx * 0.05) cmdFxDust(r.el);
        if (p >= 1){ r.el.remove(); fxRows.delete(ts); cursor = targetY - FX_GAP; continue; }
      }
      const k = 0.18;                                                 // 收敛系数(≈0.3s 落定)
      r.y = (r.y == null) ? targetY + 20 : r.y + (targetY + extraUp - r.y) * k;   // 新行自下方滑入
      r.o = (r.o == null) ? 0 : r.o + (targetO - r.o) * k;
      r.s = (r.s == null) ? 0.86 : r.s + (targetS - r.s) * k;
      r.el.style.transform = "translateY(" + r.y.toFixed(1) + "px) scale(" + r.s.toFixed(3) + ")";
      r.el.style.opacity = r.o.toFixed(3);
      // ⚠️ 绝不能在这里按"当前透明度 ≤ 0.02 就删" —— 新行初始透明度就是 0, 第一帧就被自己删掉,
      //    表现为"只有命中牌能留下, 待确认/被拒绝/历史行全都不见了"(2026-10-14 踩坑)。
      //    删除只由上面的 p>=1 / hp>=1(消散走完)以及 cmdFxClear 负责。
      cursor = targetY - FX_GAP;
    }
  }
  requestAnimationFrame(fxFrame);
}

/* 一颗"消散粒子": 从行内随机位置向斜上方飘散(带一点随机大小/亮度, 才像"化开") */
function cmdFxDust(el){
  const s = document.createElement("i");
  s.className = "dust";
  // 三色 + 少量暗红余烬(6 颗里约 1 颗, 用亮红辉光保证看得见)
  const ember = Math.random() < 1 / 6;
  const c = ember ? "#970804" : ["#ffd98a", "#fffaf0", "#ffc9dd"][Math.floor(Math.random() * 3)];
  s.style.color = c; s.style.background = c;
  if (ember) s.style.boxShadow = "0 0 6px #d8452f";
  s.style.left = (6 + Math.random() * 86).toFixed(0) + "%";
  s.style.top = (18 + Math.random() * 62).toFixed(0) + "%";
  s.style.setProperty("--dx", (Math.random() * 26 - 10).toFixed(1) + "px");
  s.style.setProperty("--dy", (-(12 + Math.random() * 22)).toFixed(1) + "px");
  const sz = (2.4 + Math.random() * 2.6).toFixed(1) + "px";
  s.style.width = sz; s.style.height = sz;
  el.appendChild(s);
  setTimeout(()=>s.remove(), 820);
}

export function cmdFxClear(){
  const b = $("cmdFx"); if (b) b.replaceChildren();
  try { fxRows.clear(); } catch(e) { /* fxRows 尚未初始化(启动早期) → 忽略 */ }
  cmdFxLastHit = 0; cmdFxEnterTs = 0;
}

/* poll.js 每轮调用: 渲染指令流水 + 只在"连线→断开"那一刻清一次
   (2026-10-14 改: 原来每次轮询 !active 就清, 导致未连线时看不到效果) */
export function fxOnStatus(st){
  if (st.dm_feed && !fxDemoOn) cmdFxRender(st.dm_feed);
  if (fxWasActive && !st.active && !fxDemoOn) cmdFxClear();
  fxWasActive = !!st.active;
}

/* ── 特效演示(?fxdemo=1, 2026-10-14): 未开播/收工后想看效果时用 ──
   纯前端假数据, 走**同一条渲染路径**(cmdFxRender) → 看到的动画与直播时完全一致;
   不需要连线、不需要 Vidu、不需要 TTS/OmniVoice。循环播放一整套指令流水样式。
   用法: http://127.0.0.1:8795/stage?fxdemo=1 */
function fxDemo(){
  if (!/fxdemo/.test(location.search)) return;
  fxDemoOn = true;
  // 演示模式图例(只在 ?fxdemo=1 出现; 直播画面不会有) —— 回答"灰色是什么"这类问题
  try {
    const lg = document.createElement("div");
    lg.id = "fxLegend";
    lg.innerHTML = '<b>🧪 演示模式 · 图例</b><br>'
      + '🌸 <b style="color:#DFBE96;border:1px solid rgba(238,160,140,.45);border-radius:6px;padding:0 4px">沙金牌</b> = 刚执行的动作(2.6s 后也消散)<br>'
      + '🧐 = 已提取成指令, 等你点确认<br>'
      + '🙅 + 横线 = 红线拒绝(脱衣/色情等)<br>'
      + '<span style="color:#8b9bb0">灰色小字</span> = 被拦下: 冷却中 / 该动作刚做过<br>'
      + '<span style="color:#93a7c0">普通小字</span> = 历史指令, 正在化粒子消散';
    const wrap = $("videoWrap");
    if (wrap) wrap.appendChild(lg);
  } catch(e){}
  const SEQ = [
    {kind:"blocked", text:"吃哈密瓜",       name:"吃哈密瓜",       source:"t2"},
    {kind:"suggest", text:"戴上红色凤冠",   name:"戴上红色凤冠",   source:"T2"},
    {kind:"fire",    text:"捧脸杀",         name:"捧脸杀",         source:"t2"},
    {kind:"blocked", text:"转一圈",         name:"转一圈",         source:"t2"},
    {kind:"fire",    text:"对镜头比心",     name:"对镜头比心",     source:"t2"},
    {kind:"deny",    text:"换衣服",         name:"",               source:"t2"},
    {kind:"fire",    text:"凑近眨眼比耶",   name:"凑近眨眼比耶",   source:"t0"},
    {kind:"fire",    text:"戳脸颊卖萌",     name:"戳脸颊卖萌",     source:"manual"},
    {kind:"blocked", text:"甩头发",         name:"甩头发",         source:"t2"},
    {kind:"fire",    text:"对镜头画一颗心", name:"对镜头画一颗心", source:"t2"},
  ];
  const recent = []; let ts = Date.now() / 1000, last = {}, i = 0;
  setInterval(()=>{
    const it = Object.assign({ts: (ts += 2.4)}, SEQ[i++ % SEQ.length]);
    recent.push(it);
    if (recent.length > 7) recent.shift();
    if (it.kind === "fire") last = it;          // 只有真正执行(fire)才高亮+礼花
    cmdFxRender({recent, last});
  }, 2400);
  setTimeout(()=>toast("🎬 特效演示中(?fxdemo=1): 每 2.4 秒一条, 命中的那条放大 + 小礼花"), 700);
}

export function initCmdFx(){
  $("fxPill").addEventListener("click", fxToggle);
  requestAnimationFrame(fxFrame);
  fxDemo();
  fxApply();   // 按上次状态应用(模块内声明顺序已保证 fxRows 先于此处初始化 —— 原单文件时代的 TDZ 坑不复存在)
}
