/* ══ 歌词面板(音乐软件式滚动): 数字人左侧, 历史行上滚缩小渐隐, 当前行高亮 ══
   partial: video-area.html 里的 #lyricBox · CSS: css/caption.css
   数据: /api/live/status 的 caption_lines(歌词行数组) + caption_idx(当前行下标),
   由 poll.js 每 1.2s 调 renderLyrics(st)。只在唱歌(speaking)且有歌词时显示。 */
import { $ } from "./core.js";

export function renderLyrics(st){
  const lbox = $("lyricBox");
  const lns = st.caption_lines, cidx = st.caption_idx;
  if (st.speaking && lns && lns.length && cidx != null){
    const sig = lns.length + "|" + lns[0] + "|" + lns[lns.length - 1];
    if (lbox.dataset.sig !== sig){
      lbox.dataset.sig = sig;
      const inner = document.createElement("div"); inner.className = "lycInner";
      for (const t of lns){ const d = document.createElement("div"); d.className = "lyc"; d.textContent = t; inner.appendChild(d); }
      lbox.replaceChildren(inner);
    }
    lbox.style.display = "";
    const inner = lbox.firstChild;
    inner.style.transform = `translateY(${128 - cidx * 44}px)`;   // 当前行居中(行高44, 面板308)
    [...inner.children].forEach((el, k) => el.classList.toggle("on", k === cidx));
  } else { lbox.style.display = "none"; lbox.dataset.sig = ""; }
}
