/* ══ 画面内「字幕 + 事件」覆盖层(推流可见) + 隐私打码 + 阴影配置 ══
   partial: video-area.html 里的 #capOverlay · CSS: css/caption.css
   为什么单独做一层: 右侧容器是主播自己看的, 推流出去观众看不到;
   这一层 absolute 覆盖在数字人画面上(居中, Y 在歌词下方), 不改任何布局 → 零位移。
   配置来源: GET /api/settings 的 stage 段(drawer.js 读入 capCfg, btnSave 写回)。
   被谁调用: transcript.js(trAdd→capPush) · poll.js(capSuppress/capClear/setCapLyricSet) ·
             songs.js(放歌让位) · splitter.js(宽度变化后 capRender)。 */
import { $ } from "./core.js";

/* 隐私打码（用户 2026-10-10）: 这个页面会被推流到直播间, 会话/推流端/频道 ID 一律不上屏。
   只打码"内部标识", 不动正常文案; 桥的日志文件里仍保留完整 ID 供排查。
   不是密钥级泄露(调 Vidu 要 API Key、进 RTC 要令牌), 但内部 ID 没必要给观众看。 */
export function maskId(s){
  if (!capCfg.maskIds) return s;
  return String(s == null ? "" : s)
    .replace(/live-video-push-[0-9\-]+/gi, "推流端")
    .replace(/live_id=\S+/gi, "live_id=***")
    .replace(/\b(uid|channel_id|room_id|app_id|avatar_id|trtc_id|artc_id)=[0-9A-Za-z\-_]+/gi, "$1=***")
    .replace(/\b\d{12,}\b/g, "***");
}

const capLines = [];
let capFadeTimer = null;
/* ── 画面层不显示的系统提示(纯运维噪音; 右侧面板照旧全留, 方便排查) ──
   用户 2026-10-10: 「弹幕播报让位给歌曲/用户操作」这类也不该给观众看。
   要再屏蔽别的, 往这里加关键词即可。 */
export const CAP_SYS_NOISE = [
  "弹幕播报让位", "弹幕播报被让位", "弹幕播报异常",
  "歌曲播放中, 弹幕排队",
  "LLM 回答超时", "LLM 失败", "TTS 失败",
  "WS 已连接", "conn_init", "渲染侧就绪",
  "喂流落后",                      // 桥侧诊断行(给主播看的), 不上画面
];

/* 放歌期间让位: 歌词有专门的音乐面板, 这层再显示一遍就重复了(用户 2026-10-10)。
   点歌瞬间就抑制(页面自己知道), 轮询负责"歌停/手动停止演唱后贴回来"。 */
let capSuppressed = false;
let capLyricSet = new Set();          // 当前歌词行 → 永不上画面(安全网)
export function setCapLyricSet(lines){ capLyricSet = new Set(lines || []); }
export function capSuppress(on){
  on = !!on;
  if (on === capSuppressed) return;
  capSuppressed = on;
  if (on) capLines.length = 0;        // 抑制期间不累积, 免得歌停后残留歌词
  capRender();
}
/* 画面内字幕层配置(设置抽屉「画面内字幕层」段 → config.json 的 stage 段) */
export const capCfg = {on: true, offsetPx: 200, lines: 3, fontPx: 17, fadeSec: 20, showSys: true,
                       maskIds: true, shadow: "light"};

/* 阴影强度 4 档(用户 2026-10-10: 原来的 4 层黑阴影在歌词下面像垫了条灰黑底色 → 默认调成"淡")
   none=完全不要裸影 light=紧贴柔影(默认) medium=略强 strong=旧样式 */
