# 舞台页（组件版 S2）前端说明

> 本文档对应拆分后的 `stage/` 目录：`index.html` 只留骨架，样式在 `css/`（16 个），
> 结构片段在 `partials/`（23 个，含抽屉 12 个分区），功能在 `js/`（26 个 ES 模块）。
> 后端是 `src/bridge.py`（FastAPI 装配，默认 `127.0.0.1:8795`，见 `src/main.py:1`）；
> 路由在 `src/api/`，引擎在 `src/engine/`（按领域拆分，规范见 `docs/CODE_STYLE.md`）。
> 文中 `js/xxx.js:NN` 指前端函数起始行；`src/xxx.py:NN` 为旧单文件布局的行号
> （2026-12-25 后端拆分后不再精确，请按函数名定位）。
> 旧单文件版备份在 `stage/index.html.bak`（3683 行），差异见第 7 章。

---

## 1. 总览

### 1.1 文件树（每个文件一句话职责）

```
stage/
├── index.html                  骨架: data-include 占位 + 16 个 CSS link + 唯一入口 main.js
├── index.html.bak              旧单文件版备份(仅存档, 不参与运行)
├── css/
│   ├── base.css                颜色变量/重置/按钮/状态药丸 pill/输入框/toast
│   ├── layout.css              顶栏 #top / 主区 #main / 分隔条 #splitter / 右栏 / 底栏输入区
│   ├── video.css               视频容器覆盖元素: 底图/连线遮罩/录播按钮/声音提示/会话日志条
│   ├── transcript.css          右栏「字幕/事件」流: 我(右)/她(左)/系统(中)/RTC 小字
│   ├── caption.css             画面内歌词面板(左) + 字幕层(居中偏下), 推流可见
│   ├── cmd-fx.css              动作指令滚动特效(画面中间偏右) + 演示图例
│   ├── stats.css               📊 本场统计条三块卡片 + 数字补间动效(原内联样式收进此处)
│   ├── panel-common.css        右侧滑入面板公共骨架(⚠ 新面板必须加进选择器组)
│   ├── songs.css               🎵 点播歌单: 歌曲网格/专辑分组折叠/播放中绿色高亮
│   ├── cmds.css                🕹 快捷指令: chip 网格/编辑模式/🎲 随机表演/自动匹配行
│   ├── choreo.css              🎬 固定编排子页签(原内联样式收进此处)
│   ├── refs.css                🖼 参考图面板: 缩略图区 + 提示
│   ├── voice.css               🎙 音色热切: 顶栏 pill + 面板音色行
│   ├── koubo.css               📝 口播工作台: 分段卡片/take 下拉/连播高亮
│   ├── drawer.css              ⚙ 设置抽屉: .sect 分区骨架, z-index 比面板低
│   └── confirm-bar.css         弹幕指令确认条: 右下角固定悬浮
├── partials/
│   ├── topbar.html             顶栏: 状态 pill×5 + 特效/统计开关 + 全屏/设置/挂断
│   ├── video-area.html         视频区: video/底图/统计条/歌词/字幕层/遮罩/日志条/特效/声音提示
│   ├── right-panel.html        右栏本体: 「字幕/事件」流 #trList
│   ├── bottombar.html          底栏: 聊天输入/直发输入/打断 + 四个面板入口按钮
│   ├── panel-voice.html        🎙 音色热切面板 #vpanel
│   ├── panel-songs.html        🎵 点播歌单面板 #songs
│   ├── panel-cmds.html         🕹 快捷指令面板 #cmds(内嵌 data-include 引入编排)
│   ├── panel-choreo.html       🎬 固定编排 #choreo(静态嵌套在 #cmds 内)
│   ├── panel-koubo.html        📝 口播工作台面板 #koubo
│   ├── panel-refs.html         🖼 参考图面板 #refs
│   ├── drawer.html             ⚙ 设置抽屉 #drawer(嵌套引入 12 个分区)
│   └── drawer/
│       ├── sect-session.html   会话: 模型/RTC 模式/形象/开场白/超时
│       ├── sect-voice.html     声音: 音色预设/试听/喂流帧长/按句输出
│       ├── sect-patrons.html   ⭐ 专属会员名单(进场自动欢迎)
│       ├── sect-persona.html   🎭 人设库(多套并存)
│       ├── sect-llm.html       LLM(OpenAI 兼容) + 人设 system 文本框
│       ├── sect-rtc.html       自备 RTC 凭证(customer 模式)
│       ├── sect-actions.html   动作库: 启用/选库/建库/加动作
│       ├── sect-avatars.html   资产库(Vidu 平台形象)
│       ├── sect-vidu-keys.html Vidu API Key 切换(额度用完换号)
│       ├── sect-caption.html   画面内字幕层(推流可见) + 隐私打码 + 阴影
│       ├── sect-danmaku.html   弹幕主播模式: 播报间隔/VIP 间隔
│       └── sect-misc.html      其他: 积分余额查询 + 总保存按钮
└── js/
    ├── main.js                 唯一入口: loadIncludes 注入 partials → 按序 init → startPolling
    ├── core.js                 地基: $/api/toast/loadScript/state + 全局错误兜底
    ├── poll.js                 /api/live/status 1.2s 轮询总调度(页面主动脉), 只做分发
    ├── live.js                 连线/挂断/RTC 入会/自动录播/未连线底图/计时/resetUi
    ├── chat.js                 底栏: 聊天(经 LLM)/直发(不经 LLM)/打断; chip  busy/闪烁复用
    ├── transcript.js           右栏字幕流 trAdd + 视频底部会话日志条 sessAdd
    ├── caption.js              画面内字幕层 capPush/capRender + 隐私打码 maskId + 阴影配置
    ├── lyrics.js               歌词面板(音乐软件式滚动, 当前行高亮居中)
    ├── cmd-fx.js               动作指令特效: rAF 逐帧插值 + 命中礼花 + ?fxdemo 演示
    ├── stats.js                📊 统计条: 数字补间/开关/拖动位置记忆
    ├── songs.js                🎵 点播歌单: 列表/上传/导入/删除/播放/停止演唱
    ├── cmd-data.js             快捷指令数据层: 出厂分组 CMD_GROUPS + localStorage 自定义
    ├── cmds.js                 🕹 快捷指令面板: chip 渲染/编辑模式/全库懒加载/编排页签
    ├── random.js               🎲 随机表演: 加权抽取/间隔/顶栏徽章(纯前端)
    ├── dm-auto.js              弹幕自动匹配开关/模式 + ⭐Top10 + 确认条(3s 轮询)
    ├── choreo.js               🎬 固定编排: 组管理/挑选/试跑/开始/停止(2.5s 状态轮询)
    ├── refs.js                 🖼 参考图: 选图/短链/换装/商品/背景/还原 + 回执轮询
    ├── voice.js                🎙 音色: 热切面板 + 抽屉声音分区(下拉/试听/刷新)
    ├── koubo.js                📝 口播工作台 + 快捷指令面板里的「口播动作」折叠区(2s 轮询)
    ├── drawer.js               ⚙ 抽屉总控: loadSettings/saveSettings + 开关/Esc
    ├── splitter.js             布局: 分隔条拖宽/双击复位/全屏折叠(纯前端)
    └── settings/
        ├── patrons.js          会员名单增删/测试欢迎
        ├── personas.js         人设列表/应用/保存 + LLM 文本框回填
        ├── avatars.js          资产卡片: 拉取/传图建形象/启用/删除
        ├── vidu-keys.js        Key 列表/启用/删除/新增
        └── action-libs.js      动作库下拉刷新/新建库/加动作
```

### 1.2 启动流程（`js/main.js`）

1. `loadIncludes()`（main.js:33）：循环查找所有 `[data-include]` 占位元素，`fetch` 对应
   partial 文本后 **用 partial 的子节点替换占位元素**（可多根节点）。partial 里还能嵌套
   `data-include`（panel-cmds → panel-choreo；drawer → 12 个分区），外层 `for(;;)` 逐层展开，
   直到页面不再有占位。任何片段加载失败直接 throw → boot 捕获并 toast「页面启动失败」。
2. `boot()`（main.js:48）按 **原单文件脚本的执行顺序** 依次初始化（依赖先行，各 init 只做
   绑定 + 首载，模块求值期不碰 DOM）：
   `initCaption → initLive → initCmdFx → initStats → initChat → initRandom → initCmds →
   initDmAuto → initChoreo → initRefs → initVoice → initSongs → initKoubo → initSplitter →
   initDrawer → initPatrons/initPersonas/initAvatars/initViduKeys/initActionLibs →
   loadAvatarStill → loadSettings → refreshVoices → refreshFiles → startPolling`。
   注意 `initRandom` 必须先于 `initCmds`（🎲 参数要先从 localStorage 读入，网格渲染时回填）。
3. `startPolling()`（poll.js:73）：立即 poll 一次，然后 `setInterval(poll, 1200)`。

各模块自带的独立定时器：dm-auto 3s（dm-auto.js:89）、choreo 2.5s（仅编排页签可见时，
choreo.js:193）、koubo 2s（面板开着或连播中，koubo.js:183）、live 计时 0.5s（live.js:226）、
cmd-fx 的 rAF 逐帧循环（cmd-fx.js:268）。

### 1.3 模块依赖（文字图，全部显式 import，无全局变量）

```
core($/api/toast/state/loadScript)
 ├─ caption ── transcript ── live / poll
 │                └──────── chat / random / koubo(trAdd)
 ├─ lyrics ← poll          ├─ cmd-fx ← poll
 ├─ stats  ← poll          ├─ songs  ← poll(syncSongState) / drawer(refreshFiles)
 ├─ chat ← cmds / koubo / random(sendCmdText/markChipBusy/flashChip)
 ├─ cmd-data ← cmds / choreo / (random 经 cmds 渲染池子)
 ├─ dm-auto(renderTop) ← cmds · choreo(loadChoreo) ← cmds
 ├─ random(RND) ← cmds / choreo(启动编排前先停 🎲)
 ├─ voice(refreshVoices) ← drawer / main
 └─ drawer ← settings/{patrons,personas,avatars,vidu-keys,action-libs}
             drawer 还 import caption(capCfg/applyCapCfg)、songs(refreshFiles)
splitter → caption(capRender)   main → 以上全部
```

### 1.4 结构约定（重要）

- **面板 partial 直接挂在 `#rightPanel` 下**（index.html:36-44）。面板 CSS 是
  `position:absolute; inset:0`（panel-common.css:7），只覆盖右栏的字幕/事件区，
  **视频区零位移** —— 直播推流截取的就是视频区，任何布局抖动都会进直播画面。
