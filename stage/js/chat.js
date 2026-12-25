/* ══ 底栏输入区: 聊天(经 LLM) / 直发指令(不经 LLM) / 打断 ══
   partial: bottombar.html · CSS: css/layout.css
   API: POST /api/chat {content} → engine.chat: LLM → TTS → 喂流
        (优先级: 歌曲 > 打字聊天 > 弹幕 —— 歌在播排队等歌, 弹幕在播则抢占)
        POST /api/cmd {text, silent} → engine.cmd: type9 直发 Vidu, 她默默做动作
        POST /api/interrupt → type7 打断当前播报
   sendCmdText / markChipBusy / flashChip 同时被 cmds.js / koubo.js / random.js 复用。 */
import { $, api, toast, state } from "./core.js";

export async function sendChatText(t){
  if (!t) return false;
  if (!state.liveId){ toast("先连线再聊", true); return false; }
  try{ await api("/api/chat", {method:"POST", body:JSON.stringify({content:t})}); return true; }
  catch(e){ toast("发送失败: " + (e.message||e), true); return false; }
}
export async function sendCmdText(t, silent){
  if (!t) return false;
  if (!state.liveId){ toast("先连线再聊天", true); return false; }
  try{
    const r = await api("/api/cmd", {method:"POST", body:JSON.stringify({text:t, silent:!!silent})});
    /* 2026-10-16: 动作指令最小间隔(song_action_gap_s 唱歌中 / action_gap_s 其余)。
       2026-10-19 起保序队列: 间隔内的点击按优先级入队顺序补发(队满丢最不重要),
       返回 "sent"(真发出) / "deferred"(已排队, 不是丢了)。
       2026-10-17: silent=true(随机表演) → 桥侧不写字幕流/不亮特效/不计 Top10。 */
    return (r && r.deferred) ? "deferred" : "sent";
  }
  catch(e){ toast("指令失败: " + (e.message||e), true); return false; }
}
/* 让某条动作的 chip 闪一下: sent=金色(真发出) / merged=琥珀(被合并, 没真发)。
   随机表演和手动点击共用 → 面板上"哪条在动"始终看得见。 */
/* 2026-10-29 点击状态: 按下去立刻"发送中", 发出后"等它演"(金色+呼吸小点, 约 4 秒) */
const CMD_BUSY_MS = 4000;      // Vidu 侧一条动作大致演多久(纯前端提示, 不影响发送)
export function markChipBusy(b){
  if (!b) return;
  b.classList.remove("busy", "merged");
  void b.offsetWidth;                       // 强制重排, 让动画重播
  b.classList.add("busy");
  clearTimeout(b._busyT);
  b._busyT = setTimeout(()=>b.classList.remove("busy"), CMD_BUSY_MS);
}
export function flashChip(cmd, r){
  const cls = r === "sent" ? "sent" : (r === "deferred" ? "merged" : "");
  if (!cls) return;
  const b = [...document.querySelectorAll("#cmdGrid button.chip")].find(x => x.dataset.cmd === cmd);
  if (!b) return;
  b.classList.add(cls); setTimeout(()=>b.classList.remove(cls), 900);
}
async function sendChat(){
  const t = $("txt").value.trim();
  if (!t) return;
  if (!state.liveId){ toast("先连线再聊", true); return; }
  $("txt").value = "";
  await sendChatText(t);
}

/* ───────── 直发输入框(2026-10-11): 右下角, 与快捷指令同通道 ─────────
   POST /api/cmd → engine.cmd() → type9 直发 Vidu, 不经 LLM/TTS/队列,
   她默默做动作。未连线时提示; 成功轻提示(动作本身是静默的, 需要确认感)。 */
async function sendCmd(){
  const t = $("txtCmd").value.trim();
  if (!t) return;
  if (!state.liveId){ toast("先连线再发指令", true); return; }
  $("txtCmd").value = "";
  const r = await sendCmdText(t);
  if (r === "sent") toast("已直发 Vidu ✓");
  else if (r === "deferred") toast("唱歌中 · 已合并到最新一条", true);
}

export function initChat(){
  $("btnSend").addEventListener("click", sendChat);
  $("txt").addEventListener("keydown", e=>{ if (e.key === "Enter") sendChat(); });
  $("btnCmdSend").addEventListener("click", sendCmd);
  $("txtCmd").addEventListener("keydown", e=>{ if (e.key === "Enter") sendCmd(); });
  $("btnItt").addEventListener("click", async ()=>{
    try{ await api("/api/interrupt", {method:"POST"}); toast("已打断"); }
    catch(e){ toast("打断失败: " + (e.message||e), true); }
  });
}
