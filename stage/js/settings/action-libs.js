/* ══ 动作库管理(运行时动作匹配): 设置抽屉分区 ══
   partial: drawer/sect-actions.html
   API: GET/POST /api/actions/libs(列表/新建) · POST /api/actions/libs/{id}/actions(加动作)。
   动作库=待机动作库: 连线时带给 Vidu(config action.enabled + library_id), 她自然做小动作;
   也是弹幕 T0 本地匹配的词表来源(dm_router)。启用开关/选库走 drawer.js 的 btnSave。 */
import { $, api, toast } from "../core.js";

export async function refreshLibs(){
  try{
    const d = await api("/api/actions/libs");
    const sel = $("s_act_lib");
    const cur = sel.value;
    sel.innerHTML = '<option value="0">0 = 平台默认库</option>';
    for (const it of (d.items || [])){
      const o = document.createElement("option");
      o.value = String(it.id);
      o.textContent = `${it.name}（${it.action_count ?? "?"} 条）`;
      if (String(it.id) === cur) o.selected = true;
      sel.appendChild(o);
    }
  }catch(e){ /* 未填 key 或网络问题静默 */ }
}

export function initActionLibs(){
  $("btnActRefresh").addEventListener("click", refreshLibs);
  $("btnActNew").addEventListener("click", async ()=>{
    const name = $("s_act_libname").value.trim();
    if (!name) return toast("先填库名", true);
    try{ await api("/api/actions/libs", {method:"POST", body:JSON.stringify({name})});
      toast("库已创建"); $("s_act_libname").value = ""; refreshLibs(); }
    catch(e){ toast("创建失败: " + (e.message||e), true); }
  });
  $("btnActAdd").addEventListener("click", async ()=>{
    const lib = $("s_act_lib").value;
    const name = $("s_act_aname").value.trim();
    const desc = $("s_act_adesc").value.trim();
    if (lib === "0") return toast("先选一个自建库（平台默认库不可添加）", true);
    if (!name || desc.length < 5) return toast("动作名必填；描述至少 5 字", true);
    try{ await api(`/api/actions/libs/${lib}/actions`, {method:"POST", body:JSON.stringify({name, description:desc})});
      toast("动作已添加（服务端改写需数秒）");
      $("s_act_aname").value = ""; $("s_act_adesc").value = ""; }
    catch(e){ toast("添加失败: " + (e.message||e), true); }
  });
}
