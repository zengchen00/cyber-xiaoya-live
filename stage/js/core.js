/* ══ 核心工具 + 全局会话状态(所有模块的地基, 不依赖其它模块) ══
   $ / api / toast / loadScript / state + 全局错误兜底。
   后台: 所有 /api/* 都由 src/bridge.py(FastAPI) 提供, api() 是统一的 fetch 封装。 */
export const $ = id => document.getElementById(id);

/* 2026-10-17: 页面脚本任何未捕获错误都显式提示 —— 之前一个 TDZ 报错让"连线按钮没反应"且完全静默 */
window.addEventListener("error", e => {
  try { toast("页面脚本出错: " + (e.message || e), true); } catch(_) {}
  try { console.error("[stage error]", e.message, e.filename + ":" + e.lineno); } catch(_) {}
});
window.addEventListener("unhandledrejection", e => {
  try { const r = e.reason; let dump = ""; try { dump = JSON.stringify(r); } catch(_e) { dump = String(r); } const msg = (r && (r.message || r.msg || r.errorMessage || r.error)) || dump || String(r); const where = (r && r.stack) ? String(r.stack).split("\n").slice(1, 3).join(" | ") : ""; console.error("[page] 未处理的异步异常:", dump, r); window.__lastAsyncErr = dump; const _st = String((r && r.stack) || "") + " " + dump; if (/inpage\.js|TronWeb|TronLink|wallet must has/i.test(_st)) { console.warn("[page] 忽略第三方插件异常(钱包类扩展):", dump); } else toast("页面异步出错: " + String(msg).slice(0, 140) + (where ? "  ← " + where : ""), true); } catch(_e2) {}
});

/* 会话状态(原页面同名全局对象): liveId=本场会话 / rtc=入会参数 / engine=RTC 实例 /
   since=字幕游标 / phase=桥侧阶段。live.js 写, poll.js 读。 */
export const state = {liveId:null, rtc:null, joined:false, engine:null, rtcKind:"", since:0,
                      pollTimer:null, timerTimer:null, startedAt:0, phase:"idle"};

export function toast(msg, bad){
  const d = document.createElement("div");
  d.className = "toast" + (bad ? " bad" : "");
  d.textContent = msg;
  $("toasts").appendChild(d);
  setTimeout(()=>d.remove(), 3600);
}

/* 统一 API 封装: JSON 进 JSON 出, 非 2xx 抛 Error(后端 HTTPException 的 detail 作为消息) */
export async function api(path, opt){
  const r = await fetch(path, Object.assign({headers:{"Content-Type":"application/json"}}, opt||{}));
  const body = await r.json().catch(()=>({}));
  if (!r.ok) throw new Error(body.detail || (r.status + " " + r.statusText));
  return body;
}

/* 按需加载第三方 SDK(目前只有 TRTC; ARTC 在 index.html <head> 里常驻) */
export function loadScript(src, timeoutMs){
  return new Promise((res, rej)=>{
    if (document.querySelector(`script[src="${src}"]`)) return res();
    const s = document.createElement("script");
    s.src = src; s.onload = res;
    s.onerror = ()=>rej(new Error("SDK 加载失败: " + src));
    document.head.appendChild(s);
    setTimeout(()=>rej(new Error("SDK 加载超时")), timeoutMs||20000);
  });
}
