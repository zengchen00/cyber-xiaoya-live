/* ══ Vidu API Key 切换(额度用完换号): 设置抽屉分区 ══
   partial: drawer/sect-vidu-keys.html
   API: GET /api/vidu/keys → {active(尾8位), active_masked, keys[]} ·
        POST /api/vidu/keys {action: activate|delete|add, name/key, activate}。
   切换后**下一次连线**生效(进行中的会话不受影响); key 只存本机 config.json, 页面永远只见尾 8 位。 */
import { $, api, toast } from "../core.js";

async function loadKeys(){
  try{
    const d = await api("/api/vidu/keys");
    $("viduKeyNow").textContent = d.active ? `${d.active_masked}（…${d.active}）` : "未配置";
    const sel = $("s_vidu_keys");
    sel.innerHTML = "";
    for (const k of d.keys){
      const o = document.createElement("option");
      o.value = k; o.textContent = "…" + k + (k === d.active ? "（当前）" : "");
      sel.appendChild(o);
    }
    if (!d.keys.length) sel.innerHTML = '<option value="">（空）</option>';
  }catch(e){ toast("key 列表拉取失败: " + (e.message||e), true); }
}

export function initViduKeys(){
  $("btnKeyList").addEventListener("click", loadKeys);
  $("btnKeyUse").addEventListener("click", async ()=>{
    const name = $("s_vidu_keys").value;
    if (!name) return toast("先选一个备用 key", true);
    try{ await api("/api/vidu/keys", {method:"POST", body:JSON.stringify({action:"activate", name})});
         toast("已切换 key，下次连线生效"); loadKeys(); }
    catch(e){ toast("切换失败: " + (e.message||e), true); }
  });
  $("btnKeyDel").addEventListener("click", async ()=>{
    const name = $("s_vidu_keys").value;
    if (!name) return toast("先选一个备用 key", true);
    if (!confirm("从备用列表删除 …" + name + " ?")) return;
    try{ await api("/api/vidu/keys", {method:"POST", body:JSON.stringify({action:"delete", name})});
         toast("已删除"); loadKeys(); }
    catch(e){ toast("删除失败: " + (e.message||e), true); }
  });
  $("btnKeyAddUse").addEventListener("click", async ()=>{
    const key = $("s_vidu_new").value.trim();
    if (!key) return toast("先粘贴新 key", true);
    try{ await api("/api/vidu/keys", {method:"POST", body:JSON.stringify({action:"add", key, activate:true})});
         $("s_vidu_new").value = ""; toast("新 key 已启用，下次连线生效"); loadKeys(); }
    catch(e){ toast("失败: " + (e.message||e), true); }
  });
  $("btnKeyAdd").addEventListener("click", async ()=>{
    const key = $("s_vidu_new").value.trim();
    if (!key) return toast("先粘贴新 key", true);
    try{ await api("/api/vidu/keys", {method:"POST", body:JSON.stringify({action:"add", key, activate:false})});
         $("s_vidu_new").value = ""; toast("已存入备用列表"); loadKeys(); }
    catch(e){ toast("失败: " + (e.message||e), true); }
  });
  loadKeys();
}
