/* ══ 连线 / 挂断 / RTC 入会 / 自动录播 / 未连线底图 / 计时 ══
   partial: video-area.html(#video/#mask/#btnGo/#btnRec/#btnRecFetch/#avatarStill/#soundHint)
            + topbar.html(#btnStop/#timerPill) · CSS: css/video.css
   API: POST /api/live/start(建会话+conn_init) · POST /api/live/stop(挂断) ·
        GET/POST /api/record(录播开关, 建会话时生效) · POST /api/record/fetch(手动拉录播) ·
        GET /api/avatars(底图)。
   RTC: start 返回 rtc 参数 → joinArtc(阿里 SDK, head 常驻) / joinTrtc(按需 loadScript)。
        viewer 只订阅不推流; 上行音频走桥的 WS, 不经 RTC。
   resetUi 由 poll.js 在"会话已结束"时调用; noteRecordState 由 poll.js 每轮调用(录播进度提示)。 */
import { $, api, toast, state, loadScript } from "./core.js";
import { trAdd } from "./transcript.js";
import { maskId } from "./caption.js";

/* ───────── 未连线底图 ─────────
   上一次连线数字人的原始图。数据源与设置抽屉同款(/api/avatars 现成返回
   current_avatar_id + 每个资产的原始图 URL, 临时上传图走 current_image_uri 兜底)。
   纯显示层: 只在 mask 显示/隐藏的既有切换点多一行显隐, 不碰任何连线逻辑。 */
export async function loadAvatarStill(){
  const img = $("avatarStill");
  try{
    const d = await api("/api/avatars");
    let src = "";
    if (d.current_avatar_id){
      const it = (d.items || []).find(x=>x.id === d.current_avatar_id);
      src = (it && it.image) || "";
    }
    if (!src && d.current_image_uri) src = d.current_image_uri;
    if (src){ img.src = src; img.style.display = "block"; }
  }catch(e){ /* 拉不到就保持深色底, 不影响任何功能 */ }
}
export function showAvatarStill(on){
  const img = $("avatarStill");
  img.style.display = (on && img.getAttribute("src")) ? "block" : "none";
}

/* ───────── ⏺ 自动录播开关(2026-10-23, 放在「开始连线」旁边) ─────────
   打开 = 建会话时带 managed_rtc.enable_recording=true, 播完桥自动轮询 /recording
   并把视频下载到 config.rtc.record_dir。⚠ 建会话时生效: 直播中切换要下一场才算。 */
let recOn = false, recState = "";
function renderRec(){
  const b = $("btnRec"); if (!b) return;
  b.classList.toggle("on", recOn);
  b.setAttribute("aria-pressed", recOn ? "true" : "false");
  // 文案也直接给出结论, 不让人从"开/关"里猜; 圆点在 CSS 里(开=白色实心, 关=空心灰)
  b.textContent = recOn ? "录播：已开启" : "录播：已关闭";
  b.title = recOn
    ? "已开启：下次连线开播会自动录像，播完自动下载到本地 · 再点关闭"
    : "已关闭：点一下开启，开播时让 Vidu 服务端录播并自动下载（建会话时生效）";
}
export async function loadRec(){
  try{ const d = await api("/api/record"); recOn = !!d.enabled; renderRec(); }catch(e){ /* 旧桥没有这个接口: 静默 */ }
}
async function toggleRec(){
  const b = $("btnRec"); if (b) b.disabled = true;
  try{
    const d = await api("/api/record", {method:"POST", body:JSON.stringify({enabled: !recOn})});
    recOn = !!d.enabled; renderRec();
    toast(recOn ? "录播已开启 · 下次连线开播时生效" : "录播已关闭 · 下次连线起不再录");
  }catch(e){ toast("切换录播失败: " + (e.message||e), true); }
  finally{ if (b) b.disabled = false; }
}
async function fetchRec(){
  const b = $("btnRecFetch"); if (b) b.disabled = true;
  try{
    const d = await api("/api/record/fetch", {method:"POST", body:JSON.stringify({})});
    if (d && d.ok) toast("⏺ 开始拉取录播（场次 " + d.live_id + "）");
    else toast("拉取失败：" + ((d && d.error) || "未知"), true);
  }catch(e){ toast("拉取失败: " + (e.message||e), true); }
  finally{ if (b) b.disabled = false; }
}
/* poll.js 每轮调用: ⏺ 录播进度(2026-10-23) 封盘→下载→完成 各提示一次(由桥端 _fetch_recording 驱动) */
export function noteRecordState(st){
  if (!st.record) return;
  const rs = st.record.state || "";
  // ⚠ 不能用 st.record.enabled 覆盖开关状态 —— 那是"本场会话"是否在录(建会话时定格),
  //   和 config 里的开关(下一场生效)不是一回事, 之前这里会把用户刚点开的按钮又刷回"关"。
  //   本场是否在录只体现在顶栏 pill 的 " · ⏺" 上。
  if (rs !== recState){
    recState = rs;
    if (rs === "downloading") toast("⏺ 录播封盘完成，开始下载…");
    else if (rs === "done") toast("⏺ 录播已保存：" + ((st.record.files || []).map(f => f.name).join("、") || ""));
    else if (rs === "error") toast("⏺ 录播失败：" + (st.record.error || "未知"), true);
    else if (rs === "empty") toast("⏺ 服务端没有产出录播文件", true);
  }
}

