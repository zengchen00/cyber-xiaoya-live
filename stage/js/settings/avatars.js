/* ══ 资产库(形象 · Vidu 平台): 设置抽屉分区 ══
   partial: drawer/sect-avatars.html
   API: GET /api/avatars(资产列表+当前选择) · POST /api/avatars/upload(multipart 传图建形象) ·
        POST /api/avatars/use {avatar_id}(启用, 下次连线生效) · POST /api/avatars/delete。
   资产 = 上传图片在 Vidu 平台注册的形象, 跨会话复用(图片建的资产平台 90 天后自动删)。 */
import { $, api, toast } from "../core.js";

async function loadAvatars(){
  const box = $("avList");
  box.innerHTML = '<div style="color:#61728c;font-size:12px">拉取中…</div>';
  box.style.display = "block";
  try{
    const d = await api("/api/avatars");
    d.items.sort((a, b)=> String(b.created_at||"").localeCompare(String(a.created_at||"")));   // 新建的排最前, 上传立刻看得见
    if (!d.items.length){
      box.innerHTML = '<div style="color:#61728c;font-size:12px">账号里还没有形象资产, 用「⬆ 传图建形象」传一张单人图。</div>';
      return;
    }
    box.innerHTML = "";
    if (d.current_image_uri && !d.current_avatar_id){
      const note = document.createElement("div");
      note.style.cssText = "font-size:11px;color:#8aa0c0;margin-bottom:2px";
      note.textContent = "当前用的是临时上传图（未入资产库）。点下面卡片的「启用」可切到平台形象。";
      box.appendChild(note);
    }
    box.style.display = "grid";
    box.style.gridTemplateColumns = "repeat(auto-fill, minmax(118px, 1fr))";
    box.style.gap = "10px";
    for (const it of d.items){
      const cur = it.id && it.id === d.current_avatar_id;
      const card = document.createElement("div");
      card.style.cssText = "border:1px solid " + (cur ? "var(--acc)" : "var(--line)") +
        "; border-radius:10px; overflow:hidden; display:flex; flex-direction:column; background:rgba(10,14,24,.45)";
      const img = document.createElement("img");
      img.src = it.image || ""; img.loading = "lazy"; img.alt = it.name;
      img.style.cssText = "width:100%; height:88px; object-fit:cover; display:block; background:#0b0f1a";
      const meta = document.createElement("div");
      meta.style.cssText = "padding:6px 8px 1px; font-size:11px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; " +
        (cur ? "color:var(--acc); font-weight:600" : "color:#dbe4f2");
      meta.textContent = (cur ? "● " : "") + it.name;
      meta.title = it.name;
      const st = document.createElement("div");
      st.style.cssText = "padding:0 8px; font-size:10px; color:#61728c";
      st.textContent = (it.status || "?") + (it.id ? " · …" + it.id.slice(-6) : "");
      const btns = document.createElement("div");
      btns.style.cssText = "display:flex; gap:5px; padding:6px 8px 8px";
      const bUse = document.createElement("button"); bUse.className = "ghost"; bUse.style.flex = "1";
      bUse.style.fontSize = "11px"; bUse.style.padding = "3px 0";
      bUse.textContent = "启用";
      bUse.onclick = async ()=>{
        try{ await api("/api/avatars/use", {method:"POST", body:JSON.stringify({avatar_id: it.id})});
             $("s_avatar_id").value = it.id;               // 同步抽屉表单, 防保存设置把选择覆盖回去
             toast("已启用「" + it.name + "」，下次连线生效"); loadAvatars(); }
        catch(e){ toast("启用失败: " + (e.message||e), true); }
      };
      const bDel = document.createElement("button"); bDel.className = "ghost";
      bDel.style.fontSize = "11px"; bDel.style.padding = "3px 7px";
      bDel.textContent = "🗑";
      bDel.onclick = async ()=>{
        if (!confirm(`从 Vidu 平台删除形象「${it.name}」? 不可恢复`)) return;
        try{ await api("/api/avatars/delete", {method:"POST", body:JSON.stringify({avatar_id: it.id})});
             toast("已删除"); loadAvatars(); }
        catch(e){ toast("删除失败: " + (e.message||e), true); }
      };
      btns.appendChild(bUse); btns.appendChild(bDel);
      card.appendChild(img); card.appendChild(meta); card.appendChild(st); card.appendChild(btns);
      box.appendChild(card);
    }
  }catch(e){ box.innerHTML = '<div style="color:#f87171;font-size:12px">' + (e.message||e) + '</div>'; }
}

export function initAvatars(){
  $("btnAvList").addEventListener("click", loadAvatars);
  $("btnAvUpload").addEventListener("click", ()=>$("avFile").click());
  $("avFile").addEventListener("change", async ()=>{
    const f = $("avFile").files[0];
    if (!f) return;
    if (f.size > 20*1024*1024) return toast("图片超过 20MB", true);
    toast("传图建形象中…（约几秒到几十秒）");
    const fd = new FormData(); fd.append("file", f);
    try{
      const res = await fetch("/api/avatars/upload", {method:"POST", body:fd});
      const d = await res.json();
      if (!res.ok) throw new Error(d.detail || res.status);
      toast(`形象「${d.name}」已建好，点「启用」使用`);
      loadAvatars();
    }catch(e){ toast("建形象失败: " + (e.message||e), true); }
    $("avFile").value = "";
  });
}
