/* ══ 唯一入口: 注入 HTML partials → 按序初始化各功能模块 → 启动轮询 ══
   页面结构: index.html 只有骨架; 各区块在 partials/, 样式在 css/, 功能在本目录各模块。
   模块依赖(全部显式 import, 无全局变量):
     core(地基) ← caption ← transcript ← live/poll
     chat ← cmds/koubo/random · cmd-data ← cmds/choreo · dm-auto ← cmds
     drawer ← settings/* + voice + action-libs + songs
   功能/按钮/API 对照总表: stage/README.md */
import { $, toast } from "./core.js";
import { initCaption } from "./caption.js";
import { initLive, loadAvatarStill } from "./live.js";
import { initCmdFx } from "./cmd-fx.js";
import { initStats } from "./stats.js";
import { initChat } from "./chat.js";
import { initSongs, refreshFiles } from "./songs.js";
import { initRandom } from "./random.js";
import { initCmds } from "./cmds.js";
import { initDmAuto } from "./dm-auto.js";
import { initChoreo } from "./choreo.js";
import { initRefs } from "./refs.js";
import { initVoice, refreshVoices } from "./voice.js";
import { initKoubo } from "./koubo.js";
import { initDrawer, loadSettings } from "./drawer.js";
import { initSplitter } from "./splitter.js";
import { initPatrons } from "./settings/patrons.js";
import { initPersonas } from "./settings/personas.js";
import { initAvatars } from "./settings/avatars.js";
import { initViduKeys } from "./settings/vidu-keys.js";
import { initActionLibs } from "./settings/action-libs.js";
import { startPolling } from "./poll.js";

/* data-include 注入: 占位元素被替换成 partial 的内容(可多根节点);
   partial 里还能嵌套 data-include(如 cmds→choreo, drawer→12 个分区), 逐层展开。 */
async function loadIncludes(){
  for (;;){
    const nodes = [...document.querySelectorAll("[data-include]")];
    if (!nodes.length) return;
    await Promise.all(nodes.map(async n => {
      const url = n.getAttribute("data-include");
      const r = await fetch(url);
      if (!r.ok) throw new Error("页面片段加载失败: " + url + " (" + r.status + ")");
      const t = document.createElement("div");
      t.innerHTML = await r.text();
      n.replaceWith(...t.childNodes);
    }));
  }
}

async function boot(){
  await loadIncludes();
  /* 初始化顺序 = 原单文件脚本的执行顺序(依赖先行):
     先地基/渲染层, 再数据/功能, 最后抽屉与轮询。各 init 只做绑定+首载, 模块求值期不碰 DOM。 */
  initCaption();
  initLive();          // 连线/录播按钮 + loadRec
  initCmdFx();         // 特效开关 + rAF 循环 + ?fxdemo
  initStats();         // 📊 开关/拖动
  initChat();          // 底栏输入/打断
  initRandom();        // 🎲 参数记忆 + 顶栏徽章(要先于 cmds 的网格渲染)
  initCmds();          // 快捷指令网格 + 编辑模式 + 编排页签
  initDmAuto();        // 自动匹配/Top10/确认条 + 3s 轮询
  initChoreo();        // 编排按钮 + 2.5s 状态轮询
  initRefs();          // 参考图
  initVoice();         // 音色面板 + 抽屉声音区
  initSongs();         // 歌单
  initKoubo();         // 口播 + 2s 状态轮询
  initSplitter();      // 布局拖宽/折叠
  initDrawer();        // 设置抽屉按钮/Esc
  initPatrons(); initPersonas(); initAvatars(); initViduKeys(); initActionLibs();
  loadAvatarStill();   // 未连线底图
  loadSettings();      // 读设置(含画面字幕层配置 → applyCapCfg)
  refreshVoices();
  refreshFiles();
  startPolling();      // /api/live/status 1.2s 轮询(页面主动脉)
}

boot().catch(e => {
  console.error("[stage boot]", e);
  try { toast("页面启动失败: " + (e.message || e), true); } catch(_) {}
});