export const SHADOW_STEPS = {
  none:   ["none", "none", "none"],
  light:  ["0 1px 2px rgba(0,0,0,.45)",
           "0 1px 3px rgba(0,0,0,.6), 0 2px 9px rgba(0,0,0,.32)",
           "0 1px 2px rgba(0,0,0,.55), 0 2px 8px rgba(0,0,0,.3)"],
  medium: ["0 1px 3px rgba(0,0,0,.7), 0 2px 8px rgba(0,0,0,.45)",
           "0 1px 4px rgba(0,0,0,.8), 0 3px 12px rgba(0,0,0,.5)",
           "0 1px 3px rgba(0,0,0,.75), 0 2px 10px rgba(0,0,0,.45)"],
  strong: ["0 0 3px rgba(0,0,0,.95), 0 1px 4px rgba(0,0,0,.95), 0 2px 10px rgba(0,0,0,.9), 0 0 14px rgba(0,0,0,.65)",
           "0 0 4px rgba(0,0,0,.95), 0 1px 4px rgba(0,0,0,.95), 0 4px 14px rgba(0,0,0,.8)",
           "0 0 3px rgba(0,0,0,.95), 0 1px 4px rgba(0,0,0,.95), 0 2px 10px rgba(0,0,0,.9), 0 0 14px rgba(0,0,0,.6)"],
};
export function applyShadow(){
  const st = SHADOW_STEPS[capCfg.shadow] || SHADOW_STEPS.light;
  const r = document.documentElement.style;
  r.setProperty("--lyr-sh", st[0]);       // 历史歌词行
  r.setProperty("--lyr-sh-on", st[1]);    // 当前歌词行
  r.setProperty("--cap-sh", st[2]);       // 画面内字幕层
}
export function applyCapCfg(){
  const box = $("capOverlay"); if (!box) return;
  box.style.setProperty("--cap-off", capCfg.offsetPx + "px");
  box.style.setProperty("--cap-font", capCfg.fontPx + "px");
  applyShadow();
  if (!capCfg.on){ box.style.display = "none"; return; }
  capRender();
}
function capMaxLines(){                            // 视频区越矮显示越少, 免得贴到底边被裁
  const h = ($("videoWrap") || {}).clientHeight || 800;
  const fit = h < 520 ? 1 : (h < 660 ? 2 : 4);
  return Math.max(1, Math.min(capCfg.lines, fit));
}
export function capRender(){
  const box = $("capOverlay"); if (!box) return;
  if (!capCfg.on || capSuppressed){ box.style.display = "none"; return; }
  const inner = box.firstElementChild;
  const shown = capLines.slice(-capMaxLines());
  const items = shown.map((l, i) => {
    const n = document.createElement("div");
    const age = shown.length - 1 - i;             // 0 = 最新
    n.className = "cap " + l.role + (age === 1 ? " old1" : (age >= 2 ? " old2" : ""));
    n.textContent = l.text;
    return n;
  });
  inner.replaceChildren(...items);
  box.style.display = shown.length ? "" : "none";
}
export function capPush(role, text){
  if (role === "srv") return;                     // RTC 技术事件不上画面(噪音)
  if (!capCfg.on || capSuppressed) return;        // 放歌中/整层关闭 → 不收
  if (role === "sys") return;                     // sys 事件(推流端已上线/已加入RTC频道/会话创建/点播…)不上画面中央,
                                                  // 2026-10-13 起一律走底部「会话日志条」#sessLog(推流可见, 隐私打码同 maskId)
  let t = String(text == null ? "" : text).trim();
  if (!t) return;
  if (role === "user" && t.startsWith("【弹幕·未念】")) return;   // 只答不念的弹幕不上画面(用户 2026-10-10);
  if (role === "user" && !t.startsWith("【弹幕")) return;   // 天工打字/命令不上画面(用户 2026-10-11): 观众只看弹幕和她的回答
  if (role === "sys" && CAP_SYS_NOISE.some(k => t.includes(k))) return;   // 运维噪音不上画面
  t = maskId(t);                                  // 只有画面层打码(会被推流); 右侧面板保留原始 ID
  if (role === "dh" && capLyricSet.has(t)) return;   // 歌词行有专门的音乐面板, 别重复
  capLines.push({role, text: t});
  while (capLines.length > 4) capLines.shift();
  const box = $("capOverlay"); if (!box) return;
  box.style.display = "";
  box.style.opacity = "1";
  capRender();
  if (capFadeTimer) clearTimeout(capFadeTimer);
  capFadeTimer = setTimeout(()=>{ const b = $("capOverlay"); if (b) b.style.opacity = "0"; },
                            Math.max(3, capCfg.fadeSec) * 1000);
}
export function capClear(){
  if (!capLines.length) return;
  capLines.length = 0;
  capRender();
}
export function initCaption(){
  window.addEventListener("resize", ()=>{ capRender(); });
}