/* ───────── 连线 ───────── */
export async function start(){
  if (state.busy) return;
  state.busy = true;
  $("btnGo").disabled = true;
  $("maskCap").textContent = "正在创建会话…";
  try{
    const res = await api("/api/live/start", {method:"POST", body:JSON.stringify({})});
    state.liveId = res.live_id;
    state.rtc = res.rtc;
    state.startedAt = Date.now();
    $("btnStop").style.display = "";
    $("maskCap").textContent = "已建会话 " + maskId(res.live_id) + " · RTC=" + res.rtc.provider + "（" + (res.rtc.source==="managed"?"托管":"自备") + "）";
    await joinRtc(res.rtc);
  }catch(e){
    $("maskCap").textContent = "连线失败：" + (e.message || e);
    $("btnGo").disabled = false;
    toast("连线失败: " + (e.message||e), true);
  }finally{
    state.busy = false;
  }
}

async function joinRtc(rtc){
  if (rtc.provider === "trtc") return joinTrtc(rtc);
  if (rtc.provider === "agora"){ toast("v1 暂未接 Agora SDK，请在设置里改用 artc/trtc", true); return; }
  return joinArtc(rtc);
}

async function joinArtc(rtc){
  if (!window.AliRtcEngine){ toast("AliRTC SDK 未加载（g.alicdn.com 可达性？）", true); return; }
  let supported;
  try{ supported = await window.AliRtcEngine.isSupported(); }
  catch(e){ supported = {support:true}; }
  if (supported && supported.support === false){ toast("当前浏览器不支持 AliRTC: " + (supported.reason||""), true); return; }
  try{ window.AliRtcEngine.setLogLevel(0); }catch(e){}
  const engine = window.AliRtcEngine.getInstance();
  state.engine = engine; state.rtcKind = "artc";
  engine.on("remoteUserOnLineNotify", uid=>{
    trAdd("sys", "数字人推流端已上线: " + uid);
    setTimeout(()=>bindView(uid), 400);
    setTimeout(()=>bindView(uid), 2200);
  });
  engine.on("remoteUserOffLineNotify", uid=>trAdd("sys", "推流端离线: " + uid));
  engine.on("videoSubscribeStateChanged", (uid, o, n)=>{ trAdd("srv", "video_state uid="+uid+" "+o+"→"+n); bindView(uid); });
  engine.on("connectionStateChange", (cur, old)=>trAdd("srv", "RTC: "+old+"→"+cur));
  engine.on("bye", code=>trAdd("sys", "RTC bye code="+code));
  function bindView(uid){
    try{ engine.setRemoteViewConfig($("video"), uid, 1); }catch(e){}
    try{ engine.setRemoteViewConfig($("video"), uid, 2); }catch(e){}
    tryPlay();
  }
  // viewer 只订阅不推流(上行音频走桥的 WS, 不经 RTC)
  const call = async (m, ...a)=>{ if (typeof engine[m] === "function") await engine[m](...a); };
  try{ await call("setChannelProfile", "communication"); }catch(e){}
  try{ await call("setDefaultPublishLocalAudioStream", false); }catch(e){}
  try{ await call("setDefaultPublishLocalVideoStream", false); }catch(e){}
  try{ await call("setDefaultSubscribeAllRemoteAudioStreams", true); }catch(e){}
  try{ await call("setDefaultSubscribeAllRemoteVideoStreams", true); }catch(e){}
  $("maskCap").textContent = "RTC 入会中(" + rtc.provider + ") · 频道 " + maskId(rtc.channel_id) + " …";
  // 2026-10-20: F5 后重连时, 服务端上一场的频道成员可能还没彻底掉线 → join 会 reject,
  // 以前没兜住就弹「页面异步出错」。这里重试一次并给可读提示。
  let _joined = false, _lastErr = null;
  for (let attempt = 1; attempt <= 2 && !_joined; attempt++){
    try{
      await engine.joinChannel(rtc.token, rtc.user_id);
      _joined = true;
    }catch(err){
      _lastErr = err;
      console.warn("[rtc] joinChannel 第 " + attempt + " 次失败:", err);
      if (attempt === 1) await new Promise(r => setTimeout(r, 1500));
    }
  }
  if (!_joined){
    const msg = (_lastErr && (_lastErr.message || _lastErr.code || String(_lastErr))) || "未知错误";
    $("maskCap").textContent = "RTC 入会失败（已重试）：" + msg;
    toast("RTC 入会失败（已重试一次）：" + msg + " · 再点一次「开始连线」即可", true);
    return;
  }
  state.joined = true;
  trAdd("sys", "已入 RTC 频道 " + rtc.channel_id + "，等她推流…");
  $("mask").style.display = "none";
  showAvatarStill(false);
  startTimers();
}

