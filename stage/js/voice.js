/* ══ 🎙 音色: 顶栏 pill → 热切面板 + 设置抽屉「声音」分区 ══
   partial: partials/panel-voice.html + drawer/sect-voice.html · CSS: css/voice.css
   API: GET /api/tts/voices(列表) · POST /api/tts/voice {name}(热切+持久化) ·
        POST /api/tts/preview {voice, text}(试听 WAV, 不进会话)。
   引擎每次合成都实时读 tts.voice → 直播中切换, 下一句话就换嗓子, Vidu 端口型照跟不断线。
   注: 拆分时修复了原版重复 id —— 抽屉里的刷新按钮改名 btnVoiceRefreshDrawer 并真正绑定。 */
import { $, api, toast } from "./core.js";

let vpAudio = null;
export async function loadVoices(){
  const box = $("voiceList"); if (!box) return;
  box.textContent = "加载中…";
  try{
    const d = await api("/api/tts/voices");
    box.replaceChildren();
    if (!(d.voices||[]).length){ box.textContent = "没扫到音色（检查 voices 目录配置）"; return; }
    for (const v of (d.voices||[])){
      const row = document.createElement("div");
      row.className = "vrow" + (v.name === d.current ? " on" : "");
      const nm = document.createElement("span"); nm.className = "vname";
      nm.textContent = (v.name === d.current ? "✓ " : "") + v.name;
      const lb = document.createElement("span"); lb.className = "vlabel";
      lb.textContent = (v.label && v.label !== v.name) ? v.label : (v.kind || "");
      const pv = document.createElement("button"); pv.className = "vprev"; pv.textContent = "▶ 试听";
      pv.addEventListener("click", async e=>{
        e.stopPropagation();
        if (pv.disabled) return;
        pv.disabled = true; pv.textContent = "合成中…";
        try{
          const r = await fetch("/api/tts/preview", {method:"POST", headers:{"Content-Type":"application/json"},
            body: JSON.stringify({voice: v.name,
              text: ($("s_prevtxt") && $("s_prevtxt").value.trim()) || "你好呀，这是我的声音。"})});
          if (!r.ok) throw new Error(r.status + " " + r.statusText);
          const blob = await r.blob();
          if (vpAudio) vpAudio.pause();
          vpAudio = new Audio(URL.createObjectURL(blob));
          await vpAudio.play();
        }catch(err){ toast("试听失败: " + (err.message||err), true); }
        pv.disabled = false; pv.textContent = "▶ 试听";
      });
      row.append(nm, lb, pv);
      row.addEventListener("click", async ()=>{
        if (row.classList.contains("on")){ toast("已经是当前音色啦"); return; }
        try{
          await api("/api/tts/voice", {method:"POST", body: JSON.stringify({name: v.name})});
          toast("音色已切换: " + v.name + "（下句话生效）");
          loadVoices();
        }catch(err){ toast("切换失败: " + (err.message||err), true); }
      });
      box.appendChild(row);
    }
  }catch(e){ box.textContent = "加载失败: " + (e.message||e); }
}

/* 设置抽屉「声音」分区: 下拉选音色(与面板同源) */
export async function refreshVoices(){
  try{
    const d = await api("/api/tts/voices");
    const sel = $("s_voice");
    sel.innerHTML = "";
    for (const v of d.voices){
      const o = document.createElement("option");
      o.value = v.name;
      o.textContent = v.label + (v.kind === "design" ? "（设计）" : v.kind === "clone" ? "（克隆）" : "");
      if (v.name === d.current) o.selected = true;
      sel.appendChild(o);
    }
  }catch(e){ toast("音色列表失败: " + (e.message||e), true); }
}

export function initVoice(){
  $("voicePill").addEventListener("click", ()=>{
    const p = $("vpanel"); p.classList.toggle("open");
    if (p.classList.contains("open")){ $("songs").classList.remove("open"); $("cmds").classList.remove("open"); loadVoices(); }
  });
  $("btnVoiceX").addEventListener("click", ()=>$("vpanel").classList.remove("open"));
  // 面板「🔄 刷新列表」: 原版两颗同 id 按钮的监听都落在面板这颗上(热切面板 + 抽屉下拉都刷), 保持该行为
  $("btnVoiceRefresh").addEventListener("click", loadVoices);
  $("btnVoiceRefresh").addEventListener("click", refreshVoices);
  // 抽屉「刷新」(拆分后有了独立 id, 原版从未被绑定 → 顺手修复)
  $("btnVoiceRefreshDrawer") && $("btnVoiceRefreshDrawer").addEventListener("click", refreshVoices);
  $("s_voice").addEventListener("change", async ()=>{
    try{
      await api("/api/tts/voice", {method:"POST", body:JSON.stringify({name:$("s_voice").value})});
      toast("音色已切 → " + $("s_voice").value + "（下次开口生效）");
    }catch(e){ toast("切换失败: " + (e.message||e), true); }
  });
  $("btnPreview").addEventListener("click", async ()=>{
    const btn = $("btnPreview");
    btn.disabled = true; btn.textContent = "合成中…";
    try{
      const r = await fetch("/api/tts/preview", {method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({text:$("s_prevtxt").value, voice:$("s_voice").value})});
      if (!r.ok){ const j = await r.json().catch(()=>({})); throw new Error(j.detail || r.status); }
      const blob = await r.blob();
      new Audio(URL.createObjectURL(blob)).play();
    }catch(e){ toast("试听失败: " + (e.message||e), true); }
    finally{ btn.disabled = false; btn.textContent = "▶ 试听"; }
  });
  // 试听文案被手改后, 人设切换不再自动覆盖它(personas.js 只覆盖 data-auto="1" 的)
  $("s_prevtxt") && $("s_prevtxt").addEventListener("input", (e)=>{ delete e.target.dataset.auto; });
}