- **`#choreo` 静态嵌套在 `#cmds` 内**：panel-cmds.html:47 用 `data-include` 引入
  panel-choreo.html，天然就是快捷指令的子页签；`cmdsShowTab()`（cmds.js:162）只切换
  display，不再需要旧版的运行时 `appendChild` 搬运。
- **新增一个滑入面板要改三处**：
  1. `index.html`：在 `#rightPanel` 里加 `<div data-include="/stage/partials/panel-xxx.html">` 占位；
  2. `css/panel-common.css`：把 `#xxx` 加进三组选择器（基础骨架 :7、`.open` :11、`.shead` :12；
     如需工具条样式再加 `.sbar` :14）。**漏了这步面板会按视口定位盖住数字人**
     （参考图面板第一版踩过，见 panel-common.css:3 注释）；
  3. `js/main.js`：import 新模块的 init 并在 boot 里按依赖顺序调用。
  另按需在其它面板的开关回调里补互斥关闭（现有互斥关系见 3.4/3.5 各节）。

---

## 2. 页面布局

| 区块 | partial | CSS | JS | 说明 |
|---|---|---|---|---|
| 顶栏 `#top` | topbar.html | layout.css + base.css(pill) | live/voice/random/cmd-fx/stats/splitter/drawer | 状态药丸 + 开关 + 全屏/设置/挂断 |
| 视频区 `#videoWrap` | video-area.html | video.css 等 | live/stats/lyrics/caption/cmd-fx/transcript | 直播截取区域，左侧贴屏幕左缘（layout.css:11-17） |
| 分隔条 `#splitter` | index.html:35 | layout.css:23-31 | splitter.js | 拖动调右栏宽，双击复位 420px |
| 右栏 `#rightPanel` | right-panel.html | layout.css:33 + transcript.css | transcript.js | 「字幕/事件」流，面板覆盖其上 |
| 底栏 `#bottom` | bottombar.html | layout.css:39-48 | chat.js + 各面板入口 | 聊天/直发/打断 + 🎵🕹🖼📝 入口 |
| 滑入面板 ×5 | panel-{voice,songs,cmds,koubo,refs}.html | panel-common.css + 各自 css | 各自 js | absolute inset:0 只盖右栏；transform 滑入 |
| 设置抽屉 `#drawer` | drawer.html + drawer/×12 | drawer.css | drawer.js + settings/* | 同构但 z-index:50（比面板低） |
| 确认条 `#confirmBar` | index.html:49 | confirm-bar.css | dm-auto.js | fixed 右下角，z-index:90 |
| toast `#toasts` | index.html:50 | base.css:32 | core.js:20 | fixed 顶部居中，z-index:99 |

**视频区覆盖层 z-index 一览**（都在 `#videoWrap` 内，推流可见）：

| z-index | 元素 | 用途 |
|---|---|---|
| （底层） | `#avatarStill` / `#video` | 未连线底图（live.js:18）/ 数字人视频 |
| 5 | `#mask` | 连线遮罩：钉在容器底部的渐变提示条 + 开始连线/录播按钮（video.css:8） |
| 6 | `#soundHint` | 浏览器拦截自动播放时的「点击画面开启声音」全屏提示（video.css:34） |
| 6 | `#sessLog` | 会话日志条：sys 事件镜像，左对齐贴底，最多 6 条（video.css:40） |
| 30 | `#statsBar` | 📊 统计条，歌词上方，可拖动（stats.css:4） |
| 45 | `#lyricBox` | 歌词面板，数字人左侧，308px 高（caption.css:7） |
| 45 | `#cmdFx` | 动作指令滚动特效，中间偏右（cmd-fx.css:4） |
| 46 | `#capOverlay` | 画面内字幕层，居中、Y 在歌词下方（caption.css:26） |
| 46 | `#fxLegend` | 仅 `?fxdemo=1` 时注入的演示图例（cmd-fx.js:232） |

右栏之上：面板 z-index:60（口播 70）→ 抽屉 50 → 确认条 90 → toast 99。

---

## 3. 逐功能详解

> 表格列：控件 | 行为 | 前端函数@文件 | 调用的 API | 后端处理@文件:行 | 生效时机/备注。
> 「—」表示纯前端、不调 API。动态生成的控件（歌单卡片/chip/确认条/资产卡片/口播分段按钮）
> 一并列出。

### 3.1 连线与录播（live.js · video-area.html + topbar.html · video.css）

流程：点「开始连线」→ `POST /api/live/start`（桥建 Vidu 组件会话 + WS `conn_init`，
engine.py:302）→ 返回 `{live_id, model, mode, rtc}` → 前端按 `rtc.provider` 入会：
artc 用 head 常驻的阿里 SDK（index.html:8），trtc 按需 `loadScript`（live.js:174），
agora 暂不支持（live.js:112）。**viewer 只订阅不推流**；上行音频走桥的 WS，不经 RTC。
入会成功 → 隐藏遮罩/底图、启动计时。ARTC `joinChannel` 失败自动重试一次（live.js:150，
F5 重连时旧频道成员未掉线的兜底）。会话结束由 poll 发现 → `resetUi()`（live.js:230）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 生效时机/备注 |
|---|---|---|---|---|---|
| `#btnGo` 开始连线 | 建会话 + RTC 入会 | `start` live.js:88 | POST /api/live/start `{}` | bridge.py:397 → engine.start engine.py:302 | 遮罩文案实时显示创建/入会进度；失败可再点 |
| `#btnStop` 挂断(顶栏) | 挂断本场 | initLive live.js:248 | POST /api/live/stop | bridge.py:424 → engine.stop engine.py:693 | 连线后才显示；结束详情由 poll 渲染 |
| `#btnRec` ⏺ 自动录播 | 开/关服务端录播 | `toggleRec` live.js:53 | POST /api/record `{enabled}` | bridge.py:444 | 写 config `rtc.managed_recording`，**下次建会话生效**；开=红底白点呼吸光环 |
| （同上，首载） | 读开关状态 | `loadRec` live.js:50 | GET /api/record | bridge.py:435 | 旧桥无此接口时静默 |
| `#btnRecFetch` ↻ 拉取录播 | 手动再拉一次 | `fetchRec` live.js:62 | POST /api/record/fetch `{}` | bridge.py:457 → engine.fetch_recording engine.py:707 | 自动等待超时/漏抓时用；不传 live_id 取最近一场 |
| `#video` / `#soundHint` | 点击尝试出声 | `tryPlay` live.js:199 | — | — | play() 成功隐藏声音提示，失败显示 |
| `#timerPill` | 本场计时 m:ss | `startTimers` live.js:220 | — | — | 入会后每 0.5s 刷新文本；partial 默认 display:none，当前代码无置显示分支（与旧版一致） |
| `#avatarStill` | 未连线底图 | `loadAvatarStill` live.js:18 | GET /api/avatars | bridge.py:1394 | 取当前资产原始图，临时图走 current_image_uri 兜底；连线即隐藏 |
| （录播进度提示） | 封盘/下载/完成/失败各 toast 一次 | `noteRecordState` live.js:72 | 经 poll 的 status.record | engine._fetch_recording engine.py:719 | state: waiting→downloading→done/error/empty；**不回写按钮开关**（本场是否在录 ≠ 下一场开关） |
| （顶栏 ⏺ 后缀） | 本场在录标记 | poll.js:44 | status.record.enabled && active | — | 只体现在 phasePill 文案 |

### 3.2 状态轮询 poll（poll.js —— 页面主动脉）

`GET /api/live/status?since=N` 每 1.2s 一次（poll.js:36,75）。`since` 是字幕游标
（`state.since`，core.js:17）：只取增量 `new_transcripts`；若 `transcripts_total < since`
说明桥重启过 → 游标归零（poll.js:57）。网络抖动静默忽略，下一轮再试。
一次轮询的分发去向见第 4 章对照表。会话结束（`!active && state.liveId`）时 trAdd 一条
「会话已结束(reason) · 计费 Ns · N 积分」并 `resetUi()`（poll.js:59-66）。

### 3.3 聊天 / 直发 / 打断（chat.js · bottombar.html · layout.css）

两条通道：**聊天**走 LLM→TTS→喂流（她开口回答）；**直发**是 type9 纯动作指令，
不经 LLM/TTS，她默默做动作。优先级：歌曲 > 打字聊天 > 弹幕（engine.py:959）。
`sendCmdText/markChipBusy/flashChip` 被 cmds/koubo/random 复用。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 生效时机/备注 |
|---|---|---|---|---|---|
| `#txt` + `#btnSend` 发送 | 打字聊天（Enter 同效） | `sendChat` chat.js:46 | POST /api/chat `{content}` | bridge.py:496 → engine.chat engine.py:953 | 未连线提示「先连线再聊」；歌在播时排队等歌 |
| `#txtCmd` + `#btnCmdSend` 🎬 直发 | 直发 Vidu 做动作（Enter 同效） | `sendCmd` chat.js:57 | POST /api/cmd `{text,silent:false}` | bridge.py:509 → engine.cmd engine.py:1381 | sent→toast「已直发 ✓」；deferred→「唱歌中·已合并到最新一条」 |
| `#btnItt` 🔇 打断 | 打断当前播报(type7) | initChat chat.js:72 | POST /api/interrupt | bridge.py:464 → engine.interrupt engine.py:2031 | 唱歌/朗读/说话都能停 |

`/api/cmd` 返回 `{ok, deferred, gap_s?, queued?, merged?}`：动作最小间隔内（不同动作
`action_gap_s` 默认 2s / 同动作 8s / 唱歌中 6s，engine.py:1036-1061）点击会**按优先级排队**
（vip>manual>choreo>弹幕，engine.py:1169），`deferred=true` 表示已排队不是丢了。
手动路径不受弹幕冷却闸限制；`silent=true`（随机表演）不写字幕/不亮特效/不计 Top10。

### 3.4 快捷指令面板（cmds.js + cmd-data.js · panel-cmds.html · cmds.css）

底栏 `#btnCmds` 开面板（cmds.js:270，互斥关 songs/vpanel；koubo.js:142 还会顺手关口播）。
面板 = 页签行（动作/编排）+ 自动匹配行 + 编辑行 + 口播动作折叠区 + chip 网格。
chip 数据来自 `CMD_GROUPS`（cmd-data.js:10，5 组：吃喝/动作外表/拟人化/手势/拿出），
支持 `[短标签, 发送文本]` 形式 —— **显示名可以很短，发给 Vidu 的仍是库内动作原名**。
自定义只存本浏览器 localStorage `s2s.stage.cmdEdits`，不动源码、不改动作库。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 生效时机/备注 |
|---|---|---|---|---|---|
| `#btnCmds` 🕹 快捷指令(底栏) | 开/关面板 | initCmds cmds.js:270 | — | — | 打开时切回「动作」页签 |
| `#btnCmdsX` ✕ | 关面板 | cmds.js:276 | — | — | |
| `#tabCmds` / `#tabChoreo` | 动作/编排页签切换 | `cmdsShowTab` cmds.js:162 | 切编排时 GET /api/choreo | bridge.py:1016 | 编排页签隐藏 autoRow/编辑行/网格/口播动作区 |
| `#btnActStop` ⏹ 停止动作 | 清待发动作队列 | cmds.js:278 | POST /api/act/interrupt `{}` | bridge.py:481 → engine.act_interrupt engine.py:1472 | **只清队列+取消调度**，不停话（2026-10-29 起，engine.py:1478）；已在 Vidu 播的动作撤不回。按钮 title 里「type7 打断」是旧文案 |
| `#btnCmdClear` 🧹 清空 | 只清待发队列 | cmds.js:287 | POST /api/cmd/clear | bridge.py:469 → engine.clear_actions engine.py:1966 | toast 清掉 N 条 |
| `#vipBadge` ⭐ 贵宾徽章 | 显示本场贵宾数+首位昵称 | `renderVipBadge` poll.js:23 | status.vip | engine._vip_list engine.py:1162 | 送礼 >99 钻达标（阈值 engine.py:1132）；title 列全员明细 |
| chip（动态，`button.chip[data-cmd]`） | 点击=直发该动作 | `cmdEditWiring` cmds.js:175 | POST /api/cmd `{text}` | bridge.py:509 | 按下立刻 sending 态；sent→busy 呼吸 4s（markChipBusy chat.js:31）；deferred→琥珀 merged 闪 900ms |
| `#autoMatchChk` 自动匹配 | 弹幕→指令总开关 | initDmAuto dm-auto.js:79 | POST /api/dmcmd/toggle `{enabled}` | bridge.py:534 → dm_router.set_config dm_router.py:880 | 关=纯手点；写 config `danmaku_cmd` |
| `#autoModeSel` 模式 | confirm/auto 切换 | dm-auto.js:84 | POST /api/dmcmd/toggle `{mode}` | 同上 | confirm=T0 直发+T2 进确认条；auto=T2 也直发（dm_router.py:764-767） |
| `#btnCmdEdit` ✏️ 编辑 | 进/出编辑模式 | cmds.js:250 | — | — | 编辑中点 chip **不发送**（防直播误点）；提示文案 cmdSyncEditUI cmds.js:29 |
| `#btnCmdResetAll` ↺ 全部恢复 | 清空全部自定义 | cmds.js:266 | — | — | 恢复出厂顺序/显示 |
| `#btnCmdExport` ⇩ 导出 | 自定义 JSON 复制剪贴板 | cmds.js:251 | — | — | 失败回落 prompt 手动复制 |
| `#btnCmdImport` ⇧ 导入 | 粘贴 JSON 覆盖自定义 | cmds.js:256 | — | — | JSON.parse 失败 toast |
| `#cmdEditTip` | 保存反馈/模式提示 | `cmdFlashSaved` cmds.js:20 | — | — | 每次自动保存闪「已自动保存 ✓ 自定义 N 组…」2.2s |
| 编辑态 `↺ 恢复本组`（动态） | 单组恢复出厂 | renderCmdGrid cmds.js:45 | — | — | cmdResetGroup cmd-data.js:182 |
| 编辑态 chip 角标 `×`（动态） | 隐藏该 chip | cmds.js:184 | — | — | 出厂项进「已隐藏」可恢复；新增/移入项彻底删（cmdRemove cmd-data.js:166） |
| 编辑态 `＋ 新建`（动态） | prompt 输入新动作 | cmds.js:178 | — | — | 原样发 Vidu，追加到组尾（cmdAddNew cmd-data.js:200） |
| 编辑态「已隐藏」灰 chip（动态） | 点一下恢复 | cmds.js:176 | — | — | cmdRestore cmd-data.js:178 |
| 编辑态双击 chip | 改显示短名（≤6 字） | cmds.js:197 | — | — | 只改显示，发送内容不变（cmdSetLabel cmd-data.js:127） |
| 编辑态拖拽 chip | 组内排序/跨组移动 | cmds.js:209-242 | — | — | 落点在目标 chip 左/右半决定插前/插后；跨组=源组隐藏+目标组 added（cmdMoveTo cmd-data.js:184） |
| `📚 全库动作` 组标题（动态） | 展开/收起 + 懒加载 | cmds.js:125 | GET /api/actions/libs → GET /api/actions/libs/{id}/actions | bridge.py:1180 / 1212 | 取动作最多的自建库；**每次展开都重拉**（新入库动作免刷新）；chip 点击走网格同一 handler |
| `⭐ 常用 Top10` chips（动态） | 近 1 天高频动作，点击直发 | `renderTop` dm-auto.js:24 | GET /api/dmcmd/state（3s 轮询） | bridge.py:540 → dm_router.state dm_router.py:936 | 计数在桥端：手点/直发/确认条汇于 /api/cmd（bridge.py:523）+ 自动触发 do_fire（dm_router.py:606）；按天分桶落盘 tools/dm-stats.json，1 天滚动；位于面板**最底部** |
| `#rndBtn` 🎲 随机表演（动态，拟人化组标题行） | 按间隔加权随机直发 | RND.start/stop random.js:46/57 | POST /api/cmd `{text,silent:true}` | bridge.py:509 | 池子=本组当前顺序（顺序即优先级）；运行态**不持久化**，刷新即停；未连线/失败自动停 |
| `#rndEvery`（动态下拉） | 间隔 6/8/10/15/20/30/45/60s | cmds.js:70 | — | — | 存 s2s.stage.rndEvery；运行中改间隔立即重排 |
| `#rndBias`（动态下拉） | 权重：越前越常出(1/rank)/中等(1/√rank)/均等 | cmds.js:74 | — | — | 存 s2s.stage.rndBias；上一条绝不连做（random.js:28） |
| `#rndBadge`（顶栏徽章） | 运行指示，点一下停止 | random.js:79/86 | — | — | 显示间隔+倒计时 |
| `#kbCmdWrap`/`#kbCmdHead` 🎬 口播动作 | 折叠区展开/收起 | koubo.js:168 | — | — | 默认收起；状态存 s2s.stage.kbCmdOpen；见 3.9 |

**弹幕自动匹配后端漏斗**（dm_router.py，供理解确认条来源）：采集器 `POST /api/danmaku`
（bridge.py:764，页面不调用）→ `enqueue` 进最近 8 条缓冲（dm_router.py:893）→ worker 每
`read_interval_s`（默认 4s）全扫：黑名单/红线整句先挡 → 复合指令（「先…然后…」）直通 →
道具玩具包装（「拿出AK47」→「拿出玩具AK47」）→ T0 本地词表匹配（零 token）→ 预筛 →
每拍最多 1 条花 T2（独立 LLM 编译器，槽位白名单+红线，dm_router.py:701）。
自动触发受全局冷却 `cooldown_s`（默认 4s）+ 同动作递增窗口（12/60/180s）限制；
**手动/确认/贵宾/编排源豁免**（dm_router.py:87）。T2 结果 confirm 模式进确认条。

**确认条 `#confirmBar`**（dm-auto.js:42，fixed 右下角）：每条显示 昵称：弹幕原文（×N 同求）
+ 两个动态按钮：

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `🎬 直发「动作」`（动态 .ok） | 批准并直发 | renderConfirmBar dm-auto.js:65 | POST /api/dmcmd/confirm `{id}` | bridge.py:550 → dm_router.confirm dm_router.py:818 | 信任计数+1；同一指令确认 ≥2 次后自动直发不再问（dm_router.py:782） |
| `忽略`（动态 .no） | 丢弃该建议 | dm-auto.js:69 | POST /api/dmcmd/dismiss `{id}` | bridge.py:558 → dm_router.dismiss dm_router.py:829 | |
| 来源小字 `.csrc` | 「编译器建议」(T2) | dm-auto.js:64 | — | — | 待确认项 180s 过期、最多 6 条；防刷屏四道闸：信任/刚做过 90s/同文本合并×N/新建议 6s 限速（dm_router.py:772-811） |

### 3.5 固定编排（choreo.js · panel-choreo.html · choreo.css）

多组动作随机轮播，走动作通道（`engine.cmd(source="choreo")`）不影响放歌；调度在桥侧
（engine `_choreo_loop`），**页面关了也在跑**。数据落盘 `data/choreo.json`。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 生效时机/备注 |
|---|---|---|---|---|---|
| `#chState` | 运行状态/组数步数 | loadChoreo choreo.js:28 | GET /api/choreo | bridge.py:1016 | 页签可见时每 2.5s 刷新 |
| `#chStart` ▶ 开始 | 先停 🎲 → 保存 → 启动轮播 | choreo.js:180 | POST /api/choreo/save + /start | bridge.py:1029 / 1041 | 未连线 409「先连线再开编排」；无动作组 400 |
| `#chStop` ⏹ 停止 | 停止轮播 | choreo.js:188 | POST /api/choreo/stop | bridge.py:1060 | toast 本场跑了 N 组 |
| `#chX` ✕ 收起 | 回动作页签 | cmds.js:294 | — | — | cmdsShowTab("act") |
| `#chStepGap` / `#chGroupGap` | 组内/组间间隔(s) | saveChoreo choreo.js:147 | 随 /save 提交 | bridge.py:1029 | 后端夹取 ≥0.5 / ≥1；改完要保存 |
| `#chOrder` | 组内随机/按顺序 | 同上 | 随 /save 提交 | 同上 | step_order=random/order |
| 组卡片 `▶ 试跑`（动态） | 单组跑一遍不进循环 | renderChoreo choreo.js:60 | POST /api/choreo/run_once `{group_id}` | bridge.py:1067 | 未连线 409；按 step_gap_s 逐条发 |
| 组卡片 `🗑`（动态） | 删组（confirm 确认） | choreo.js:65 | POST /api/choreo/save | bridge.py:1029 | 删后立即落盘 |
| `#chPickSrc` / `#chPickDst` | 挑选来源组 / 目标组 | chPickSources/Targets choreo.js:87/98 | — | — | 来源复用 CMD_GROUPS 出厂分组；目标含「新组（草稿）」 |
| `#chPickChips` 动作 chip（动态） | 点一下加入目标 | chPickAdd choreo.js:129 | 目标是已有组时 POST /api/choreo/save | bridge.py:1029 | 选草稿则追加到 #chSteps 文本框 |
| `#chName` + `#chSteps` + `#chAdd` ＋ 添加组 | 组名+每行一条动作建组 | choreo.js:165 | POST /api/choreo/save | bridge.py:1029 | 添加后**立即落盘**，不用再点保存 |
| `#chSave` 💾 保存 | 手动保存全部 | saveChoreo choreo.js:147 | POST /api/choreo/save | bridge.py:1029 | 运行时按保存后的内容走（引擎按 mtime 热读） |

### 3.6 点播歌单（songs.js · panel-songs.html · songs.css）

底栏 `#btnSongs` 开面板（songs.js:122，互斥关 vpanel/cmds）。列表 = `files_dir`（main，
可删）+ `song_dirs`/`song_files` 挂载（lib 分组，**只读**）。播放走 `POST /api/say/file`，
桥侧歌曲优先权最高：歌在播时聊天/弹幕都排队（engine.py:1902-1907）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 生效时机/备注 |
|---|---|---|---|---|---|
| `#btnSongs` 🎵 点播歌单(底栏) | 开/关面板 | initSongs songs.js:122 | 打开时 GET /api/tts/files | bridge.py:614 | 打开时回填 s2s_songPath 记忆路径 |
| `#btnSongsX` ✕ | 关面板 | songs.js:131 | — | — | Esc 也能关（drawer.js:159） |
| `#btnStopSong` ⏹ 停止演唱 | 打断当前播放 | songs.js:152 | POST /api/interrupt | bridge.py:464 | 演唱中红色高亮（syncSongState songs.js:113）；歌词/高亮随轮询复位 |
| `#btnPickFiles` 📂 选歌曲文件 | 触发隐藏 `#songFiles`(multiple) | songs.js:134 | POST /api/tts/upload (multipart files) | bridge.py:687 | 单文件 ≤200MB；上传后刷新列表 |
| `#btnPickDir` 🗂 选整个文件夹 | 触发隐藏 `#songDir`(webkitdirectory) | songs.js:135 | 同上 | 同上 | 文件夹内音频全部上传 |
| `#songLocalPath` + `#btnImportFolder` 📥 导入本机文件夹 | 服务端本机路径拷贝 | songs.js:138 | POST /api/tts/import-folder `{path}` | bridge.py:706 | 递归找音频平铺拷入；同名同大小跳过、同名不同大小加序号；路径存 s2s_songPath |
| `#btnSongRefresh` 🔄 | 刷新列表 | `refreshFiles` songs.js:15 | GET /api/tts/files | bridge.py:614 | dir 写进 songLocalPath 的 title |
| `#songFilter` 🔍 | 按歌名过滤 | renderSongs songs.js:27 | — | — | 搜索时强制展开所有分组 |
| `#songCount` | 总数显示 | renderSongs songs.js:31 | — | — | |
| 分组标题 `.songlib`（动态） | 点击折叠/展开该专辑 | renderSongs songs.js:53 | — | — | 折叠态存内存 songFold（不持久化）；显示 N 首 |
| 歌曲卡片 `.song`（动态） | 点击=播放 | `playSong` songs.js:76 | POST /api/say/file `{file_name,script:""}` | bridge.py:588 → engine.say_file engine.py:1857 | 未连线提示；点歌瞬间 capSuppress(true) 让位歌词；toast 时长 Ns |
| 卡片 `✎`（动态 .scr） | 带字幕文本播放 | songs.js:69 | POST /api/say/file `{file_name,script}` | 同上 | prompt 输入字幕；歌名同名 .txt 自动带上；有打轴缓存（lyrics-cache/*.lrc.json）时逐行歌词优先（engine.py:1876） |
| 卡片 `×`（动态 .del，仅 main） | 删除（confirm 确认） | `delSong` songs.js:89 | POST /api/tts/delete `{file_name}` | bridge.py:800 | 挂载歌单不给 ×（只读） |
| （播放中高亮） | 绿色 playing 镜像 | `syncSongState` songs.js:113 | status.speaking_text="[文件] xxx" | engine.py:1932 | poll 每轮调用；返回值决定画面字幕层是否让位 |

### 3.7 参考图（refs.js · panel-refs.html · refs.css）

会话内 type=11 `prompt_operation`：换装 / 拿起商品 / 换背景，**同一条会话、不额外计费**。
底栏 `#btnRefs` 开面板（refs.js:76，互斥关 cmds/songs/vpanel）。实测铁律：换装不传 kind、
图里不能有人脸、切换前先还原并等 16s（页面已自动做，refs.js:40-49）、127.0.0.1 的图平台
取不到（桥端直接 400，bridge.py:1334）。本机路径/dataURL 由桥端读盘上传成 ssupload 短链
（bridge.py:1302 `_prepare_uri`）。成功与否靠 type=12 回执（engine.py:571-580），前端发送后
按 2.5/3/4/5s 轮询 `/api/prompt` 的 ack 确认（refs.js:57-68）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 生效时机/备注 |
|---|---|---|---|---|---|
| `#btnRefs` 🖼 参考图(底栏) | 开/关面板 | initRefs refs.js:76 | 打开时 GET /api/prompt | bridge.py:1341 | refSync 显示已挂什么 |
| `#btnRefsX` ✕ | 关面板 | refs.js:84 | — | — | |
| `#btnRefPick` 📂 选参考图 | 触发隐藏 `#refFile` | refs.js:85 | — | — | 只收 image/*，≤12MB；FileReader 读成 dataURL 预览 |
| `#refUri` | 粘贴短链/公网地址/本机路径 | refs.js:99 | — | — | 自动剥 Explorer 复制路径的引号；本机路径提示「会自动上传成短链」 |
| `#refText` | user_text 描述 | refApply refs.js:37 | 随 /api/prompt 提交 | bridge.py:1347 | 空则按类型给默认文案（refs.js:28）；截 200 字 |
| `#btnRefObj` 📦 拿起这个商品 | kind=object | `refApply` refs.js:33 | GET /api/prompt → (已挂时 POST remove + 等 16s) → POST /api/prompt `{op_type:"switch",images:[{image_uri,image_id,user_text,kind}]}` | bridge.py:1347 → engine.prompt_op engine.py:1497 | 发送后轮询 ack；✅/❌ toast |
| `#btnRefDress` 👗 换上这身衣服 | **不传 kind**（实测更稳） | refs.js:111 | 同上 | 同上 | 图里不能有人脸 |
| `#btnRefBg` 🌆 换这个背景 | kind=background | refs.js:112 | 同上 | 同上 | |
| `#btnRefClear` ↩ 还原 | 清除全部参考图 | refs.js:113 | POST /api/prompt `{op_type:"remove",images:[]}` | bridge.py:1347 | |
| `#refState` / `#refName` / `#refThumb` | 状态/文件名/缩略图 | refSync refs.js:10 / refPickShow refs.js:22 | GET /api/prompt | bridge.py:1341 | 显示 mounted/kind/回执 ✅❌；等待切换时倒计时 |

### 3.8 音色热切（voice.js · panel-voice.html + drawer/sect-voice.html · voice.css）

TTS = 本机 OmniVoice。引擎每次合成都实时读 `tts.voice` → **直播中切换，下一句话就换嗓子**，
Vidu 端口型照跟不断线。顶栏 `#voicePill`（poll 每轮写当前音色名）点击开面板。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 生效时机/备注 |
|---|---|---|---|---|---|
| `#voicePill` 🎙(顶栏) | 开/关热切面板 | initVoice voice.js:72 | 打开时 GET /api/tts/voices | bridge.py:813 | 互斥关 songs/cmds；pill 文案由 poll.js:54-56 维护 |
| `#btnVoiceX` ✕ | 关面板 | voice.js:76 | — | — | |
| `#btnVoiceRefresh` 🔄 刷新列表(面板) | 刷面板列表 **+** 抽屉下拉 | voice.js:78-79 | GET /api/tts/voices ×2 | bridge.py:813 | 原版两颗同 id 按钮的监听都落在面板这颗上，拆分后保持该行为 |
| 音色行 `.vrow`（动态） | 点击=热切 | loadVoices voice.js:42 | POST /api/tts/voice `{name}` | bridge.py:827 | 持久化到 config；当前行 ✓ 高亮；toast「下句话生效」 |
| 行内 `▶ 试听`（动态 .vprev） | 合成试听 WAV | voice.js:25 | POST /api/tts/preview `{voice,text}` | bridge.py:841 | 返回 audio/wav，浏览器直接播，**不进会话**；text 取抽屉试听文本（空则默认句） |
| `#s_voice`（抽屉下拉） | 选音色即热切 | voice.js:82 | POST /api/tts/voice `{name}` | bridge.py:827 | 与面板同源；选项带（设计）/（克隆）标注 |
| `#btnVoiceRefreshDrawer` 刷新(抽屉) | 只刷抽屉下拉 | voice.js:81 | GET /api/tts/voices | bridge.py:813 | 拆分时改名并真正绑定（原版重复 id 从未被绑定，见第 7 章） |
| `#btnPreview` ▶ 试听(抽屉) | 按下拉音色+文本试听 | voice.js:88 | POST /api/tts/preview `{text,voice}` | bridge.py:841 | 合成中禁用按钮 |
| `#s_prevtxt` 试听文本 | 手改后不再被人设覆盖 | voice.js:102 | — | — | 输入即删 data-auto；personas.js:28 只覆盖 data-auto="1" 的 |
| `#s_chunk` 喂流帧长(ms) | 随总保存写 tts.chunk_ms | drawer.js:28/100 | POST /api/settings | bridge.py:860 | 下次连线生效 |
| `#s_persent` 输出按句 type10 | 随总保存写 session.send_output_per_sentence | drawer.js:29/103 | 同上 | 同上 | 下次连线生效 |

### 3.9 口播工作台（koubo.js · panel-koubo.html · koubo.css · 后端 src/koubo.py）

长文切分 → 分段 TTS → 顺序连播。状态落盘 `koubo/project.json`，音频在 `koubo/audio/`
（koubo.py:25-28；koubo.js 头注释里的 data/koubo.json 是旧说法）。底栏 `#btnKoubo` 开面板
（koubo.js:135，互斥关 cmds/songs/refs/vpanel；反向地，点 btnCmds/btnRefs/btnSongs/voicePill
也会收口播，koubo.js:142）。面板开着或连播中每 2s 拉状态（koubo.js:183）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 生效时机/备注 |
|---|---|---|---|---|---|
| `#btnKoubo` 📝 口播(底栏) | 开/关面板 | initKoubo koubo.js:135 | 打开时 GET /api/koubo/state | koubo.py:290 | |
| `#btnKouboX` ✕ | 关面板 | koubo.js:140 | — | — | |
| `#kbText` | 长文输入 | kbLoad koubo.js:28 | — | — | 聚焦时不被轮询覆盖 |
| `#kbMax` 每段字数 | 切分软目标(20~200) | kbSplit koubo.js:81 | 随 /split 提交 | koubo.py:298 | 标点优先，允许超 35%，英文/数字/百分比/URL 不切断（koubo.py:136） |
| `#kbSplit` 切分 | 重建分段 | koubo.js:143 | POST /api/koubo/split `{text,max_chars}` | koubo.py:298 | **重切会清空所有段的音频/动作**；toast N 段 |
| `#kbTtsAll` ⚡ 合成全部 | 批量补缺 | koubo.js:144 | POST /api/koubo/tts_all `{only_missing:true}` | koubo.py:389 | 后台任务，进度走 state.tts_job；运行中按钮禁用、再点 409 |
| `#kbActionsAll` 生成全部动作 | 逐段 LLM 生成动作描述 | koubo.js:151 | POST /api/koubo/actions_all | koubo.py:460 | 已有动作的段跳过；部分失败 toast 提示 |
| `#kbPlayAll` ▶ 连播 | 顺序连播 | `kbPlayAll` koubo.js:124 | POST /api/koubo/play_all `{gap}` | koubo.py:531 | 未连线 409；后台预解码下一段，切换无缝；当前段 playing 高亮 |
| `#kbGap` 间隔(s) | 段间间隔 0~5 | koubo.js:125 | 随 /play_all 提交 | 同上 | 0=无缝 |
| `#kbStop` ■ 停止 | 停连播+停批量合成+打断 | `kbStop` koubo.js:130 | POST /api/koubo/stop | koubo.py:597 | 置 stop 标记 + engine.interrupt |
| `#kbStatus` | N 段 · 连播中 · 合成中 x/y | kbRender koubo.js:38 | GET /api/koubo/state | koubo.py:290 | |
| 分段文本框 `.kbText`（动态） | 编辑该段文本 | kbRender koubo.js:49 | — | — | 配合「保存文本」提交 |
| 分段 `保存文本`（动态 data-act=save） | 保存并清该段音频/动作 | `kbSave` koubo.js:95 | POST /api/koubo/seg `{id,text}` | koubo.py:315 | 改文本后 takes/selected/action 全清（koubo.py:321-325） |
| 分段 `合成/再合成`（动态 data-act=tts） | 合成一个 take | `kbTts` koubo.js:89 | POST /api/koubo/tts `{id}` | koubo.py:375 | 可多次，生成 v1/v2…；新 take 自动选用 |
| take 下拉 `.kbTake`（动态） | 选用第 k 版 | `kbSelect` koubo.js:114 | POST /api/koubo/select `{id,take}` | koubo.py:435 | 显示 vN · 时长s |
| 分段 `生成动作`（动态 data-act=action） | LLM 为该段设计动作 | `kbAction` koubo.js:101 | POST /api/koubo/action `{id}` | koubo.py:446 | 20~40 字动作描述（koubo.py:230），显示在段底 🎬 行 |
| 分段 `播放`（动态 data-act=play） | 单段进会话开口 | `kbPlay` koubo.js:119 | POST /api/koubo/play `{id}` | koubo.py:500 | 走 engine.say_pcm（koubo.py:495），未连线 409 |
| 分段 `试听`（动态 data-act=audition） | 浏览器本地播 WAV | `kbAudition` koubo.js:106 | GET /api/koubo/audio/{name} | koubo.py:611 | **不进会话**；未合成提示「先合成」 |
| `#kbCmdHead` 🎬 口播动作(快捷指令面板内) | 展开/收起折叠区 | koubo.js:168 | — | — | 状态存 s2s.stage.kbCmdOpen；有动作的段才显示该区 |
| `#kbCmdChips` chips（动态） | 点击=直发该段动作描述 | koubo.js:173 | POST /api/cmd `{text}` | bridge.py:509 | 与快捷指令同通道（sendCmdText）；sending/busy/merged 态同款；title 显示原台词 |

### 3.10 设置抽屉（drawer.js + settings/* · drawer.html + drawer/×12 · drawer.css）

顶栏 `#btnDrawer` ⚙ 设置打开（drawer.js:129），同时 `loadSettings + refreshVoices +
refreshLibs + refreshFiles`。总保存 `#btnSave`（drawer.js:131 → saveSettings:72）把各分区
控件拼成 patch `POST /api/settings`（深合并写 config.json，bridge.py:860）。
**生效时机：画面字幕层即时（纯前端渲染，保存后立刻 applyCapCfg）；音色即时（独立接口）；
其余下次连线生效。** 空字段不覆盖（avatar_id/app_id 等，drawer.js:108-110）；
密钥只写不读（页面只见「已配置」占位符）。Esc 关抽屉+歌单（drawer.js:158）。

#### ① 会话（sect-session.html · drawer.js）

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#s_model` | vidu-s2/s1 | loadSettings drawer.js:20 / saveSettings:74 | GET/POST /api/settings | bridge.py:855/860 | 下次连线生效 |
| `#s_rtcmode` | managed 托管 / customer 自备 | drawer.js:21/88 | 同上 | 同上 | |
| `#s_mprovider` / `#s_cprovider` | 托管/自备 provider（artc/trtc） | drawer.js:22-23/88-89 | 同上 | 同上 | |
| `#s_avatar_id` | 平台形象资产 id | drawer.js:24/75 | 同上 | 同上 | 留空用 image_uri；资产「启用」会同步回填此框（avatars.js:52） |
| `#s_img` 形象图片 | 临时上传图（≤50MB） | drawer.js:144 | POST /api/settings `{avatar:{image_uri:dataURL,avatar_id:null}}` | bridge.py:860 | 读成 dataURL 直接保存；与平台资产**互斥**（清掉 avatar_id）；下次连线生效 |
| `#s_greeting` | 开场白 | drawer.js:25/101 | GET/POST /api/settings | 同上 | 连线就绪后她先说这句（engine.py:410） |
| `#s_idle` / `#s_maxdur` | 闲置挂断/单场上限(s) | drawer.js:26-27/101-102 | 同上 | 同上 | 看门狗执行（engine.py:640-645） |

#### ② 声音（sect-voice.html · voice.js）
控件见 3.8 表（s_voice / btnVoiceRefreshDrawer / btnPreview / s_prevtxt / s_chunk / s_persent）。

#### ③ ⭐ 专属会员（sect-patrons.html · settings/patrons.js）

名单存 `data/patrons.json`；实战由朗读器在名单内昵称进场时调 `/api/patron/join`（页面不调）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#ptNick` / `#ptAlias` / `#ptNote` | 昵称(精确)/称呼/备注 | initPatrons patrons.js:48 | — | — | |
| `#btnPtAdd` ＋ 添加 | 入名单并保存 | patrons.js:48 | POST /api/patrons/save `{items}` | bridge.py:928 | 重名拒绝；保存后重拉 |
| `#btnPtTest` 🔊 测试欢迎 | 强制播一句欢迎词 | patrons.js:58 | POST /api/patron/welcome `{nick}` | bridge.py:965 → engine.welcome_patron engine.py:1068 | 未连线 409；LLM 生成 ≤18 字含名字欢迎词，永不打断歌曲；toast 欢迎词 |
| 名单 chip `×`（动态） | 移除并保存 | loadPatrons patrons.js:26 | POST /api/patrons/save | bridge.py:928 | |
| `#ptList` | 名单展示 | loadPatrons patrons.js:9 | GET /api/patrons | bridge.py:913 | 开抽屉时加载 |

#### ④ 🎭 人设（sect-persona.html · settings/personas.js）

多套人设并存 `personas/<id>.json`（src/personas.py）；`config.llm.persona` 指向当前套，
LLM 优先用人设 prompt，没配才退回全局 `llm.system_prompt`（personas.py:7-9）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#s_persona` | 人设下拉 | loadPersonas personas.js:10 | GET /api/personas | bridge.py:1125 | 选项=名称·tagline；当前套 prompt 回填 LLM 文本框并置只读标记 |
| `#btnPersonaApply` 应用 | 切换人设 | personas.js:41 | POST /api/personas/select `{id}` | bridge.py:1140 | **下一条回复生效，对话记忆清空**（bridge.py:1149-1153） |
| `#btnPersonaReload` 刷新 | 重拉列表 | personas.js:40 | GET /api/personas | bridge.py:1125 | |
| `#btnPersonaSave` 💾 保存到当前人设 | 把 LLM 文本框写回人设文件 | personas.js:49 | GET /api/personas + POST /api/personas/save `{id,name,tagline,voice,avatar_note,system_prompt}` | bridge.py:1125/1157 | 保留原 name/voice 等元数据；空文本拒绝 |
| `#personaHint` | 当前人设/字数/目录 | personas.js:19 | — | — | |

#### ⑤ LLM（sect-llm.html · drawer.js + personas.js）

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#s_llm_base` / `#s_llm_model` / `#s_llm_keyfile` | OpenAI 兼容地址/模型/key 文件 | drawer.js:30-32/92-94 | GET/POST /api/settings | bridge.py:855/860 | keyfile 留空=环境变量 DASHSCOPE_API_KEY（或 llm.key_env） |
| `#s_llm_temp` / `#s_llm_maxtok` | temperature/max_tokens | drawer.js:33-34/94-95 | 同上 | 同上 | |
| `#s_llm_sys` 人设 system | 人设激活时显示当前人设 prompt（只读标记 data-ro） | personas.js:23-29 | — | — | **总保存时 data-ro="1" 不写回 llm.system_prompt**（drawer.js:99，防两处漂移）；改人设用④的 💾 |
| `#llmSysHint` | 文本框来源提示 | personas.js:29-34 | — | — | |
| `#btnLlmReset` 清空对话记忆 | 清 LLM 历史 | drawer.js:132 | POST /api/llm/reset | bridge.py:563 | 立即生效 |

#### ⑥ 自备 RTC 凭证（sect-rtc.html · drawer.js）

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#s_artc_id` / `#s_artc_key` | ARTC AppID/AppKey | drawer.js:62-63/90,105 | GET/POST /api/settings | bridge.py:855/860 | key 只写不读，占位符显示「已配置（要改才填）」；空值不覆盖 |
| `#s_artc_shape` | token 形态 | drawer.js:64/90 | 同上 | 同上 | authinfo_b64(HMAC Base64，新版默认)/concat_json(sha256+JSON 信封)/raw(裸 hex) |
| `#s_trtc_id` / `#s_trtc_key` | TRTC AppID/Key | drawer.js:65-66/91,106 | 同上 | 同上 | customer+trtc 时观看端 AppID 用 trtc.sdk_app_id（engine.py:391） |

#### ⑦ 动作库（sect-actions.html · settings/action-libs.js + drawer.js）

动作库 = **待机动作库**：连线时带给 Vidu（`action.enabled + library_id`），她自然做小动作；
也是弹幕 T0 本地匹配的词表来源（bridge.py:68 `_fetch_action_names`）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#s_act_en` 启用 | 随总保存写 action.enabled | drawer.js:59/76 | POST /api/settings | bridge.py:860 | 下次连线生效 |
| `#s_act_lib` | 选库（0=平台默认库） | refreshLibs action-libs.js:8 | GET /api/actions/libs | bridge.py:1180 | 选项带条数；随总保存写 library_id |
| `#btnActRefresh` 刷新 | 重拉库列表 | action-libs.js:25 | GET /api/actions/libs | bridge.py:1180 | |
| `#s_act_libname` + `#btnActNew` 创建 | 新建自建库 | action-libs.js:26 | POST /api/actions/libs `{name}` | bridge.py:1194 | 库名 1~50 字 |
| `#s_act_aname` / `#s_act_adesc` + `#btnActAdd` 添加 | 给选中自建库加动作 | action-libs.js:33 | POST /api/actions/libs/{id}/actions `{name,description}` | bridge.py:1226 | 平台默认库不可加；描述 ≥5 字；服务端改写需数秒 |

#### ⑧ 资产库（sect-avatars.html · settings/avatars.js）

资产 = 上传图片在 Vidu 平台注册的形象，跨会话复用（图片建的资产平台 90 天后自动删）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#btnAvList` 🔄 拉取账号资产 | 拉列表渲染卡片 | loadAvatars avatars.js:8 | GET /api/avatars | bridge.py:1394 | 新建的排最前；临时图在用时有提示行 |
| `#btnAvUpload` ⬆ 传图建形象 | 触发隐藏 `#avFile`（≤20MB） | avatars.js:74 | POST /api/avatars/upload (multipart file) | bridge.py:1415 | 三步上传拿短链→平台注册；建好后点「启用」 |
| 卡片 `启用`（动态） | 启用该资产 | avatars.js:50 | POST /api/avatars/use `{avatar_id}` | bridge.py:1443 | 与临时图互斥（清 image_uri）；同步回填 s_avatar_id；**下次连线生效** |
| 卡片 `🗑`（动态） | 平台删除（confirm，不可恢复） | avatars.js:59 | POST /api/avatars/delete `{avatar_id}` | bridge.py:1461 | |
| `#avList` 卡片 | 图/名称/状态/id 尾 6 位 | loadAvatars avatars.js:29 | — | — | ●=当前正在用 |

#### ⑨ Vidu API Key（sect-vidu-keys.html · settings/vidu-keys.js）

额度用完换号。key 只存本机 config.json，**页面永远只见尾 8 位**。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#viduKeyNow` | 当前生效 key（掩码+尾 8 位） | loadKeys vidu-keys.js:8 | GET /api/vidu/keys | bridge.py:1501 | 首次访问把当前 key 落进备用列表 |
| `#s_vidu_keys` + `#btnKeyList` 拉取 | 备用列表下拉 | vidu-keys.js:24 | GET /api/vidu/keys | bridge.py:1501 | |
| `#btnKeyUse` 启用选中 | 切换 key | vidu-keys.js:25 | POST /api/vidu/keys `{action:"activate",name}` | bridge.py:1519 | **下一次连线生效**；切到环境变量 key = 清 config 明文回落 env（bridge.py:1537） |
| `#btnKeyDel` 🗑 删除选中 | 从备用列表删 | vidu-keys.js:32 | POST /api/vidu/keys `{action:"delete",name}` | bridge.py:1519 | 当前生效的/env 里的 key 不能删（400） |
| `#s_vidu_new` + `#btnKeyAddUse` 存并启用 | 新增并立即启用 | vidu-keys.js:40 | POST /api/vidu/keys `{action:"add",key,activate:true}` | bridge.py:1519 | key 须 vda_ 开头且 ≥16 位 |
| `#btnKeyAdd` 仅存备用 | 新增不启用 | vidu-keys.js:47 | POST /api/vidu/keys `{action:"add",key,activate:false}` | bridge.py:1519 | |

#### ⑩ 画面内字幕层（sect-caption.html · drawer.js + caption.js）

配置存 config `stage` 段；**保存后即时生效**（纯前端渲染，drawer.js:113-122）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#s_cap_on` 显示 | 整层开关 | drawer.js:48/80 | GET/POST /api/settings | bridge.py:855/860 | capCfg.on → applyCapCfg（caption.js:72） |
| `#s_cap_off` 往下偏移(px) | 相对歌词层再往下 N px | drawer.js:49/81 | 同上 | 同上 | 默认 200，即 calc(50% + 200px)，水平居中 |
| `#s_cap_lines` 显示行数 | 1~4 行 | drawer.js:50/82 | 同上 | 同上 | 矮窗口自动减行（capMaxLines caption.js:80） |
| `#s_cap_font` 字号(px) | ≥10 | drawer.js:51/83 | 同上 | 同上 | |
| `#s_cap_fade` 静默淡出(秒) | ≥3 | drawer.js:52/84 | 同上 | 同上 | 无新字幕 N 秒后 opacity→0（caption.js:118） |
| `#s_cap_sys` 显示事件 | 随配置读写 cap_show_sys | drawer.js:53/85 | 同上 | 同上 | 当前渲染未消费该值：sys 事件一律走底部日志条（caption.js:103），此开关仅保存 |
| `#s_cap_mask` 隐私打码 | maskId 开关 | drawer.js:54/86 | 同上 | 同上 | 只作用于画面层+遮罩提示；右侧面板保留原始 ID |
| `#s_shadow` 阴影强度 | none/light/medium/strong | drawer.js:47/87 | 同上 | 同上 | 同时作用于歌词行与字幕层（applyShadow caption.js:65，CSS 变量 --lyr-sh/--cap-sh） |

#### ⑪ 弹幕主播模式（sect-danmaku.html · drawer.js）

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#s_dan_interval` 播报间隔(秒) | 写 danmaku.read_interval_ms | drawer.js:36/78 | GET/POST /api/settings | bridge.py:855/860 | 页面按秒显示、按毫秒保存（×1000，最小 3s）；引擎 1s TTL 热读（engine.py:2037），保存即生效 |
| `#s_dan_vip_interval` VIP 间隔(秒) | 写 danmaku.vip_min_interval_ms | drawer.js:37/79 | 同上 | 同上 | 送礼观众弹幕优先插队但守自己的间隔（默认 5s），仍不打断歌曲 |

节奏：每 N 秒挑**最新一条**弹幕 → 复读 → LLM 完整回答 → 说完才轮到下一条（中间被顶掉不积压）；
命中动作指令的弹幕不复读原话（bridge.py:783-791，answer_only 通道）。

#### ⑫ 其他（sect-misc.html · drawer.js）

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#btnCredits` 查询 | 查 Vidu 积分余额 | drawer.js:136 | GET /api/credits | bridge.py:1557 | 结果显示在 #creditsView（JSON 截 80 字）；换 key 后用它验证 |
| `#creditsView` | 余额显示 | 同上 | — | — | 计费口径：组件版 1 积分/秒；余额 <45 积分无法发起会话（分区 hint 文案） |
| `#btnSave` 保存设置 | 整个抽屉总保存 | `saveSettings` drawer.js:72 | POST /api/settings（深合并 patch） | bridge.py:860 | 成功后 toast + 关抽屉；字幕层即时重画 |
| `#btnDrawerX` ✕ / Esc | 关抽屉 | drawer.js:130/158 | — | — | Esc 同时关歌单 |

### 3.11 画面内字幕层 / 歌词 / 隐私打码（caption.js + lyrics.js + transcript.js）

右栏字幕流是主播自己看的；**推流出去观众看不到右栏**，所以另做两层覆盖在数字人画面上
（absolute，不改布局 → 零位移）：

- **字幕层 `#capOverlay`**（caption.js）：`trAdd` 每收一条就 `capPush` 镜像（transcript.js:25）。
  只收「她」的回答和【弹幕】开头的观众弹幕；srv 技术事件、sys 事件、天工打字/命令、
  「【弹幕·未念】」都不上画面中央（caption.js:101-108）；sys 事件改走底部日志条。
  最多留 4 行、按视频区高度自适应减行；静默 fadeSec 秒淡出；放歌期间 `capSuppress(true)`
  让位歌词面板（点歌瞬间就抑制，歌停/停止演唱后由 poll 贴回，poll.js:48-49）；
  歌词行永不上画面（`setCapLyricSet` 安全网，poll.js:50）；未连线 `capClear`（poll.js:52）。
- **会话日志条 `#sessLog`**（transcript.js:32）：sys 事件镜像（会话已创建/已结束·计费/
  点播…），左对齐贴底最多 6 条，「会话已创建」自动清上一场；运维噪音词表 `CAP_SYS_NOISE`
  （caption.js:27）不上画面。
- **歌词面板 `#lyricBox`**（lyrics.js:7）：数据 = status 的 `caption_lines + caption_idx`
  （来源：点播的打轴缓存 lrc.json，engine.py:1876-1886）。只在 speaking 且有歌词时显示；
  历史行上滚缩小渐隐、当前行高亮居中（行高 44px，translateY(128 - idx*44)）；
  内容签名不变不重画。
- **隐私打码 `maskId`**（caption.js:13）：页面会被推流，会话/推流端/频道 ID 一律不上屏 ——
  `live-video-push-*`→「推流端」、`live_id=*`/`uid=*`/`channel_id=*` 等→`***`、≥12 位纯数字→`***`。
  只打码内部标识不动正常文案；桥日志仍留完整 ID 供排查。开关 = 抽屉「隐私打码」。

### 3.12 动作指令特效（cmd-fx.js · video-area.html#cmdFx · cmd-fx.css）

画面中间偏右滚动展示「从弹幕里精简出来的指令」，数据 = status 的 `dm_feed`
（dm_router 记账：fire=已执行 / suggest=进确认条 / blocked=被闸门拦下 / deny=红线拒绝；
**手点/随机表演不进特效**，dm_router.py:134）。最近一次 fire 高亮放大 2.6s + 环形冲击波 +
26 颗粒子礼花（三色+暗红余烬）+ 逐字浮现，然后化粒子消散（总寿命 ≈8.4s）。
位置/缩放/透明度全部 rAF 逐帧 lerp 插值（60fps 丝滑上浮）；内容签名不变不重画；
页面切后台不烧 CPU（cmd-fx.js:141）；只在「连线→断开」那一刻清一次（cmd-fx.js:219）。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#fxPill` 🎬 特效 开/关(顶栏) | 开关特效 | `fxToggle` cmd-fx.js:21 | — | — | 存 s2s.stage.cmdFx；关掉即清空已有行；?fx=0/1 覆盖记忆值 |
| `#cmdFx` 滚动行 | 纯展示（不可点） | `cmdFxRender` cmd-fx.js:96 / `fxFrame`:139 | status.dm_feed | dm_router.cmd_feed dm_router.py:152 | 同屏最多 7 行（FX_KEEP），recent 窗口 24 条 |
| `#fxLegend` 图例 | 仅 ?fxdemo=1 注入 | `fxDemo` cmd-fx.js:227 | — | — | 演示模式每 2.4s 一条假数据走同一渲染路径，不需连线 |

### 3.13 统计条（stats.js · video-area.html#statsBar · stats.css）

数据 = status 的 `stats` 段（poll 每轮 `renderStats`）。三块卡片：本场消耗（Token/积分/
调用明细）、本场收到（礼物/约钻石）、本场记忆（还剩 N/15 轮）。数字变化走 easeOutCubic
补间 + 呼吸放大（stBump），千分位格式化。积分来自桥侧 `_credits_loop` 每 60s 查 Vidu 余额
（bridge.py:86），开播基线差值 = 本场消耗。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#statsPill` 📊 统计 开/关(顶栏) | 开关统计条 | initStats stats.js:145 | 打开时补拉 GET /api/live/status | bridge.py:407 | 存 s2s.stage.stats；关掉半透明 |
| `#statsBar` 拖动 | 拖到任意位置 | `statsInitDrag` stats.js:90 | — | — | pointer 事件，夹在视频区内；位置存 s2s.stage.statsPos |
| `#statsBar` 双击 | 复位到 CSS 默认位置 | stats.js:136 | — | — | 删 statsPos 键 + toast |
| `#stTokens/#stCredits/#stCalls/#stGifts/#stDiamonds/#stMemory` | 数字渲染 | `renderStats` stats.js:55 | status.stats | engine.status engine.py:3020 | tokens.total/calls/prompt/completion · credits.spent · gifts · diamonds · memory.total-used |

### 3.14 布局拖动（splitter.js · index.html#splitter · layout.css）

纯前端，无 API。只改一个 CSS 变量 `--rightW`，视频区 flex:1 自动吃剩余宽度。

| 控件 | 行为 | 前端函数@文件 | API | 后端@文件:行 | 备注 |
|---|---|---|---|---|---|
| `#splitter` 拖动 | 调右栏宽 240px ~ min(屏宽75%, 屏宽-320) | initSplitter splitter.js:36-47 | — | — | 宽度存 s2s.stage.rightW；实际值写 main.dataset.rightw 便于调试 |
| `#splitter` 双击 | 复位 420px | splitter.js:48 | — | — | toast |
| `#btnSplitFold` ⤢ 全屏视频(顶栏) | 折叠右栏(--rightW:0)/展开恢复 | splitter.js:50-63 | — | — | 折叠时文案变「⤡ 展开右栏」；隐藏分隔条 |
| （窗口 resize） | 重夹宽度 + 重画字幕层 | splitter.js:49/64 | — | — | capRender 自适应行数 |
| `?right=N` | 覆盖记忆宽度 | splitter.js:29 | — | — | N≥240 才生效 |

---

## 4. /api/live/status 字段 → 前端渲染对照表

后端：`engine.status()`（engine.py:3000）+ 桥追加 `dm_feed`（bridge.py:413）与
`stats.credits`（bridge.py:418）。轮询方：poll.js（1.2s）。

| 字段 | 消费模块 | 渲染去向 |
|---|---|---|
| `active` | poll.js:41/52/59 · cmd-fx.js:219 | phasePill 样式/文案；未连线清画面字幕；!active && liveId → 会话结束流程；特效在连线→断开时清场 |
| `phase` | poll.js:37/42/67 | state.phase；「会话创建中…」/「错误」文案 |
| `mode` | poll.js:42 | 「直播中 · 托管RTC / 自备RTC」 |
| `error` | poll.js:41/67 | pill 红色 err 态 |
| `speaking` | poll.js:45 · lyrics.js:10 · songs.js:114 | 「她在说」pill 显隐；歌词面板显示条件；点播高亮判定 |
| `speaking_text` | poll.js:47 · songs.js:114 | pill 文案（截 18 字）；`[文件] xxx` 前缀 → 歌单 playing 高亮 + 停止演唱按钮红色 |
| `caption_lines` | poll.js:50-51 · lyrics.js:9 | 歌词面板行；setCapLyricSet 安全网（歌词永不上字幕层） |
| `caption_idx` | lyrics.js:9/20-21 | 当前行高亮 + 滚动位置 |
| `voice` | poll.js:54-56 | 顶栏 voicePill「🎙 音色名」 |
| `new_transcripts` | poll.js:58 → transcript.js:9 | 右栏字幕流 trAdd（游标 since 增量）→ 镜像 capPush/sessAdd |
| `transcripts_total` | poll.js:57 | 桥重启检测：total < since → 游标归零 |
| `ended` | poll.js:61-64 | 「会话已结束(reason) · 计费 Ns · N 积分」（reason/billed_seconds/credits_cost，engine.py:666） |
| `record` | poll.js:44/46 → live.js:72 | pill「· ⏺」后缀；录播进度 toast（state/files/error） |
| `stats` | poll.js:39 → stats.js:55 | 统计条六项数字（tokens/credits/gifts/diamonds/memory） |
| `vip` | poll.js:38 → renderVipBadge:23 | 快捷指令面板头部 ⭐ 贵宾徽章（list[].nick/spent/count/ago_s） |
| `dm_feed` | poll.js:53 → cmd-fx.js:217 | 动作指令特效（last=最近执行，recent=流水） |
| `model` `live_id` `elapsed` `caption` `tts_base` `ws` `last_live` `prompt` `gift` `tts_health` `patrons` `acts` `choreo` `manual_log` `cmds` `dan` | —（页面未消费） | 诊断/预留字段：prompt 由 refs.js 单独 GET /api/prompt；choreo 状态由 choreo.js 单独 GET /api/choreo；elapsed 不用（计时是前端本地算的） |
| `transcripts`（仅 since<0 时返回） | — | stats.js:151 补拉一次不带 since，但只读 stats 段 |

---

## 5. API 速查表（前端用到的全部端点）

统一封装 `api()`（core.js:29）：JSON 进 JSON 出，非 2xx 抛 Error（后端 HTTPException 的
detail 作为消息）。multipart 上传与 WAV 试听/口播试听直接用 fetch/Audio。

| 方法+路径 | 后端函数@文件:行 | 前端调用方 |
|---|---|---|
| POST /api/live/start | live_start bridge.py:397 → engine.start engine.py:302 | live.js:94 |
| GET /api/live/status?since=N | live_status bridge.py:407 → engine.status engine.py:3000 | poll.js:36 · stats.js:151 |
| POST /api/live/stop | live_stop bridge.py:424 → engine.stop engine.py:693 | live.js:250 |
| GET /api/record | record_get bridge.py:435 | live.js:51 |
| POST /api/record | record_set bridge.py:444 | live.js:56 |
| POST /api/record/fetch | record_fetch bridge.py:457 → engine.fetch_recording engine.py:707 | live.js:65 |
| POST /api/chat | chat bridge.py:496 → engine.chat engine.py:953 | chat.js:12 |
| POST /api/cmd | vidu_cmd bridge.py:509 → engine.cmd engine.py:1381 | chat.js:19（cmds/koubo/random 经 sendCmdText 复用） |
| POST /api/interrupt | interrupt bridge.py:464 → engine.interrupt engine.py:2031 | chat.js:73 · songs.js:154 |
| POST /api/act/interrupt | act_interrupt bridge.py:481 → engine.act_interrupt engine.py:1472 | cmds.js:281 |
| POST /api/cmd/clear | cmd_clear bridge.py:469 → engine.clear_actions engine.py:1966 | cmds.js:288 |
| GET /api/dmcmd/state | dmcmd_state bridge.py:540 → dm_router.state dm_router.py:936 | dm-auto.js:15（3s 轮询） |
| POST /api/dmcmd/toggle | dmcmd_toggle bridge.py:534 → set_config dm_router.py:880 | dm-auto.js:80/85 |
| POST /api/dmcmd/confirm | dmcmd_confirm bridge.py:550 → confirm dm_router.py:818 | dm-auto.js:66 |
| POST /api/dmcmd/dismiss | dmcmd_dismiss bridge.py:558 → dismiss dm_router.py:829 | dm-auto.js:70 |
| GET /api/actions/libs | actions_libs bridge.py:1180 | cmds.js:147（全库懒加载）· action-libs.js:10 |
| GET /api/actions/libs/{id}/actions | actions_list bridge.py:1212 | cmds.js:150 |
| POST /api/actions/libs | actions_libs_create bridge.py:1194 | action-libs.js:29 |
| POST /api/actions/libs/{id}/actions | actions_create bridge.py:1226 | action-libs.js:39 |
| GET /api/choreo | choreo_get bridge.py:1016 | choreo.js:21（2.5s 轮询） |
| POST /api/choreo/save | choreo_save bridge.py:1029 | choreo.js:155 |
| POST /api/choreo/start | choreo_start bridge.py:1041 | choreo.js:183 |
| POST /api/choreo/stop | choreo_stop bridge.py:1060 | choreo.js:189 |
| POST /api/choreo/run_once | choreo_run_once bridge.py:1067 | choreo.js:61 |
| GET /api/tts/files | tts_files bridge.py:614 | songs.js:17 |
| POST /api/say/file | say_file bridge.py:588 → engine.say_file engine.py:1857 | songs.js:82 |
| POST /api/tts/upload | tts_upload bridge.py:687 | songs.js:103（multipart） |
| POST /api/tts/import-folder | tts_import_folder bridge.py:706 | songs.js:145 |
| POST /api/tts/delete | tts_delete bridge.py:800 | songs.js:92 |
| GET /api/tts/voices | tts_voices bridge.py:813 | voice.js:14/58 |
| POST /api/tts/voice | tts_set_voice bridge.py:827 | voice.js:45/84 |
| POST /api/tts/preview | tts_preview bridge.py:841（返回 audio/wav） | voice.js:30/92 |
| GET /api/prompt | prompt_state bridge.py:1341 → engine.prompt_state engine.py:1531 | refs.js:13/40/60 |
| POST /api/prompt | prompt_op bridge.py:1347 → engine.prompt_op engine.py:1497 | refs.js:43/54/114 |
| GET /api/avatars | avatars_list bridge.py:1394 | avatars.js:13 · live.js:21（底图） |
| POST /api/avatars/upload | avatars_upload bridge.py:1415 | avatars.js:82（multipart） |
| POST /api/avatars/use | avatars_use bridge.py:1443 | avatars.js:51 |
| POST /api/avatars/delete | avatars_delete bridge.py:1461 | avatars.js:61 |
| GET /api/settings | settings_get bridge.py:855（脱敏） | drawer.js:19 |
| POST /api/settings | settings_post bridge.py:860（深合并写 config.json） | drawer.js:112/151 |
| POST /api/llm/reset | llm_reset bridge.py:563 | drawer.js:133 |
| GET /api/credits | credits bridge.py:1557 | drawer.js:138 |
| GET /api/patrons | patrons_list bridge.py:913 | patrons.js:12 |
| POST /api/patrons/save | patrons_save bridge.py:928 | patrons.js:41 |
| POST /api/patron/welcome | patron_welcome bridge.py:965 → engine.welcome_patron engine.py:1068 | patrons.js:61 |
| GET /api/personas | personas_list bridge.py:1125 | personas.js:13/56 |
| POST /api/personas/select | personas_select bridge.py:1140 | personas.js:44 |
| POST /api/personas/save | personas_save bridge.py:1157 → personas.save personas.py:74 | personas.js:58 |
| GET /api/vidu/keys | vidu_keys_get bridge.py:1501 | vidu-keys.js:10 |
| POST /api/vidu/keys | vidu_keys_post bridge.py:1519（action=add/activate/delete） | vidu-keys.js:28/36/43/50 |
| GET /api/koubo/state | kb_state koubo.py:290 | koubo.js:27（2s 轮询） |
| POST /api/koubo/split | kb_split koubo.py:298 | koubo.js:84 |
| POST /api/koubo/seg | kb_seg koubo.py:315 | koubo.js:97 |
| POST /api/koubo/tts | kb_tts koubo.py:375 | koubo.js:91 |
| POST /api/koubo/tts_all | kb_tts_all koubo.py:389 | koubo.js:145 |
| POST /api/koubo/select | kb_select koubo.py:435 | koubo.js:115 |
| POST /api/koubo/action | kb_action koubo.py:446 | koubo.js:102 |
| POST /api/koubo/actions_all | kb_actions_all koubo.py:460 | koubo.js:152 |
| POST /api/koubo/play | kb_play koubo.py:500 | koubo.js:120 |
| POST /api/koubo/play_all | kb_play_all koubo.py:531 | koubo.js:126 |
| POST /api/koubo/stop | kb_stop koubo.py:597 | koubo.js:131 |
| GET /api/koubo/audio/{name} | kb_audio koubo.py:611（返回 audio/wav） | koubo.js:110（new Audio） |

**后端存在但页面不调用的端点**（供采集器/工具/排查）：GET /api/health（bridge.py:367，
含 build 版本号）、POST /api/say（575）、POST /api/cmd/stop（475，旧「停止动作」死代码
移除后无调用方）、POST /api/settings/reload（874，手改 config.json 后热重载）、
POST /api/danmaku（764，弹幕采集器转发口）、GET /api/patrons/ids（920）与
POST /api/patron/join（947，朗读器用）、GET /api/refs（1383，refs/ 目录清单）、
DELETE /api/personas/{pid}（1167）、DELETE /api/actions/libs/{id}（1203）与
DELETE /api/actions/libs/{id}/actions/{aid}（1235）、POST /api/koubo/merge（koubo.py:330）与
POST /api/koubo/seg/split（koubo.py:350）。

---

## 6. 本地状态与调试

### 6.1 localStorage 键（全部）

| 键 | 含义 | 读写处 |
|---|---|---|
| `s2s.stage.cmdFx` | 动作特效开关（"1"/"0"，缺省=开） | cmd-fx.js:14/23 |
| `s2s.stage.stats` | 统计条开关（"1"/"0"，缺省=开） | stats.js:8/147 |
| `s2s.stage.statsPos` | 统计条拖动位置 JSON `{left,top}`（双击删除） | stats.js:76/130/137 |
| `s2s.stage.rightW` | 右栏宽度 px（240~75% 屏宽） | splitter.js:25/31 |
| `s2s.stage.rndEvery` | 🎲 随机表演间隔秒（读入时校验 4~180） | random.js:15/21 |
| `s2s.stage.rndBias` | 🎲 权重偏好 strong/soft/flat | random.js:17/22 |
| `s2s.stage.cmdEdits` | 快捷指令自定义 JSON：按组存 `{removed[],added[],order[],labels{}}` | cmd-data.js:72/78 |
| `s2s.stage.kbCmdOpen` | 「🎬 口播动作」折叠区展开态（"1"/"0"，缺省收起） | koubo.js:64-65/170 |
| `s2s_songPath` | 歌单「导入本机文件夹」路径记忆 | songs.js:127/141 |

不持久化的运行态：🎲 随机表演开关（刷新即停，防意外自动点，random.js:5）、歌单分组折叠
（songFold 内存）、编辑模式开关、各面板开合。

### 6.2 URL 参数

| 参数 | 作用 | 实现 |
|---|---|---|
| `?fx=0` / `?fx=1` | 强制关/开动作特效（覆盖 localStorage 记忆） | cmd-fx.js:13-14 |
| `?fxdemo=1` | 特效演示：未开播也能看，每 2.4s 一条假数据走同一渲染路径 + 左上角图例 | cmd-fx.js:227-264 |
| `?cmds=1` | 启动即打开快捷指令面板 | cmds.js:308 |
| `?cmds=1&edit=1` | 顺带进编辑模式 | cmds.js:310 |
| `?seed=1` | 往拟人化组塞 10 个英文 id，验证短标签自动映射 | cmds.js:300-307 |
| `?right=N` | 覆盖右栏宽度记忆（N≥240 生效） | splitter.js:29-30 |

示例：`http://127.0.0.1:8795/stage?fxdemo=1`、`http://127.0.0.1:8795/stage?cmds=1&edit=1`。

### 6.3 改动生效规则 / 排查

- **后端改动必须重启桥**（进程加载的是旧代码，bridge.py:354 注释）。启动：
  `.venv\Scripts\python.exe -m src.main`（src/main.py:1，默认 127.0.0.1:8795）。
- **前端改动刷新即见**：`/stage` 及所有子资源被中间件统一加
  `Cache-Control: no-cache, no-store, must-revalidate`（bridge.py:358-364）；
  `/stage` 显式路由返回 index.html（bridge.py:347），子路径落 StaticFiles mount（bridge.py:355）。
- 确认桥加载的代码版本：`GET /api/health` 的 `build` 字段（bridge.py:367-382）。
- 页面任何未捕获错误/异步异常都会 toast 显式提示（core.js:7-13；钱包类浏览器扩展的
  异常被识别忽略）；boot 失败也有 toast（main.js:75-78）。
- 桥日志在 `logs/bridge.log`（bridge.py:51-53）；字幕游标、动作队列、弹幕 worker 等诊断
  都在 /api/live/status 的未消费字段里（见第 4 章）。
- 热读不重启的配置：`tools/dm-filter.json`（黑名单/预筛词，按 mtime 热读，dm_router.py:227）、
  `data/choreo.json`（编排，引擎按 mtime 热读，engine.py:1182）；库内动作名词表每 600s
  自动刷新（dm_router.py:212）。`tools/dm-aliases.json`（别名）只在桥启动时读入
  （dm_router.py:166/196），改它要重启桥；`config.json` 手改后需 `POST /api/settings/reload`
  （engine._act_cfg 走缓存，engine.py:1038）。

---

## 7. 与旧单文件版（index.html.bak）的差异

### 7.1 结构变化

| 项 | 旧单文件版 | 组件版 |
|---|---|---|
| 文件形态 | 1 个 3683 行 HTML（内联 CSS+JS） | 骨架 55 行 + 16 CSS + 23 partials + 26 ES 模块 |
| 面板挂载 | 运行时 `appendChild` 搬运：drawer/songs/cmds/vpanel/refs/choreo 搬进 rightPanel（bak:3096-3101）、koubo 搬进 rightPanel（bak:3303）、choreo 再搬进 cmds（bak:3632） | **静态嵌套**：index.html 占位 + data-include 注入；#choreo 由 panel-cmds.html:47 嵌套引入，天然在 #cmds 内 |
| Top10 回填 | 全局函数挂钩 `window.__renderTop`（bak:2213/2506） | 显式 `import { renderTop } from "./dm-auto.js"`（cmds.js:14/138），无全局变量 |
| 启动 | 脚本尾部顺序执行 + `poll(); setInterval(poll,1200)`（bak:3672-3678） | main.js boot()：loadIncludes → 同序 init → startPolling（顺序刻意保持一致） |
| 缓存 | 单文件无所谓 | 拆分后几十个小文件，桥统一 no-cache（bridge.py:358），刷新即见 |

### 7.2 顺手修复（拆分时发现的原版问题）

1. **抽屉音色刷新按钮重复 id**：原版面板与抽屉各有一颗 `id="btnVoiceRefresh"`
   （bak:518/704），`getElementById` 只命中第一颗，两条监听（bak:2610/2777）全落在面板
   按钮上，**抽屉那颗从未被绑定**。组件版把抽屉按钮改名 `btnVoiceRefreshDrawer`
   （sect-voice.html:6）并真正绑定 refreshVoices（voice.js:81）；面板按钮保持原行为
   （同时刷面板列表+抽屉下拉，voice.js:78-79）。
2. **删除死代码**：原版末尾给不存在的元素 `btnCmdStop` 绑监听（bak:3448，页面里从未有
   这个 id），组件版删除；对应的 `POST /api/cmd/stop` 端点仍保留在桥里（bridge.py:475）
   但页面不再调用。
3. **删除文件末尾多余的 `</div>`**（bak:3681，无配对开标签）。
4. **内联样式收进 CSS**：statsBar 整块内联样式（bak:455）→ css/stats.css；choreo 容器
   内联样式（bak:562）→ css/choreo.css（choreo.js 动态组卡片仍用少量内联样式，属渲染逻辑）。

### 7.3 行为保持不变的说明

- 初始化顺序 = 原单文件脚本执行顺序（main.js:50 注释）；轮询周期不变：status 1.2s、
  dmcmd 3s、choreo 2.5s、koubo 2s、计时 0.5s。
- 面板互斥关系、Esc 关抽屉+歌单、chip 的 sending/busy/merged 反馈、编辑模式全部手势
  （拖拽/双击改名/×隐藏/＋新建/跨组移动）、随机表演加权与「不连做上一条」、确认条
  合并×N/信任学习、歌词滚动与字幕层让位、隐私打码范围、录播开关「下次连线生效」语义、
  统计条拖动/双击复位、分隔条范围与复位值 —— 均与原版一致。
- 已知原版遗留（未改行为，仅如实记录）：`#timerPill` 在 partial 里默认 display:none，
  代码只有更新文本与 resetUi 隐藏、没有置显示的分支（bak:1213-1220 与 live.js:220-227
  完全相同）；`#btnActStop` 的 title 仍写「type7 打断正在说的话」，但引擎自 2026-10-29
  起只清队列不停话（engine.py:1478）；抽屉「显示事件」开关（cap_show_sys）随配置读写，
  当前渲染不消费（sys 一律走底部日志条）。