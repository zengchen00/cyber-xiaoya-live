/* ══ 🎵 点播歌单面板 ══
   partial: partials/panel-songs.html · CSS: css/songs.css + panel-common.css
   API: GET /api/tts/files(列表, files_dir + song_dirs 挂载) ·
        POST /api/say/file {file_name, script}(点播, 桥侧排队: 歌曲 > 聊天 > 弹幕) ·
        POST /api/tts/upload(multipart 上传) · POST /api/tts/import-folder(服务端本机拷贝) ·
        POST /api/tts/delete(删除, 仅 main 目录) · POST /api/interrupt(停止演唱)。
   syncSongState 由 poll.js 每轮调用: speaking_text="[文件] xxx" → 播放中绿色高亮镜像。 */
import { $, api, toast, state } from "./core.js";
import { capSuppress } from "./caption.js";

let songCache = [];
let songPlaying = null;
let songFold = {};            // 专辑分组折叠状态: 分组名 → true 表示收起(点标题切换)

export async function refreshFiles(){
  try{
    const d = await api("/api/tts/files");
    songCache = d.files;
    $("songLocalPath").title = "点播目录: " + d.dir;
    renderSongs();
  }catch(e){}
}
function songLibLabel(lib){
  if (!lib || lib === "main") return "📁 本地点播目录";
  return "💿 " + lib;
}
function renderSongs(){
  const grid = $("songGrid");
  const kw = $("songFilter").value.trim().toLowerCase();
  const list = kw ? songCache.filter(f => f.name.toLowerCase().includes(kw)) : songCache;
  $("songCount").textContent = songCache.length ? `(${songCache.length} 首)` : "";
  grid.innerHTML = "";
  if (!list.length){
    grid.innerHTML = `<div class="empty">${songCache.length ? "没有匹配的歌"
      : "歌单还是空的 —— 「📂 选歌曲文件」/「🗂 选整个文件夹」/「📥 导入本机文件夹」任选其一"}</div>`;
    return;
  }
  let curLib = null;
  for (const f of list){
    if (f.lib !== curLib){
      curLib = f.lib;
      const total = songCache.filter(x => x.lib === curLib).length;
      const folded = !!songFold[curLib] && !kw;      // 搜索时强制展开
      const h = document.createElement("div");
      h.className = "songlib";
      const s1 = document.createElement("span");
      s1.textContent = (folded ? "▸ " : "▾ ") + songLibLabel(curLib);
      const s2 = document.createElement("span");
      s2.className = "n"; s2.textContent = total + " 首";
      const s3 = document.createElement("span");
      s3.className = "ar"; s3.textContent = folded ? "已收起 · 点击展开" : "";
      h.appendChild(s1); h.appendChild(s2); h.appendChild(s3);
      h.addEventListener("click", () => { songFold[curLib] = !songFold[curLib]; renderSongs(); });
      grid.appendChild(h);
    }
    if (songFold[f.lib] && !kw) continue;            // 收起的分组只留标题
    const el = document.createElement("div");
    el.className = "song" + (songPlaying === f.name ? " playing" : "");
    el.title = `${f.name} · ${(f.size/1048576).toFixed(1)}MB\n点击=播放 · ✎=带字幕播放 · ×=删除`;
    const t = document.createElement("div");
    t.className = "t"; t.textContent = "♪ " + f.name.replace(/\.[^.]+$/, "");
    const m = document.createElement("small");
    m.textContent = (f.size/1048576).toFixed(1) + "MB" + (songPlaying === f.name ? " · ▶ 播放中" : "");
    const del = document.createElement("button");
    del.className = "del"; del.textContent = "×"; del.title = "从歌单删除";
    del.addEventListener("click", ev => { ev.stopPropagation(); delSong(f.name); });
    const scr = document.createElement("button");
    scr.className = "scr"; scr.textContent = "✎"; scr.title = "带字幕文本播放";
    scr.addEventListener("click", ev => { ev.stopPropagation(); playSong(f.name, true); });
    el.appendChild(t); el.appendChild(m); el.appendChild(scr);
    if (f.lib === "main") el.appendChild(del);       // 挂载歌单(lib)只读: 不给 × , 免得误点报错
    el.addEventListener("click", () => playSong(f.name, false));
    grid.appendChild(el);
  }
}
async function playSong(name, askScript){
  if (!state.liveId){ toast("先连线再点播", true); return; }
  let script = "";
  if (askScript) script = prompt("同步字幕文本(可空; 歌名同名 .txt 会自动带上):", "") || "";
  capSuppress(true);            // 点歌瞬间就藏画面字幕层(不用等下一次轮询), 免得先露一眼歌词
  try{
    const r = await api("/api/say/file", {method:"POST", body:JSON.stringify({file_name:name, script})});
    toast("▶ " + name + " (" + r.seconds + "s)");
  }catch(e){
    capSuppress(false);         // 点播失败 → 立刻恢复
    toast("点播失败: " + (e.message||e), true);
  }
}
async function delSong(name){
  if (!confirm("从歌单删除 " + name + " ?")) return;
  try{
    await api("/api/tts/delete", {method:"POST", body:JSON.stringify({file_name:name})});
    toast("已删除 " + name); refreshFiles();
  }catch(e){ toast("删除失败: " + (e.message||e), true); }
}
async function uploadSongs(fileList){
  const arr = [...fileList].filter(f => f.size > 0);
  if (!arr.length) return;
  toast("上传中 " + arr.length + " 个文件…");
  const fd = new FormData();
  for (const f of arr) fd.append("files", f, f.name);
  try{
    const r = await fetch("/api/tts/upload", {method:"POST", body:fd});
    const j = await r.json();
    if (!r.ok) throw new Error(j.detail || r.status);
    toast(`已上传 ${j.count}/${arr.length} 个`);
    refreshFiles();
  }catch(e){ toast("上传失败: " + (e.message||e), true); }
}

