/* ══ ⚙ 设置抽屉总控: 读取/保存全部设置 + 抽屉开关 + Esc ══
   partial: partials/drawer.html(12 个分区 partial) · CSS: css/drawer.css
   API: GET /api/settings(脱敏读取) · POST /api/settings(深合并写 config.json) ·
        POST /api/llm/reset(清对话记忆) · GET /api/credits(积分余额)。
   各分区的专属逻辑在各自模块: voice.js(声音) · settings/patrons.js(会员) ·
   settings/personas.js(人设) · settings/action-libs.js(动作库) · settings/avatars.js(资产) ·
   settings/vidu-keys.js(Key)。本模块负责: 会话/LLM/RTC/字幕层/弹幕/其他 的读写与总保存。
   生效时机: 画面字幕层即时(纯前端渲染); 音色即时; 其余下次连线生效。 */
import { $, api, toast } from "./core.js";
import { capCfg, applyCapCfg, SHADOW_STEPS } from "./caption.js";
import { loadPersonas } from "./settings/personas.js";
import { loadPatrons } from "./settings/patrons.js";
import { refreshVoices } from "./voice.js";
import { refreshLibs } from "./settings/action-libs.js";
import { refreshFiles } from "./songs.js";

export async function loadSettings(){
  try{
    const s = await api("/api/settings");
    $("s_model").value = s.model || "vidu-s2";
    $("s_rtcmode").value = (s.rtc||{}).mode || "managed";
    $("s_mprovider").value = (s.rtc||{}).managed_provider || "artc";
    $("s_cprovider").value = (s.rtc||{}).customer_provider || "artc";
    $("s_avatar_id").value = (s.avatar||{}).avatar_id || "";
    $("s_greeting").value = (s.session||{}).greeting || "";
    $("s_idle").value = (s.session||{}).idle_timeout_seconds ?? 300;
    $("s_maxdur").value = (s.session||{}).max_duration_seconds ?? 1800;
    $("s_chunk").value = (s.tts||{}).chunk_ms ?? 100;
    $("s_persent").checked = (s.session||{}).send_output_per_sentence !== false;
    $("s_llm_base").value = (s.llm||{}).base_url || "";
    $("s_llm_model").value = (s.llm||{}).model || "";
    $("s_llm_keyfile").value = (s.llm||{}).key_file || "";
    $("s_llm_temp").value = (s.llm||{}).temperature ?? 0.7;
    $("s_llm_maxtok").value = (s.llm||{}).max_tokens ?? 300;
    $("s_llm_sys").value = (s.llm||{}).system_prompt || "";
    $("s_dan_interval").value = Math.round(((s.danmaku||{}).read_interval_ms ?? 20000) / 1000);
    $("s_dan_vip_interval").value = Math.round(((s.danmaku||{}).vip_min_interval_ms ?? 5000) / 1000);
    { const st = s.stage || {};
      capCfg.on = st.cap_overlay !== false;
      capCfg.offsetPx = Number(st.cap_offset_px ?? 200);
      capCfg.lines = Math.max(1, Math.min(4, Number(st.cap_lines ?? 3)));
      capCfg.fontPx = Math.max(10, Number(st.cap_font_px ?? 17));
      capCfg.fadeSec = Math.max(3, Number(st.cap_fade_sec ?? 20));
      capCfg.showSys = st.cap_show_sys !== false;
      capCfg.maskIds = st.mask_ids !== false;
      capCfg.shadow = SHADOW_STEPS[st.shadow] ? st.shadow : "light";
      $("s_shadow").value = capCfg.shadow;
      $("s_cap_on").checked = capCfg.on;
      $("s_cap_off").value = capCfg.offsetPx;
      $("s_cap_lines").value = capCfg.lines;
      $("s_cap_font").value = capCfg.fontPx;
      $("s_cap_fade").value = capCfg.fadeSec;
      $("s_cap_sys").checked = capCfg.showSys;
      $("s_cap_mask").checked = capCfg.maskIds;
      applyCapCfg();
    }
    // 动作库(2026-10-11: 勾选框之前是装饰性的——既不读也不存配置, 永远显示未勾选)
    { const act = s.action || {};
      $("s_act_en").checked = act.enabled === true;
      if (act.library_id != null && act.library_id !== "") $("s_act_lib").value = String(act.library_id);
    }
    $("s_artc_id").value = (s.rtc||{}).artc?.app_id || "";
    $("s_artc_key").placeholder = (s.rtc||{}).artc?.app_key_set ? "已配置（要改才填）" : "未配置";
    $("s_artc_shape").value = (s.rtc||{}).artc?.token_shape || "authinfo";
    $("s_trtc_id").value = (s.rtc||{}).trtc?.sdk_app_id || "";
    $("s_trtc_key").placeholder = (s.rtc||{}).trtc?.secret_key_set ? "已配置（要改才填）" : "未配置";
  }catch(e){ toast("读取设置失败: " + (e.message||e), true); }
  loadPersonas();
  loadPatrons();
}

