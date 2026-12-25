/* ══ 状态轮询总调度: GET /api/live/status?since=N, 每 1.2s 一次 ══
   这是页面与后台联动的主动脉。一次轮询拿回:
     phase/active/error     → 顶栏状态 pill
     new_transcripts        → trAdd(右栏字幕/事件, 游标 since 增量)
     speaking/speaking_text → "她在说" pill + 点播高亮(songs.syncSongState)
     caption_lines/idx      → 歌词面板(lyrics.renderLyrics)
     dm_feed                → 动作指令特效(cmdFx.fxOnStatus)
     stats                  → 📊 统计条(stats.renderStats)
     vip                    → 快捷指令面板的贵宾徽章(renderVipBadge)
     record                 → 录播进度提示(live.noteRecordState)
     ended                  → 会话结束 → live.resetUi
   本模块只做分发, 各渲染细节在对应功能模块里。 */
import { $, api, state } from "./core.js";
import { trAdd } from "./transcript.js";
import { capSuppress, capClear, setCapLyricSet } from "./caption.js";
import { renderLyrics } from "./lyrics.js";
import { fxOnStatus } from "./cmd-fx.js";
import { renderStats } from "./stats.js";
import { resetUi, noteRecordState } from "./live.js";
import { syncSongState } from "./songs.js";

/* 本场贵宾徽章(送礼 >99 钻): 数据在 status.vip, 展示在快捷指令面板头部 */
function renderVipBadge(st){
  const el = $("vipBadge"); if (!el) return;
  const v = (st && st.vip) || null;
  const list = (v && v.list) || [];
  if (!list.length){ el.style.display = "none"; return; }
  el.style.display = "";
  el.textContent = "⭐ 贵宾 " + list.length + (list[0] ? " · " + list[0].nick : "");
  el.title = "本场贵宾（最近达标在前）：\n" +
    list.map(x => `${x.nick} · ${x.spent}钻 · ${x.count}次 · ${x.ago_s}s前`).join("\n");
}

async function poll(){
  try{
    const st = await api("/api/live/status?since=" + state.since);
    state.phase = st.phase;
    renderVipBadge(st);
    renderStats(st);
    const pill = $("phasePill");
    pill.className = "pill " + (st.active ? "live" : (st.error ? "err" : ""));
    pill.textContent = st.active ? (st.mode === "managed" ? "直播中 · 托管RTC" : "直播中 · 自备RTC")
                     : (st.phase === "creating" ? "会话创建中…" : (st.error ? "错误" : "未连线"));
    if (st.record && st.record.enabled && st.active) pill.textContent += " · ⏺";   // 本场在录
    $("speakPill").style.display = st.speaking ? "" : "none";
    noteRecordState(st);                       // ⏺ 录播进度: 封盘→下载→完成 各提示一次
    if (st.speaking_text) $("speakPill").textContent = "她在说: " + st.speaking_text.slice(0, 18) + "…";
    const np = syncSongState(st);              // 点播高亮镜像 + 停止演唱按钮
    capSuppress(!!np);                         // 放歌 → 画面字幕层让位歌词面板; 歌停/停止演唱 → 贴回来
    setCapLyricSet(st.caption_lines);          // 歌词行永不上画面(安全网)
    renderLyrics(st);                          // 歌词面板(音乐软件式滚动)
    if (!st.active) capClear();                // 未连线/已挂断 → 清掉画面内残留字幕(否则会盖在遮罩上)
    fxOnStatus(st);                            // 动作指令特效(中间偏右): 滚动 + 命中高亮 + 小礼花
    const vp = $("voicePill");
    vp.style.display = "";
    vp.textContent = "🎙 " + (st.voice || "?");
    if (st.transcripts_total != null && st.transcripts_total < state.since) state.since = 0;   // 桥重启过(tr_total 归零) → 游标重置, 否则新字幕全被旧游标挡掉(2026-10-13)
    if (st.new_transcripts) for (const t of st.new_transcripts){ state.since = Math.max(state.since, t.i); trAdd(t.role, t.text, t.role + ":" + t.i); }
    if (!st.active && state.liveId){
      // 会话结束
      const end = st.ended || {};
      trAdd("sys", "会话已结束(" + (end.reason||st.phase) + ")" +
        (end.billed_seconds != null ? ` · 计费 ${end.billed_seconds}s` : "") +
        (end.credits_cost != null ? ` · ${end.credits_cost} 积分` : ""));
      resetUi();
    }
    if (st.error && st.phase === "idle" && !state.liveId){
      pill.className = "pill err"; pill.textContent = "错误";
    }
  }catch(e){ /* 网络抖动忽略, 下一轮再试 */ }
}

export function startPolling(){
  poll();
  state.pollTimer = setInterval(poll, 1200);
}
