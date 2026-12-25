"""引擎: 组件版会话生命周期 + 说话管线(LLM 流式 → 分句 → TTS → PCM 实时喂流)。

一次完整链路:
  用户文字 → type9(input_transcription) → LLM 流式回复 → 增量分句 →
  每句 TTS(OmniVoice/点播文件) → type10(output_transcription) →
  裸 PCM 二进制帧按实时节奏喂 WS(48B/ms) → Vidu 渲染口型并推 RTC

打断: 新文字进来 / 手动打断 → 发 type7(audio_interrupted) + 取消当前喂流任务 +
清空合成队列; 下一句从零开始。喂流循环每个 100ms 帧检查打断事件, 响应 ≤100ms。


Engine 按领域拆分(mixin 组合), 本文件只保留: 版本标记/共享状态/__init__/
字幕与上报护栏/人设名/状态汇报。各领域实现见同包其它文件。
"""
from __future__ import annotations

import asyncio
import collections
import pathlib
import time


from .. import config
from .. import llm
from ..tts import build as build_tts
from ..vidu import signaling
from .action_blocklist import ActionBlocklist
from .transcript import TranscriptLog
from .vip_registry import VipRegistry
from .session import SessionMixin
from .recording import RecordingMixin
from .audio_feed import AudioFeedMixin
from .speech import ChatSpeechMixin
from .playback import PlaybackMixin
from .actions import ActionMixin
from .choreography import ChoreographyMixin
from .membership import MembershipMixin
from .prompt_images import PromptImageMixin
from .danmaku import DanmakuMixin
from .idle_chat import IdleChatMixin
from .gifts import GiftMixin