async function saveSettings(){
  const patch = {
    model: $("s_model").value,
    avatar: {avatar_id: $("s_avatar_id").value.trim() || null},
    action: {enabled: $("s_act_en").checked,
             library_id: $("s_act_lib").value || "0"},
    danmaku: {read_interval_ms: Math.max(3, Math.round(+$("s_dan_interval").value || 20)) * 1000,
              vip_min_interval_ms: Math.max(1, Math.round(+$("s_dan_vip_interval").value || 5)) * 1000},
    stage: {cap_overlay: $("s_cap_on").checked,
            cap_offset_px: Math.max(0, Math.round(+$("s_cap_off").value || 200)),
            cap_lines: Math.max(1, Math.min(4, Math.round(+$("s_cap_lines").value || 3))),
            cap_font_px: Math.max(10, Math.round(+$("s_cap_font").value || 17)),
            cap_fade_sec: Math.max(3, Math.round(+$("s_cap_fade").value || 20)),
            cap_show_sys: $("s_cap_sys").checked,
            mask_ids: $("s_cap_mask").checked,
            shadow: $("s_shadow").value},
    rtc: {mode: $("s_rtcmode").value, managed_provider: $("s_mprovider").value,
          customer_provider: $("s_cprovider").value,
          artc: {app_id: $("s_artc_id").value.trim(), token_shape: $("s_artc_shape").value},
          trtc: {sdk_app_id: $("s_trtc_id").value.trim()}},
    llm: {base_url: $("s_llm_base").value.trim(), model: $("s_llm_model").value.trim(),
          key_file: $("s_llm_keyfile").value.trim(),
          temperature: Number($("s_llm_temp").value)||0.7,
          max_tokens: Number($("s_llm_maxtok").value)||300,
          /* 2026-10-30: 选了人设时不要把文本框内容写回 llm.system_prompt ——
             框里显示的是人设内容, 写进去会造成"人设文本 / 全局字段"两处漂移。
             改人设请用「💾 保存到当前人设」。 */
          ...($("s_llm_sys").dataset.ro === "1" ? {} : {system_prompt: $("s_llm_sys").value})},
    tts: {chunk_ms: Number($("s_chunk").value)||100},
    session: {greeting: $("s_greeting").value, idle_timeout_seconds: Number($("s_idle").value)||300,
              max_duration_seconds: Number($("s_maxdur").value)||1800,
              send_output_per_sentence: $("s_persent").checked},
  };
  if ($("s_artc_key").value.trim()) patch.rtc.artc.app_key = $("s_artc_key").value.trim();
  if ($("s_trtc_key").value.trim()) patch.rtc.trtc.secret_key = $("s_trtc_key").value.trim();
  // 空字段不覆盖
  if (!patch.avatar.avatar_id) delete patch.avatar.avatar_id;
  if (!patch.rtc.artc.app_id) delete patch.rtc.artc.app_id;
  if (!patch.rtc.trtc.sdk_app_id) delete patch.rtc.trtc.sdk_app_id;
  try{
    await api("/api/settings", {method:"POST", body:JSON.stringify(patch)});
    // 画面内字幕层是纯前端渲染 → 保存后立刻用新值重画, 不用刷新(其余设置下次连线生效)
    capCfg.on = patch.stage.cap_overlay;
    capCfg.offsetPx = patch.stage.cap_offset_px;
    capCfg.lines = patch.stage.cap_lines;
    capCfg.fontPx = patch.stage.cap_font_px;
    capCfg.fadeSec = patch.stage.cap_fade_sec;
    capCfg.showSys = patch.stage.cap_show_sys;
    capCfg.maskIds = patch.stage.mask_ids;
    capCfg.shadow = patch.stage.shadow;
    applyCapCfg();
    toast("设置已保存（画面字幕层即时生效，其余下次连线生效）");
    $("drawer").classList.remove("open");
  }catch(e){ toast("保存失败: " + (e.message||e), true); }
}

export function initDrawer(){
  $("btnDrawer").addEventListener("click", ()=>{ $("drawer").classList.add("open"); loadSettings(); refreshVoices(); refreshLibs(); refreshFiles(); });
  $("btnDrawerX").addEventListener("click", ()=>$("drawer").classList.remove("open"));
  $("btnSave").addEventListener("click", saveSettings);
  $("btnLlmReset").addEventListener("click", async ()=>{
    try{ await api("/api/llm/reset", {method:"POST"}); toast("对话记忆已清空"); }
    catch(e){ toast("失败: " + (e.message||e), true); }
  });
  $("btnCredits").addEventListener("click", async ()=>{
    try{
      const d = await api("/api/credits");
      const v = d.data ?? d.credits ?? d;
      $("creditsView").textContent = typeof v === "object" ? JSON.stringify(v).slice(0, 80) : String(v);
    }catch(e){ $("creditsView").textContent = "查询失败"; }
  });
  /* 形象图片(临时上传图): 读成 dataURL 直接写 settings.avatar.image_uri, 与平台资产互斥 */
  $("s_img").addEventListener("change", ()=>{
    const f = $("s_img").files[0];
    if (!f) return;
    if (f.size > 50*1024*1024) return toast("图片超过 50MB", true);
    const rd = new FileReader();
    rd.onload = async ()=>{
      try{
        await api("/api/settings", {method:"POST", body:JSON.stringify({avatar:{image_uri: rd.result, avatar_id: null}})});
        $("s_avatar_id").value = "";                     // 临时图与平台资产互斥, 同步清掉表单
        toast("形象图已保存，下次连线生效（平台资产选择已清除）");
      }catch(e){ toast("保存失败: " + (e.message||e), true); }
    };
    rd.readAsDataURL(f);
  });
  document.addEventListener("keydown", e=>{
    if (e.key === "Escape"){ $("drawer").classList.remove("open"); $("songs").classList.remove("open"); }
  });
}