async function joinTrtc(rtc){
  await loadScript("https://web.sdk.qcloud.com/trtc/webrtc/v5/dist/trtc.js");
  if (!window.TRTC){ toast("TRTC SDK 未就绪", true); return; }
  const client = TRTC.create();
  state.engine = client; state.rtcKind = "trtc";
  client.on(TRTC.EVENT.REMOTE_USER_ENTER, e=>trAdd("sys", "推流端进入: " + e.userId));
  client.on(TRTC.EVENT.REMOTE_USER_EXIT, e=>trAdd("sys", "推流端离开: " + e.userId));
  client.on(TRTC.EVENT.ERROR, e=>trAdd("sys", "TRTC 错误: " + (e.message||e)));
  client.on(TRTC.EVENT.REMOTE_VIDEO_AVAILABLE, async e=>{
    try{
      $("video").style.display = "none";
      await client.startRemoteVideo({userId:e.userId, streamType:e.streamType,
        view: $("video").parentElement, option:{fillMode:"contain"}});
      tryPlay();
    }catch(err){ trAdd("sys", "订阅远端视频失败: " + (err.message||err)); }
  });
  $("maskCap").textContent = "TRTC 入会中 · 房间 " + maskId(rtc.channel_id) + " …";
  await client.enterRoom({strRoomId: rtc.channel_id, scene:"rtc",
    sdkAppId: Number(rtc.app_id), userId: rtc.user_id, userSig: rtc.token});
  state.joined = true;
  trAdd("sys", "已进 TRTC 房间 " + rtc.channel_id);
  $("mask").style.display = "none";
  showAvatarStill(false);
  startTimers();
}

function tryPlay(){
  const v = $("video");
  v.muted = false;
  v.play().then(()=>{ $("soundHint").style.display = "none"; })
          .catch(()=>{ $("soundHint").style.display = "flex"; });
}

function leaveRtc(){
  const e = state.engine;
  try{
    if (state.rtcKind === "trtc" && e) e.exitRoom().catch(()=>{});
    else if (e){ e.leaveChannel && e.leaveChannel().catch(()=>{}); }
  }catch(err){}
  finally{
    if (e && typeof e.destroy === "function"){ try{ e.destroy(); }catch(err){} }
    state.engine = null; state.joined = false; state.rtcKind = "";
    $("video").srcObject = null;
    $("video").style.display = "";
  }
}

function startTimers(){
  clearInterval(state.timerTimer);
  state.timerTimer = setInterval(()=>{
    if (!state.liveId) return;
    const s = Math.floor((Date.now() - state.startedAt)/1000);
    $("timerPill").textContent = Math.floor(s/60) + ":" + String(s%60).padStart(2,"0");
  }, 500);
}

/* poll.js 发现会话已结束 → 复位整个舞台 UI */
export function resetUi(){
  state.liveId = null; state.rtc = null; state.since = 0;
  $("btnStop").style.display = "none";
  $("mask").style.display = "";
  showAvatarStill(true);
  $("maskCap").textContent = "已结束。点「开始连线」重新开一场。";
  $("btnGo").disabled = false;
  $("timerPill").style.display = "none";
  leaveRtc();
}

export function initLive(){
  $("btnRec") && $("btnRec").addEventListener("click", toggleRec);
  $("btnRecFetch") && $("btnRecFetch").addEventListener("click", fetchRec);
  loadRec();
  $("soundHint").addEventListener("click", tryPlay);
  $("video").addEventListener("click", tryPlay);
  $("btnGo").addEventListener("click", start);
  $("btnStop").addEventListener("click", async ()=>{
    $("btnStop").disabled = true;
    try{ await api("/api/live/stop", {method:"POST"}); }
    catch(e){ toast("挂断失败: " + (e.message||e), true); }
    finally{ $("btnStop").disabled = false; }
  });
}
