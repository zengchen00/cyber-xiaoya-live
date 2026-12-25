/* ══ ⭐ 专属会员(进场自动欢迎): 设置抽屉分区 ══
   partial: drawer/sect-patrons.html
   API: GET /api/patrons(名单, 存 data/patrons.json) · POST /api/patrons/save ·
        POST /api/patron/welcome {nick}(测试欢迎词; 实战由朗读器在名单内昵称进场时调 /api/patron/join)。 */
import { $, api, toast } from "../core.js";

let PATRONS = [];

export async function loadPatrons(){
  const box = $("ptList"); if (!box) return;
  try{
    const d = await api("/api/patrons");
    PATRONS = d.items || [];
    box.replaceChildren();
    if (!PATRONS.length){
      const s0 = document.createElement("span");
      s0.style.cssText = "color:var(--dim);font-size:12px";
      s0.textContent = "还没有会员 —— 上面填昵称点「＋ 添加」。";
      box.appendChild(s0); return;
    }
    for (const it of PATRONS){
      const c = document.createElement("span");
      c.className = "chip";
      c.style.cssText = "display:inline-flex;align-items:center;gap:4px;font-size:12px";
      c.textContent = "⭐ " + it.nick + (it.alias ? "（" + it.alias + "）" : "");
      const x = document.createElement("button");
      x.className = "chipdel"; x.type = "button"; x.textContent = "×"; x.title = "从名单移除";
      x.addEventListener("click", (ev)=>{
        ev.stopPropagation();
        PATRONS = PATRONS.filter(v => v.nick !== it.nick);
        savePatrons();
      });
      c.appendChild(x);
      box.appendChild(c);
    }
  }catch(e){ box.textContent = "名单加载失败: " + (e.message || e); }
}

async function savePatrons(){
  try{
    const r = await api("/api/patrons/save", {method:"POST", body: JSON.stringify({items: PATRONS})});
    toast(`会员名单已保存（${r.count} 人）`);
    await loadPatrons();
  }catch(e){ toast("保存失败: " + (e.message || e), true); }
}

export function initPatrons(){
  $("btnPtAdd") && $("btnPtAdd").addEventListener("click", async ()=>{
    const nick = ($("ptNick").value || "").trim();
    const alias = ($("ptAlias").value || "").trim();
    const note = ($("ptNote").value || "").trim();
    if (!nick) return toast("先填昵称", true);
    if (PATRONS.some(x => x.nick === nick)) return toast("这个昵称已在名单里", true);
    PATRONS.push({nick, alias, note});
    $("ptNick").value = ""; $("ptAlias").value = ""; $("ptNote").value = "";
    await savePatrons();
  });
  $("btnPtTest") && $("btnPtTest").addEventListener("click", async ()=>{
    const nick = ($("ptNick").value || "").trim() || (PATRONS[0] && PATRONS[0].nick) || "";
    if (!nick) return toast("先填或选一个昵称", true);
    try{ const r = await api("/api/patron/welcome", {method:"POST", body: JSON.stringify({nick})});
         toast("欢迎词: " + (r.line || "(已跳过)")); }
    catch(e){ toast("测试失败: " + (e.message || e), true); }
  });
}
