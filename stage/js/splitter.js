/* ══ 布局: 视频区 / 右栏 可拖动调宽(2026-10-20 用户要求) ══
   partial: index.html 骨架里的 #splitter + topbar.html 的 #btnSplitFold · CSS: css/layout.css
   拖动中间的分隔条改右栏宽度（240px ~ 屏宽 75%）；双击复位 420px；
   顶栏「⤢ 全屏视频」一键折叠右栏；宽度存 localStorage。
   只改一个 CSS 变量 --rightW，视频区 flex:1 自动吃剩余宽度 → 两者铺满整屏。
   纯前端, 无 API。?right=N 可覆盖记忆宽度(调试)。 */
import { $, toast } from "./core.js";
import { capRender } from "./caption.js";

export function initSplitter(){
  const main = $("main"), sp = $("splitter"), panel = $("rightPanel");
  if (!main || !sp || !panel) return;
  const DEF = 420, MIN = 240;
  let folded = false, lastW = DEF, dragging = false;
  const maxW = () => Math.min(window.innerWidth * 0.75, window.innerWidth - 320);
  function apply(w){
    const v = Math.max(MIN, Math.min(maxW(), Math.round(w || DEF)));
    main.style.setProperty("--rightW", v + "px");
    main.dataset.rightw = String(v);        // 调试可见: DOM 里能直接读到实际生效的宽度
    return v;
  }
  function curW(){
    return parseInt(getComputedStyle(main).getPropertyValue("--rightW"), 10) || DEF;
  }
  function save(w){ try{ localStorage.setItem("s2s.stage.rightW", String(w)); }catch(e){} }
  function rerender(){ try{ capRender(); }catch(e){} }
  (function load(){
    try{
      const q = new URLSearchParams(location.search).get("right");
      if (q){ const w = parseInt(q, 10); if (w >= MIN){ apply(w); return; } }
      const v = parseInt(localStorage.getItem("s2s.stage.rightW") || "", 10);
      if (v >= MIN) { apply(v); return; }
    }catch(e){}
    apply(DEF);
  })();
  sp.addEventListener("pointerdown", e => {
    dragging = true;
    try{ sp.setPointerCapture(e.pointerId); }catch(_){}
    main.classList.add("dragging"); e.preventDefault();
  });
  sp.addEventListener("pointermove", e => { if (dragging) apply(window.innerWidth - e.clientX - 16); });
  sp.addEventListener("pointerup", e => {
    if (!dragging) return;
    dragging = false; main.classList.remove("dragging");
    try{ sp.releasePointerCapture(e.pointerId); }catch(_){}
    save(curW()); rerender();
  });
  sp.addEventListener("dblclick", () => { const w = apply(DEF); save(w); rerender(); toast("右栏宽度已复位 " + w + "px"); });
  window.addEventListener("resize", () => apply(curW()));
  const fb = $("btnSplitFold");
  if (fb) fb.addEventListener("click", () => {
    if (!folded){
      folded = true; lastW = curW();
      main.style.setProperty("--rightW", "0px");
      sp.style.display = "none";
      fb.textContent = "⤡ 展开右栏"; fb.classList.add("on");
    } else {
      folded = false; sp.style.display = "";
      apply(lastW);
      fb.textContent = "⤢ 全屏视频"; fb.classList.remove("on");
    }
    rerender();
  });
  setTimeout(rerender, 300);
}
