# 代码规范（cyber-xiaoya-live）

本规范适用于 `src/`、`tools/` 的 Python 代码与 `start-*.ps1` 启动脚本。
目标：**可读、可测、可安全重构**——本项目有大量"线上事故修补"注释，任何重构都必须保持行为不变。

## 1. 文件组织

- **一个类一个文件**，文件名用蛇形命名并与类名对应（`VipRegistry` → `vip_registry.py`）。
  例外：紧耦合的领域 mixin 允许各自成文件后由核心类组合（见 §2）；
  Pydantic 请求体模型可按域聚合在 `models.py`（如 `src/koubo/models.py`）。
- **单文件 ≤ 500 行**（软上限）。超过就按职责拆：路由拆 `APIRouter`、逻辑拆 service/mixin。
  纯数据/词表 JSON 不受此限。
- 模块必须有 docstring：一句话说清职责，关键约束（时序、事故背景）写在里面。
- 包结构：
  - `src/engine/` —— 引擎。`core.py` 只放共享状态/`__init__`/护栏/状态汇报；
    各领域一个 mixin 文件（session/speech/playback/audio_feed/actions/danmaku/gifts/…）；
    独立逻辑抽 service（`transcript.py` / `action_blocklist.py` / `vip_registry.py`）。
  - `src/api/` —— FastAPI 路由，按领域一个 `APIRouter` 文件；`bridge.py` 只做装配
    （日志落盘 → Engine 实例化 → 路由挂载 → 后台循环），初始化顺序不得调换。
  - `src/dm_router/` —— 弹幕→指令路由。`__init__.py` 保留单例与模块级直通
    （桥以 `dm_router.xxx` 调用）；matching/compiler/pipeline/queue 四个 mixin + constants。
  - `src/koubo/` —— 口播工作台。`__init__.py` 路由/状态/TTS/连播，`text.py` 纯切分，
    `models.py` 请求体。
  - `src/tts/`、`src/vidu/` —— 供应商适配器，一个供应商一个文件。
- 定位项目资源（tools/data/audio/logs/recordings）一律用 `src.engine.helpers.PROJECT_ROOT`，
  **禁止**各自写 `__file__` 相对路径（文件移动层级时会指错，拆分时已踩过一次）。

## 2. Engine 的拆分约定

- `Engine` 是 mixin 组合类：实时状态（`_song_playing`/`_speak_task`/`_audio_owner`/`_cur_evt`）
  被聊天/歌曲/弹幕/礼物/闲聊五条管线共享，且注释里记录了大量时序事故修补，
  **不做激进解耦**；按领域搬移方法体时逐字节原样搬移（含前置注释/装饰器）。
- 真正独立、无共享实时状态的逻辑才抽 service（自带状态、可单独实例化测试）。
- 新增领域方法时放进对应 mixin 文件，不要往 `core.py` 堆。

## 3. 命名：不要简写

- 标识符用完整单词：`transcript`（不是 `tr`）、`signaling`（不是 `sig`）、
  `config`（不是 `cfg`/`conf`）、`danmaku`（不是 `dan`）、`action`（不是 `act`）、
  `choreography`（不是 `choreo`）、`engine`（不是 `eng`）。
- 模块导入别名同样用完整词：`from .. import config`（不是 `appconf`）、
  `from ..vidu import client as vidu_client`（不是 `vu`）。
- **例外**：行业通用缩写保留——LLM / TTS / PCM / RTC / WS / VIP / HTTP / URL /
  JSON / ID / TTL / MRU / FIFO / GPU / API。
- 历史遗留简写按"重命名清单"逐步迁移（见 §8），迁移时同步改全部调用点与测试。
- 函数内部短生命周期局部变量（循环索引、临时 `cfg` 等）可用短名；
  但**模块/类/方法/属性/公开参数**层面的标识符必须完整。
  局部变量与模块名冲突时局部变量让路（例：`gifts._gift_llm` 的 LLM 配置字典
  命名 `llm_config`，避免遮蔽 `llm` 模块）。
- 私有成员前缀 `_`；常量全大写；异步方法不强制 `async_` 前缀。

## 4. 方法调用要显式

- **布尔/标志参数一律关键字传递**：`_own_audio(preempt=True, respect_song=True)`，
  不写 `_own_audio(True, True)`。新接口的布尔参数声明为 keyword-only（`*, flag: bool`）。
- 超过 3 个参数或含同类型相邻参数（两个 str、两个 float）时，调用处用关键字。
- 不用裸魔法值：间隔/阈值走配置（`appconf.load()`）或命名常量。
- 兼容旧字段用 `@property` 显式代理（如 `Engine.transcripts` → `TranscriptLog.entries`），
  并在注释里写明"兼容谁"。

## 5. 类型与注释

- 公开函数/方法必须有参数与返回类型注解；私有方法尽量补全。
- 注释用中文，保留事故取证注释（日期 + 症状 + 根因），**搬移代码时注释随代码走**。
- 注释解释"为什么"，不复述代码；过时的注释要更新（例：chat.js 旧注释"自动打断上一轮"
  与现行"歌在播排队"不符，属待修）。