class Engine(SessionMixin, RecordingMixin, AudioFeedMixin, ChatSpeechMixin, PlaybackMixin, ActionMixin, ChoreographyMixin, MembershipMixin, PromptImageMixin, DanmakuMixin, IdleChatMixin, GiftMixin):
    # 代码版本标记: /api/health 会带出去 —— 用来确认"跑着的进程是不是最新代码"
    # (2026-10-09 反复出现"改了没生效"的误会: 进程内存里是启动那一刻的代码)
    BUILD = "2026-12-25.refactor.v1"

    def __init__(self):
        self.llm = llm.LLMClient(lambda: (config.load().get("llm") or {}))
        self.tts = build_tts(config.load().get("tts") or {})
        # ---- 会话状态 ----
        self.phase = "idle"            # idle | creating | live
        self.mode = ""                 # managed | customer
        self.model = ""
        self.live_id = ""
        self.signaling: signaling.ComponentSignaling | None = None
        self.rtc: dict = {}            # 给舞台页的入会凭证
        self.started_at = 0.0
        self.last_activity = 0.0
        self.ended: dict | None = None
        self.last_live: dict = {}
        # 服务端录播(2026-10-23 用户点单): 开播时带 managed_rtc.enable_recording=true,
        # 播完轮询 /recording 拿 video_urls 再自动下载到本地(见 _fetch_recording)。
        self.record: dict = {"enabled": False, "state": "idle", "live_id": "",
                             "files": [], "error": "", "updated": 0.0}
        self._recording_task: asyncio.Task | None = None
        self.error: str = ""
        # ---- 说话管线 ----
        self._speak_task: asyncio.Task | None = None
        self._current_event: asyncio.Event | None = None
        self._speak_seq = 0
        self.speaking_text = ""        # 正在播的句子(诊断/前端展示)
        self.caption = ""              # 当前歌词字幕行(点播打轴; 前端逐行显示)
        self.caption_lines: list[str] = []   # 整首歌词行列表(音乐软件式滚动面板用)
        self.caption_idx = -1                # 当前行号(-1=歌名/前奏)
        # ---- 字幕 ----
        self.transcript = TranscriptLog()
        # ---- 弹幕队列(每 read_interval_ms 挑最新一条: 复读 → LLM 完整回答 → 下一条) ----
        # 2026-10-20 弹幕合并(用户拍板): 普通弹幕不再"只留最新一条", 改窗口队列 ——
        # 每拍把窗口内多条一起喂 LLM, **只复读其中 1 条**(优先提问那条), 一次回答覆盖多条。
        self._danmaku_buf: collections.deque = collections.deque()
        self._danmaku_latest: dict | None = None   # 兼容旧字段(合并关闭时用)
        self._danmaku_dropped = 0                  # 队列满被丢掉的条数(统计)
        self._danmaku_vipq: list[str] = []      # 送礼观众弹幕: 优先队列, 不受闸门限制
        self._danmaku_last_read = 0.0           # 上次弹幕播报开始时刻(20s 闸门)
        self._danmaku_progress_ts = 0.0          # worker 每一拍推进的时间戳(看门狗判活, 2026-10-28)
        self._danmaku_skipped = 0               # 被"只留最新"顶掉的弹幕数(统计用)
        self._danmaku_config_cache: dict | None = None   # danmaku 配置 1 秒 TTL 缓存(避免每条弹幕读磁盘)
        self._danmaku_config_ts = 0.0
        self._feed_lag_warn = 0.0           # 喂流落后告警节流
        self._feed_lag_n = 0                # 本场累计"喂流落后"次数(真卡顿指标)
        self._beat_last = 0.0               # 心跳: 上次看门狗拍打时刻(测事件循环卡顿)
        self._danmaku_song_note = False         # 已提示过"歌在播, 弹幕排队"(只提示一次)
        self._danmaku_task: asyncio.Task | None = None
        self._chat_busy = False         # 用户打字聊天回复播报中 → 弹幕让位
        self._song_playing = False      # 点播文件(唱歌)播放中 → 弹幕/回答一律等歌
        self._song_epoch = 0            # 歌曲代号: 旧歌任务的 finally 不清新歌的标记
        # ---- 动作指令调度器(2026-10-16 直播取证后新增, 见 docs 开发笔记条目 28) ----
        # 背景: 唱歌窗口内**动作是唯一输出通道**(弹幕语音全在等歌), 而 cmd() 原来零节流
        # 零排队 → 连点 10 下 = 10 条 type9 全塞给 Vidu; 她的动作本身 2-4 秒一条,
        # 队列积压时画面就表现成"卡在一个动作一直做"(最新一条排在队尾)。
        # 对策: 唱歌窗口内最小间隔 + 连点**最新优先合并**(后来又点就顶掉前一条)。
        # 默认只在唱歌窗口生效(song_action_gap_s=6, 0=关); 非唱歌时保持原样"零闸门"。
        # ⚠ 曾经还做过"歌结束补发 type7 复位", 2026-10-16 晚用户澄清"歌一停就不会再循环
        #   做同一个动作"→ 症状不存在, 已撤掉(别发多余信号)。
        self.blocklist = ActionBlocklist()
        self._action_last = 0.0             # 上次**真正发出**动作的时刻(loop.time)
        # 2026-10-19 用户实测反馈: 「把头发别到耳朵后」+「凑近看弹幕」两秒内连着做最像人。
        # 所以节流不再是"一律 4s", 而是**按动作区分** + 保序队列(见 _action_gap_for):
        #   · 不同动作 → action_gap_s(默认 2s), 允许"先A后B"的连贯表演
        #   · 同一动作 → same_action_gap_s(默认 8s), 防她自己抽风重复做同一个
        #   · 唱歌窗口 → song_action_gap_s(默认 6s) 统一兜底
        # 队列 FIFO 最多 act_queue_max 条(默认 3): 顺序执行, 满了丢最旧(原来单槽直接顶掉前一条,
        # 所以「先戴墨镜再涂口红」在路径上也会丢一半)。
        self._action_q: collections.deque = collections.deque()   # 元素: (prio, text, source)
        # ── 固定编排(2026-11-01 用户拍板): 多组随机, 组内按序, 桥侧调度 ──
        # 只走动作通道(type9), 不占语音/喂流权 → 放歌时也能跑。
        # ── 本场统计(2026-11-01): 收到的礼物钻石(供统计面板显示) ──
        self._gift_diamonds = 0
        self._gift_count = 0
        # ── 专属会员欢迎(2026-11-01): 进场抢断语音播欢迎词, 一场一次, 歌中排队 ──
        self._patron_welcomed: set[str] = set()
        self._patron_welcomes = 0
        # ── 99 钻贵宾(2026-11-01 用户拍板): 本场有效, MRU 排序, 30s 冷却 ──
        self.vip = VipRegistry()
        self._choreography_enabled = False
        self._choreography_config: dict = {}
        self._choreography_config_mtime = -1.0
        self._choreography_task: asyncio.Task | None = None
        self._choreography_group = ""          # 当前组名(诊断/页面展示)
        self._choreography_step = 0            # 当前第几步
        self._choreography_runs = 0            # 本场已跑完几组
        self._choreography_pause_until = 0.0    # 被高优先级(贵宾动作)暂停到何时(loop.time)
        self._choreography_last_fire = 0.0
        self._action_last_text = ""         # 上次真正发出的动作文本(same-action 判定)
        self._action_task: asyncio.Task | None = None
        self._action_merged = 0             # 本场入队(被节流延后)的动作数(诊断)
        self._action_dropped = 0            # 本场因队列满被丢弃的动作数(诊断)
        # ---- 礼物合并感谢(2026-10-19 用户拍板方案B: 采集器只给结构化事件, 桥攒窗口生成一句话) ----
        # 窗口 6s; ≥4 人 或 ≥50 钻立即发; 歌在播时不打断(歌完补一句总感谢); 最多点 4 个名字。
        self._gift_buf: list[dict] = []          # 当前窗口内的礼物(同人同物合并数量)
        self._gift_deadline = 0.0                # 窗口到期时刻(time.time)
        self._gift_task: asyncio.Task | None = None
        self._gift_recent: collections.deque = collections.deque(maxlen=3)  # 最近话术(防句式重复)
        self._gift_sent = 0                      # 本场合并感谢次数(诊断)
        self._gift_dropped = 0                   # 本场被丢弃的礼品事件数(诊断)
        # 防霸屏(2026-10-20 用户拍板「不要让直播间被感谢礼物的播报霸屏」):
        #   · 两句礼物感谢之间至少 min_interval_s(默认 25s)
        #   · 每 60s 最多 max_per_minute 句(默认 2)
        #   · 高价礼物(≥flush_diamond)可插队, 但仍要等 urgent_min_interval_s(默认 10s)
        # 窗口里的礼物**不丢**, 只是顺延到下一次能说的时候一起感谢。
        self._gift_last_sent = 0.0
        self._gift_sent_times: collections.deque = collections.deque(maxlen=12)
        self._gift_deferred = 0                  # 因防霸屏被顺延的次数(诊断)
        self._gift_extra_people = 0              # 超出 max_items 的人数(只说"还有 N 位")
        self.on_action_fire = None       # 真正发出时的回调(桥接 dm_router.note_manual)
        # ---- 参考图操作(type11 prompt_operation, 2026-10-17 接入) ----
        # switch 挂上参考图 → 换装 / 拿起指定商品 / 换背景; remove 清除。
        # ⚠️ 服务端成功不回执(数秒内画面自己变)、失败才回 type=14; 且**不去重**别重发。
        self._prompt_mounted: list[str] = []   # 当前挂着的参考图 image_id
        self._prompt_last: dict = {}           # 最近一次操作(op/images/at) 给页面显示状态
        self._prompt_ack: dict = {}            # 最近一次服务端回执(type=12 ack success / type=14 错误)
        # ---- 喂流权唯一握手(硬约束: 任意时刻最多一个任务在给 Vidu 喂 PCM) ----
        self._audio_gate = asyncio.Lock()               # 换主瞬间的互斥(不随喂流持有)
        self._audio_owner: asyncio.Task | None = None   # 当前喂流权持有者
        self._audio_last_feed = 0.0                     # 最后一次真正喂出 PCM 的时刻(看门狗用)
        # ---- 后台任务 ----
        self._pump_task: asyncio.Task | None = None
        self._watch_task: asyncio.Task | None = None
        self._idle_task: asyncio.Task | None = None   # 空闲主动搭话(2026-10-28)
        # TTS 健康(2026-10-29 显存看门狗写这里)
        # 空闲搭话防重复(2026-10-29): 记住最近说过的话 + 话题轮换
        self._idle_recent: collections.deque = collections.deque(maxlen=6)
        self._idle_turn = 0
        # 手动动作发送诊断(2026-10-29): 记时间戳, 用来证明"手点没有冷却"
        # 每场手动直发记录(2026-10-31): 一场一个文件, 事后可复盘
        self._manual_log_path: pathlib.Path | None = None
        self._manual_log_count = 0
        self.manual_sends: collections.deque = collections.deque(maxlen=20)
        self.tts_health: dict = {"state": "ok", "vram_mb": None, "last_slow_ms": None,
                                 "restarts": 0, "last_restart_at": None, "note": ""}
        self._danmaku_wd_task: asyncio.Task | None = None

    # ============ 字幕 ============

    def transcript_add(self, role: str, text: str) -> None:
        self.transcript.add(role, text)

    # 兼容旧字段: 测试/旧代码直接读写 engine.transcripts / engine.transcript_total。
    @property
    def transcripts(self) -> collections.deque:
        return self.transcript.entries

    @transcripts.setter
    def transcripts(self, value: collections.deque) -> None:
        self.transcript.entries = value

    @property
    def transcript_total(self) -> int:
        return self.transcript.total

    @transcript_total.setter
    def transcript_total(self, value: int) -> None:
        self.transcript.total = value

    # ============ 连线存活判据 / 上报护栏 ============
    #
    # ⚠️ 2026-10-10 线上事故: 面板出现
    #      "喂流异常: 'NoneType' object has no attribute 'send_output_text'"
    #    根因是**判据漏了一个入口**: finalize()/start() 会把 self.signaling 置 None, 而
    #    _speak_llm 在 "取句子 → evt.is_set() 检查 → await send_output_text" 之间有
    #    一个 await 缝隙 —— 缝里如果发生挂断(finalize), self.signaling 就变 None,
    #    于是整条聊天回复崩掉(用户看到的就是"断流了")。
    #    下面三个成员是唯一判据 / 唯一上报口, 任何要碰 WS 的地方都必须走它们。

    def _ws_ok(self) -> bool:
        """连线是否真的可用。**所有 WS 操作前的唯一判据**(不要只写 `self.phase == 'live'`)。"""
        return self.phase == "live" and self.signaling is not None

    async def _out_text(self, text: str, what: str = "字幕") -> bool:
        """发 output_transcription(type10)。连线没了/发送异常一律**返回 False, 绝不抛**
        —— 字幕不是关键路径, 绝不能因为它把整条回复/整首歌带崩。
        `what` 只用于取证日志。"""
        if not text:
            return True
        if not self._ws_ok():
            self._trace(f"⚠ {what}未发出(连线已结束) text={text[:20]!r}")
            return False
        try:
            await self.signaling.send_output_text(text)
            return True
        except Exception as e:  # noqa: BLE001
            self._trace(f"⚠ {what}发送失败({type(e).__name__}: {str(e)[:80]}) "
                        f"text={text[:20]!r}")
            return False

    def _log_exc(self, where: str, e: BaseException) -> None:
        """异常取证: 面板只放短消息, **完整堆栈打到 stdout**(桥的日志文件里能翻到
        是哪一个 await 炸的)。之前很多事故只能看到 str(e)[:200], 定位不了。"""
        print(f"[exc] {where}: {type(e).__name__}: {e}", flush=True)
        try:
            import traceback
            traceback.print_exc()
        except Exception:  # noqa: BLE001
            pass

    def persona_name(self) -> str:
        """当前人设的名字(给辅助 prompt 用, 别再硬编码某个名字)。"""
        try:
            from . import personas as _per
            conf = self.llm.conf()
            pid = _per.active_id(conf)
            d = _per.get(pid) if pid else None
            if d and d.get("name"):
                return str(d["name"])
        except Exception:                            # noqa: BLE001
            pass
        return "主播"

    # ============ 状态 ============

    def status(self, since: int = -1) -> dict:
        live_now = self.phase == "live"
        trs = list(self.transcripts)
        out = {
            "active": live_now, "phase": self.phase, "mode": self.mode,
            "model": self.model, "live_id": self.live_id or None,
            "elapsed": int(time.time() - self.started_at) if live_now else 0,
            "speaking": self._speaking_now(), "speaking_text": self.speaking_text,
            "caption": self.caption,
            "caption_idx": self.caption_idx if self.caption_lines else None,
            "caption_lines": self.caption_lines or None,
            "voice": (config.load().get("tts") or {}).get("voice", ""),
            "tts_base": self.tts.active_base(),
            "ws": self.signaling.stats() if self.signaling else None,
            "ended": self.ended, "error": self.error,
            "last_live": self.last_live or None,
            "prompt": self.prompt_state(),          # 参考图状态(换装/商品/背景)
            "gift": self.gift_state(),              # 礼物合并感谢(窗口/已发/最近话术)
            "record": dict(self.record),            # 服务端录播(开关/状态/已下载文件)
            "tts_health": dict(self.tts_health),   # TTS 显存/耗时健康(看门狗维护)
            "stats": {                             # 本场统计面板(2026-11-01)
                "tokens": dict(getattr(self.llm, "usage", {}) or {}),
                "memory": {
                    "used": int(getattr(self.llm, "turn_count", 0) or 0),
                    "total": int((self.llm.conf() or {}).get("history_turns", 15) or 15),
                },
                "diamonds": self._gift_diamonds,
                "gifts": self._gift_count,
            },
            "patrons": {                           # 专属会员欢迎(本场)
                "welcomed": len(self._patron_welcomed),
                "count": self._patron_welcomes,
            },
            "vip": {                               # 99 钻贵宾(本场)
                "threshold_diamond": self.vip.config()["threshold_diamond"],
                "actions": self.vip.actions,
                "list": self.vip.list(),
            },
            "acts": {                              # 动作通道诊断(2026-11-01):
                "queued": len(self._action_q),        #  队列里还压着几条(>0 = 发得比 Vidu 演得快)
                "last": self._action_last_text or "",
                "since_last_s": round(asyncio.get_running_loop().time() - (self._action_last or 0), 1),
            },
            "choreo": {                            # 固定编排状态(2026-11-01)
                "enabled": self._choreography_enabled,
                "group": self._choreography_group,
                "step": self._choreography_step,
                "runs": self._choreography_runs,
                "paused": max(0.0, round(self._choreography_pause_until
                                         - asyncio.get_running_loop().time(), 1)),
                "config": self._choreography_load(),
            },
            "manual_log": {                        # 本场手动直发记录(文件)
                "path": str(self._manual_log_path) if self._manual_log_path else None,
                "count": self._manual_log_count,
            },
            "cmds": {                              # 手动动作诊断: 证明手点无冷却
                "recent": [{"ago_s": round(time.time() - t, 2), "text": x}
                           for t, x in list(self.manual_sends)[-6:]],
                "count_60s": sum(1 for t, _x in self.manual_sends if time.time() - t < 60),
            },
            "dan": {"worker_alive": bool(self._danmaku_task is not None and not self._danmaku_task.done()),
                    "buf": len(self._danmaku_buf), "vip": len(self._danmaku_vipq),
                    "dropped": self._danmaku_dropped, "last_read_ago": round(time.time() - self._danmaku_last_read, 1)},
            "transcripts_total": self.transcript_total,
            "new_transcripts": [t for t in trs if t.get("i", 0) > since] if since >= 0 else None,
        }
        if since < 0:
            out["transcripts"] = trs[-60:]
        return out