/* poll.js 每轮调用: 点播高亮镜像(speaking_text = "[文件] xxx") + 停止演唱按钮红色高亮。
   返回正在播的文件名(没有则 null), poll 用它决定画面字幕层是否让位歌词。 */
export function syncSongState(st){
  const np = (st.speaking && st.speaking_text || "").startsWith("[文件] ") ? st.speaking_text.slice(5) : null;
  if (np !== songPlaying){ songPlaying = np; if ($("songs").classList.contains("open")) renderSongs(); }
  const bsStop = $("btnStopSong");
  if (bsStop) bsStop.classList.toggle("on", !!np);   // 演唱中 → 红色高亮提示可停
  return np;
}

export function initSongs(){
  $("btnSongs").addEventListener("click", ()=>{
    const p = $("songs"); p.classList.toggle("open");
    if (p.classList.contains("open")){
      $("vpanel").classList.remove("open"); $("cmds").classList.remove("open");
      refreshFiles();
      const sp = localStorage.getItem("s2s_songPath");
      if (sp) $("songLocalPath").value = sp;
    }
  });
  $("btnSongsX").addEventListener("click", ()=>$("songs").classList.remove("open"));
  $("btnSongRefresh").addEventListener("click", refreshFiles);
  $("songFilter").addEventListener("input", renderSongs);
  $("btnPickFiles").addEventListener("click", ()=>$("songFiles").click());
  $("btnPickDir").addEventListener("click", ()=>$("songDir").click());
  $("songFiles").addEventListener("change", e => { uploadSongs(e.target.files); e.target.value = ""; });
  $("songDir").addEventListener("change", e => { uploadSongs(e.target.files); e.target.value = ""; });
  $("btnImportFolder").addEventListener("click", async ()=>{
    const p = $("songLocalPath").value.trim();
    if (!p){ toast("先填本机歌曲文件夹路径", true); return; }
    localStorage.setItem("s2s_songPath", p);
    const btn = $("btnImportFolder");
    btn.disabled = true; btn.textContent = "导入中…";
    try{
      const r = await api("/api/tts/import-folder", {method:"POST", body:JSON.stringify({path:p})});
      toast(`导入完成: 新增 ${r.imported} · 重复跳过 ${r.skipped}` + (r.failed ? ` · 失败 ${r.failed}` : ""));
      refreshFiles();
    }catch(e){ toast("导入失败: " + (e.message||e), true); }
    finally{ btn.disabled = false; btn.textContent = "📥 导入本机文件夹"; }
  });
  /* 停止演唱: 打断当前播放, 歌词面板/点播高亮随状态轮询自动复位 */
  $("btnStopSong").addEventListener("click", async ()=>{
    $("btnStopSong").disabled = true;
    try{ await api("/api/interrupt", {method:"POST"}); toast("已停止演唱"); }
    catch(e){ toast("停止失败: " + (e.message||e), true); }
    finally{ $("btnStopSong").disabled = false; }
  });
}
