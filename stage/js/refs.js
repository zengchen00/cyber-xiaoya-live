/* ══ 🖼 参考图面板(2026-10-17 接入 type=11 prompt_operation) ══
   partial: partials/panel-refs.html · CSS: css/refs.css + panel-common.css
   换装 / 拿起指定商品 / 换背景。服务端**成功没有回执**(数秒内画面自己变), 失败才回 type=14;
   实测铁律: ①换装不传 kind ②图里不能有人脸 ③切换前先还原并等 16s ④本地 127.0.0.1 的图服务端取不到。
   API: GET /api/prompt → {mounted[], last, ack} · POST /api/prompt {op_type: switch|remove, images[]}
   本机路径/短链由桥端读盘上传(见 bridge.py /api/prompt 与 /api/refs)。 */
import { $, api, toast, state } from "./core.js";

const REF = { name:"", dataUrl:"", uri:"" };
async function refSync(){
  if (!state.liveId){ $("refState").textContent = "当前：未连线"; return; }
  try{
    const st = await api("/api/prompt");
    const m = st.mounted || [];
    const k = st.last && st.last.images && st.last.images[0] ? (st.last.images[0].kind || "") : "";
    const ackTxt = st.ack ? (st.ack.success ? " · 回执 ✅ 已生效" : " · 回执 ❌ 失败") : "";
    $("refState").textContent = m.length
      ? `当前：已挂 ${m.join(" / ")}${k ? "（" + k + "）" : "（换装/自动识别）"}${ackTxt}`
      : `当前：无${ackTxt}`;
  }catch(e){ /* 桥未起/旧版本: 静默 */ }
}
function refPickShow(thumb, hint){
  const box = $("refThumb"); box.replaceChildren();
  if (thumb){ const img = document.createElement("img"); img.src = thumb; box.appendChild(img); }
  const d = document.createElement("div"); d.className = "hint"; d.textContent = hint; box.appendChild(d);
}
function refUriNow(){ return ($("refUri").value || "").trim() || REF.uri || REF.dataUrl; }
function refDefaultText(kind){
  if (kind === "object") return "让数字人手持这件物品";
  if (kind === "background") return "把背景换成参考图里的场景";
  return "给数字人换上这件衣服";
}
async function refApply(kind, label){
  if (!state.liveId){ toast("先连线再用参考图", true); return; }
  const uri = refUriNow();
  if (!uri){ toast("先选一张参考图（或粘贴短链）", true); return; }
  const userText = ($("refText").value || "").trim() || refDefaultText(kind);
  try{
    // 铁律③: 已有参考图挂着 → 先 remove 再等 16 秒, 否则新的 garment/background 常静默不生效
    const st = await api("/api/prompt");
    if (((st.mounted || []).length) > 0){
      $("refState").textContent = "当前：还原旧参考图…";
      await api("/api/prompt", {method:"POST", body:JSON.stringify({op_type:"remove", images:[]})});
      toast("已还原旧参考图 · 等 16 秒再挂新图…");
      for (let s = 16; s > 0; s--){
        $("refState").textContent = `当前：等待 ${s}s 后切换…`;
        await new Promise(r => setTimeout(r, 1000));
      }
    }
    const item = { image_uri: uri, image_id: "ref-" + Date.now().toString(36), user_text: userText };
    if (kind) item.kind = kind;                      // 换装故意不传 kind(实测更稳)
    const t0 = Date.now() / 1000;
    $("refState").textContent = "当前：已发送「" + label + "」· 等回执…";
    await api("/api/prompt", {method:"POST", body:JSON.stringify({op_type:"switch", images:[item]})});
    toast(`已发送「${label}」· 等 Vidu 回执…`);
    // 服务端会回 type=12 ack(2026-10-17 实锤) → 轮询确认到底成没成, 不用靠猜画面
    for (const ms of [2500, 3000, 4000, 5000]){
      await new Promise(r => setTimeout(r, ms));
      let st2 = null;
      try{ st2 = await api("/api/prompt"); }catch(e){ st2 = null; }
      const a = st2 && st2.ack;
      if (a && a.at >= t0 - 1){
        if (a.success) toast(`✅ 「${label}」已生效（服务端回执）`);
        else toast(`❌ Vidu 拒绝了这个参考图（回执 success=false）：常见原因是地址取不到 / 没先还原旧图 / 图里有人脸`, true);
        refSync();
        return;
      }
    }
    refSync();
  }catch(e){
    toast("参考图失败: " + (e.message||e), true);
    $("refState").textContent = "当前：失败（" + (e.message||e) + "）";
  }
}
export function initRefs(){
  $("btnRefs").addEventListener("click", ()=>{
    const p = $("refs"), willOpen = !p.classList.contains("open");
    p.classList.toggle("open", willOpen);
    if (willOpen){
      $("cmds").classList.remove("open"); $("songs").classList.remove("open"); $("vpanel").classList.remove("open");
      refSync();
    }
  });
  $("btnRefsX").addEventListener("click", ()=> $("refs").classList.remove("open"));
  $("btnRefPick").addEventListener("click", ()=> $("refFile").click());
  $("refFile").addEventListener("change", e=>{
    const f = (e.target.files || [])[0]; if (!f) return;
    if (!/^image\//.test(f.type || "")){ toast("只支持图片", true); return; }
    if (f.size > 12 * 1024 * 1024){ toast("图片太大（>12MB）", true); return; }
    const rd = new FileReader();
    rd.onload = ()=>{
      REF.name = f.name; REF.dataUrl = String(rd.result || ""); REF.uri = "";
      $("refName").textContent = f.name;
      $("refUri").value = "";
      refPickShow(REF.dataUrl, `已选：${f.name}（${(f.size/1024).toFixed(0)} KB）→ 点下面任一按钮应用`);
    };
    rd.readAsDataURL(f);
  });
  $("refUri").addEventListener("input", ()=>{
    const box = $("refUri");
    // Explorer「复制路径」会带引号("C:\...\扇子.jpg") → 自动剥掉; 本机路径由桥端直接读盘上传成短链
    const v = (box.value || "").trim().replace(/^["']+|["']+$/g, "").trim();
    if (v !== box.value.trim()) box.value = v;
    if (v){
      REF.uri = v; REF.dataUrl = ""; REF.name = "";
      const isPath = /^[A-Za-z]:[\\/]/.test(v) || v.startsWith("\\\\");
      $("refName").textContent = isPath ? "本机路径（会自动上传成短链）" : "用链接";
    }
  });
  $("btnRefObj").addEventListener("click", ()=> refApply("object", "拿起商品"));
  $("btnRefDress").addEventListener("click", ()=> refApply("", "换上衣服"));
  $("btnRefBg").addEventListener("click", ()=> refApply("background", "换背景"));
  $("btnRefClear").addEventListener("click", async ()=>{
    try{ await api("/api/prompt", {method:"POST", body:JSON.stringify({op_type:"remove", images:[]})});
         toast("已还原参考图"); refSync(); }
    catch(e){ toast("还原失败: " + (e.message||e), true); }
  });
}
