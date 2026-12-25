"""DanmakuRouter 核心: 共享状态/__init__/接线/路由配置。

领域实现见同包 matching/compiler/pipeline/queue。
"""
from __future__ import annotations

import asyncio
import collections


from .matching import MatchingMixin
from .compiler import CompilerMixin
from .pipeline import PipelineMixin
from .queue import QueueMixin


class DanmakuRouter(MatchingMixin, CompilerMixin, PipelineMixin, QueueMixin):
    def __init__(self) -> None:
        self.engine = None
        self._fetch_names = None              # async () -> list[str] (桥注入)
        self._conf_get = None                 # () -> dict (桥注入 config)
        self._names: set[str] = set()         # 库内动作名(动态刷新)
        self._dict: dict[str, str] = {}       # 匹配词 → 发送文本
        self._aliases: dict[str, list[str]] = {}
        self._t2_sem = asyncio.Semaphore(2)
        self._last_fire = 0.0
        self._last_fired_text = ""            # 刚做过的动作(suggest 的"刚做过"用)
        self._fire_hist: dict[str, float] = {}   # 动作→最近触发时刻(逐动作记账)
        self._fire_count: dict[str, int] = {}    # 动作→本场累计触发次数(递增窗口用)
        self._last_suggest = 0.0              # 新建议限速(6s 内最多 1 条新的, 防确认条刷屏)
        self._trusted: dict[str, int] = {}    # 指令→用户确认次数(≥2 自动执行, 逐条信任)
        self._pending: list[dict] = []
        self._next_id = 1
        # 弹幕指令缓冲(2026-10-19 用户反馈"洪峰时只处理最后一条"后改造):
        # 原来单槽"最新覆盖" —— 一个 4s 周期里观众发 8 条不同指令, 只处理最后 1 条,
        # 其余静默消失且不记账。现在留最近 8 条: 每拍**全扫一遍 T0(零成本)**, 命中的
        # 按到达顺序发; 只有不确定的那 1 条才花 T2, 预算超出的计数丢弃。
        self._inbox: collections.deque = collections.deque(maxlen=8)
        self._inbox_dropped = 0               # 队列满被挤掉的条数(诊断)
        self._t2_skipped = 0                  # 因 T2 预算/无命中被跳过的条数(诊断)
        # ---- 过滤词表热读(外置 tools/dm-filter.json) ----
        self._filter_cache_mtime = -1.0
        self._filter_cache: dict = {}
        # ── 指令流水(2026-10-14 用户要求: 画面中间偏右的"动作指令"特效) ──
        #    recent: 最近若干条"从弹幕里精简出来的指令"(含被闸门拦下/拒绝的), 供滚动展示
        #    last:   最近一次**真正执行**的动作(供高亮放大 + 小礼花)
        self._cmd_feed: collections.deque = collections.deque(maxlen=24)
        self._last_cmd: dict = {}
        self.stats: dict = {"days": {}}
        self._dirty = False

    # ──────────── 初始化 / 后台任务 ────────────

    def init(self, engine, fetch_names=None, conf_get=None) -> None:
        self.engine = engine
        self._fetch_names = fetch_names
        self._conf_get = conf_get or (lambda: {})
        self._load_stats()
        self._load_aliases()

    async def start(self) -> None:
        asyncio.create_task(self._name_refresh_loop())
        asyncio.create_task(self._stats_save_loop())
        asyncio.create_task(self._inbox_worker())

    def _config(self) -> dict:
        try:
            c = dict(self._conf_get() or {})
        except Exception:
            c = {}
        # 同动作递增窗口(2026-10-14 用户拍板: 原 120/600/1800 太长 → 12/60/180)
        wins = c.get("same_action_windows") or [12, 60, 180]
        try:
            wins = [max(0, int(x)) for x in list(wins)[:3]]
        except Exception:                            # noqa: BLE001
            wins = [12, 60, 180]
        while len(wins) < 3:
            wins.append(wins[-1] if wins else 12)
        return {"enabled": bool(c.get("enabled", False)),
                "mode": (c.get("mode") or "confirm").strip().lower(),
                # ⭐ cooldown_s / same_action_windows 支持 0 = 关闭(2026-10-16 用户拍板:
                #    "取消掉动作冷却, 有些动作观众就是喜欢看") —— 下限放开到 0, 别再夹到 2。
                "cooldown_s": max(0, int(c.get("cooldown_s", 4))),
                "read_interval_s": max(2, int(c.get("read_interval_s", 4))),
                "same_action_windows": wins}
