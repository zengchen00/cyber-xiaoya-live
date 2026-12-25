/* ══ 右栏「字幕 / 事件」流 + 视频容器底部「会话日志条」 ══
   partial: right-panel.html(#trList) + video-area.html(#sessLog) · CSS: css/transcript.css + video.css
   数据来源: poll.js 把 /api/live/status 的 new_transcripts 逐条喂给 trAdd;
             RTC 事件/本地操作提示也直接调 trAdd("sys"/"srv", …)。
   trAdd 同时镜像两份到画面层: capPush(中央字幕) + sessAdd(底部日志条, 仅 sys)。 */
import { $ } from "./core.js";
import { capPush, maskId, CAP_SYS_NOISE } from "./caption.js";

export function trAdd(role, text, key){
  if (key != null){ if (trAdd._seen === undefined) trAdd._seen = new Set();
    if (trAdd._seen.size > 8000) trAdd._seen.clear();   // 长跑防膨胀(2026-10-13): 纯去重缓存, 清掉最多重画一条
    if (trAdd._seen.has(key)) return; trAdd._seen.add(key); }
  const d = document.createElement("div");
  d.className = "tr " + role;
  // 弹幕行已经自带【弹幕】前缀, 不要再套 "我 " (会读成"我 【弹幕】xxx", 也别扭)
  if (role === "user" && !text.startsWith("【弹幕")){ d.textContent = "我 " + text; }
  else if (role === "dh"){
    const b = document.createElement("b"); b.textContent = "她 ";
    d.append(b, document.createTextNode(text));
  } else { d.textContent = text; }
  const list = $("trList");
  list.appendChild(d);
  while (list.children.length > 300) list.removeChild(list.firstChild);
  list.scrollTop = list.scrollHeight;
  capPush(role, text);          // 同步一份到画面内覆盖层(推流可见)
  if (role === "sys") sessAdd(text);   // 同步一份到视频容器底部会话日志条(推流可见)
}

/* ── 会话日志·底部条: sys 事件镜像(会话已创建/已结束·计费/强制挂断/点播…)。
   与右侧字幕/事件同源; 隐私打码走 maskId(推流画面不上内部 ID, 可在设置里关);
   CAP_SYS_NOISE 的运维噪音同样不上; 新会话的「会话已创建」自动清掉上一场 ── */
export function sessAdd(text){
  const box = $("sessLog"); if (!box) return;
  const t = maskId((text || "").trim());
  if (!t || CAP_SYS_NOISE.some(w => t.includes(w))) return;
  if (/^会话已创建/.test(t)) box.replaceChildren();
  const d = document.createElement("div");
  d.className = "sl"; d.textContent = t;
  box.appendChild(d);
  while (box.children.length > 6) box.removeChild(box.firstChild);
  box.style.display = "flex";
}