## 6. 异步与实时管线（硬约束）

- 任意时刻最多一个任务喂 PCM：所有喂流任务开头必须 `_own_audio(...)`，
  `finally` 里 `_release_audio()`；优先级 **歌曲 > 打字聊天 > 弹幕**。
- 取消他人任务后**轮询 `done()`**，不要 `await shield(victim)`（取消会波及等待方）。
- 抢占后发 type7（`sig.interrupt()`）冲掉 Vidu 缓冲残余，再等 0.25s，防叠音。
- 碰 WS 前一律 `_ws_ok()`；上报字幕一律 `_out_text()`（绝不抛）。
  两个 await 之间连线可能消失，直连 `self.sig` 是线上崩溃点。
- 后台任务异常要 `_log_exc()` 留完整堆栈；`_chat_busy` 等让位标记必须在 finally 清。

## 7. 错误处理与日志

- 不写裸 `except:`；宽捕获须 `except Exception` 并带 `# noqa: BLE001` 说明意图。
- 关键路径（喂流/挂断链路）不得因非关键操作（字幕/统计）抛错而中断。
- 运行日志用 `print(..., flush=True)` + `logging_setup` 落盘（现状）；
  新增模块优先走 `logging_setup`，不自行开文件句柄。

## 8. 重命名清单（历史简写 → 目标名）

2026-12-25 已全量迁移完毕（1089 处替换，离线测试与路由表/OpenAPI 验证不变）。

| 旧 | 新 | 状态 |
|---|---|---|
| `Engine.tr_add` / `tr_total` | `transcript_add` / `transcript_total`（代理 `TranscriptLog`） | ✅ |
| `Engine.sig` | `Engine.signaling`（session 局部变量 `connection`，rtc_tokens 局部 `signature`） | ✅ |
| `Engine._dan_*` | `Engine._danmaku_*` | ✅ |
| `Engine._act_*` / `act_interrupt` | `Engine._action_*` / `action_interrupt` | ✅ |
| `Engine._choreo_*` | `Engine._choreography_*` | ✅ |
| `_cur_evt` / `_rec_task` | `_current_event` / `_recording_task` | ✅ |
| `Engine._vip_*` 方法 | `VipRegistry`（`self.vip.*`） | ✅ 已抽 service |
| `_blocked_cmd/_block_words` | `ActionBlocklist.blocked/words` | ✅ 已抽 service |
| `appconf` / `llmmod` / `vu` / `engmod` / `eng` | `config` / `llm` / `vidu_client` / `engine_module` / `engine` | ✅ |
| `_ns` / `_ts` / `json_trunc` | `nonce_suffix` / `log_timestamp` / `json_truncate` | ✅ |
| `*_cfg` / `*_conf` / `save_conf` | `*_config` / `save_config` | ✅ |
| dm_router `_filt` / `_fw` | `_filter_data` / `_prefilter_words` | ✅ |
| koubo `_seg` / `_wav_dur` / `_decode_seg` | `_segment` / `_wav_duration` / `_decode_segment` | ✅ |

注意两处易撞名：
- 弹幕配置**整 dict** getter 是 `_danmaku_config()`，**单项** getter 是
  `_danmaku_setting(key, default)`——两者曾都叫 `_dan_cfg/_dan_conf`，
  去简写时若都映射到 `_danmaku_config` 会互相覆盖（已踩坑修复）。
- `TLS.sig`（腾讯签名协议字段）与 `utf-8-sig`（编码名）是字符串常量，**不改**。
- `gradio_client.predict(...)` 为第三方位置参数协议，保持位置传参（显式化例外）。

后续新增标识符直接遵守 §3，不再产生新的简写。

## 9. 测试与验收

- 离线测试（不连线、不花额度）：
  - `tools/test_danmaku_priority.py` —— 喂流权/优先级竞态回归
  - `tools/test_filter_funnel.py` —— 弹幕过滤漏斗
  - `tools/test_dm_t0.py` —— T0 指令归一化
  - `tools/selfcheck.py` —— 配置/签名/分句/请求体自检
- 跑法（项目根目录）：`.venv\Scripts\python.exe tools\xxx.py`，
  先设 `$env:PYTHONIOENCODING="utf-8"`（Windows GBK 控制台会炸 ✅/❌ 输出）。
- **重构验收 = 不低于基线、不新增失败项**；基线快照在 `logs/refactor-baseline/`。
  测试假件（FakeEngine 等）跟不上新签名时修假件，不得改业务逻辑凑测试。
- 提交前：`python -m compileall -q src tools` +
  `python -m ruff check --select F401,F811,F821 src tools`。

## 10. 提交约定

- 提交信息用中文，前缀 `refactor/fix/feat/chore/docs`；重构提交写明"行为不变"依据
  （测试结果对比）。
- 一个阶段一个提交；并行改动只 `git add` 自己的文件，禁止 `git add -A` 扫走他人改动。
