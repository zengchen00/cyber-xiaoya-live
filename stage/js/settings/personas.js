/* ══ 🎭 人设库(2026-10-29): 多套并存 · personas/<id>.json ══
   partial: drawer/sect-persona.html(列表/应用/保存) + drawer/sect-llm.html(人设 system 文本框回填)
   API: GET /api/personas → {items, active, dir, prompt} ·
        POST /api/personas/select {id}(下一条回复生效, 对话记忆清空) ·
        POST /api/personas/save(整份人设 JSON)。
   2026-10-29 修: 「人设 system」文本框原来一直显示 config.llm.system_prompt(旧全局字段),
   于是选了小汐、框里却还是小雅的文字 → 看着像没切成功。这里用当前人设的 prompt 覆盖它。 */
import { $, api, toast } from "../core.js";

export async function loadPersonas(){
  const sel = $("s_persona"); if (!sel) return;
  try{
    const d = await api("/api/personas");
    const items = d.items || [];
    sel.innerHTML = items.length
      ? items.map(p => `<option value="${p.id}" ${p.id === d.active ? "selected" : ""}>${p.name}${p.tagline ? " · " + p.tagline : ""}</option>`).join("")
      : '<option value="">（personas/ 里还没有人设）</option>';
    const cur = items.find(p => p.id === d.active);
    const hint = $("personaHint");
    if (hint) hint.textContent = cur
      ? `当前：${cur.name}（${cur.chars} 字）· 目录 ${d.dir}`
      : `还没选人设 · 目录 ${d.dir || "personas/"}`;
    const ta = $("s_llm_sys"), sh = $("llmSysHint");
    if (cur && d.prompt){
      if (ta && document.activeElement !== ta) ta.value = d.prompt;
      if (ta) ta.dataset.ro = "1";        // 人设激活 → 框只读(要改请用上面的💾按钮)
      const pv = $("s_prevtxt");          // 试听文案也别写死人设名
      if (pv && pv.dataset.auto === "1") pv.value = `你好呀，我是${cur.name}，切换成这个声音说话，就是这样的感觉。`;
      if (sh) sh.textContent = `（= 当前人设「${cur.name}」· 改完点上面「💾 保存到当前人设」）`;
    }else if (sh){
      if (ta) delete ta.dataset.ro;
      sh.textContent = cur
        ? `（当前人设：${cur.name} · 这行文字是旧的全局备用字段，重启桥后这里会显示人设内容）`
        : "（未选人设 → 用这个全局字段）";
    }
  }catch(e){ toast("人设列表加载失败: " + (e.message || e), true); }
}

export function initPersonas(){
  $("btnPersonaReload") && $("btnPersonaReload").addEventListener("click", ()=>loadPersonas());
  $("btnPersonaApply") && $("btnPersonaApply").addEventListener("click", async ()=>{
    const sel = $("s_persona"); if (!sel || !sel.value) return;
    try{
      const r = await api("/api/personas/select", {method:"POST", body: JSON.stringify({id: sel.value})});
      toast(`已切到「${r.name}」（${r.chars} 字）· 下一条回复生效`);
      await loadPersonas();
    }catch(e){ toast("切换失败: " + (e.message || e), true); }
  });
  $("btnPersonaSave") && $("btnPersonaSave").addEventListener("click", async ()=>{
    const sel = $("s_persona"), ta = $("s_llm_sys");
    const pid = sel && sel.value;
    const txt = ta ? ta.value.trim() : "";
    if (!pid){ toast("先选一个人设", true); return; }
    if (!txt){ toast("文本框是空的，没东西可存", true); return; }
    try{
      const d = await api("/api/personas");
      const cur = (d.items || []).find(p => p.id === pid) || {};
      const r = await api("/api/personas/save", {method:"POST", body: JSON.stringify({
        id: pid, name: cur.name || pid, tagline: cur.tagline || "",
        voice: cur.voice || "", avatar_note: cur.avatar_note || "", system_prompt: txt,
      })});
      toast(`已保存到「${r.persona.name}」（${r.persona.chars} 字）· 下一条回复生效`);
      await loadPersonas();
    }catch(e){ toast("保存失败: " + (e.message || e), true); }
  });
}
