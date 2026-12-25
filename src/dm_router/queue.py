"""收件箱队列/worker + Top10 统计落盘 + 配置/状态汇报。

DanmakuRouter 的领域组成部分(mixin): 共享状态在 core.DanmakuRouter.__init__,
方法体自原 src/dm_router.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import json
from datetime import date, timedelta


from .constants import (STATS_PATH,
                        _now)


class QueueMixin:

    # ──────────── Top10 计数(1 天滚动) ────────────

    def _load_stats(self) -> None:
        try:
            self.stats = json.loads(STATS_PATH.read_text(encoding="utf-8"))
        except Exception:
            self.stats = {"days": {}}
        self._trusted = dict(self.stats.get("trusted") or {})
        self._prune_stats()

    def _prune_stats(self) -> None:
        days = self.stats.get("days") or {}
        keep = {(date.today() - timedelta(days=i)).isoformat() for i in range(3)}
        self.stats["days"] = {k: v for k, v in days.items() if k in keep}

    def count(self, cmd: str) -> None:
        cmd = (cmd or "").strip()[:24]
        if not cmd:
            return
        today = date.today().isoformat()
        days = self.stats.setdefault("days", {})
        bucket = days.setdefault(today, {})
        bucket[cmd] = int(bucket.get(cmd, 0)) + 1
        self._dirty = True

    def top(self, n: int = 10) -> list[dict]:
        today = date.today().isoformat()
        bucket = (self.stats.get("days") or {}).get(today) or {}
        arr = sorted(bucket.items(), key=lambda kv: -kv[1])[:max(1, n)]
        return [{"text": k, "count": v} for k, v in arr]

    async def _stats_save_loop(self) -> None:
        while True:
            try:
                if self._dirty:
                    self._prune_stats()
                    self.stats["trusted"] = dict(self._trusted)   # 信任表一起落盘
                    STATS_PATH.write_text(json.dumps(self.stats, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
                    self._dirty = False
            except Exception as e:                   # noqa: BLE001
                print(f"[dmcmd] 计数落盘失败: {e}", flush=True)
            await asyncio.sleep(30)

    # ──────────── 开关 / 状态 ────────────

    def set_config(self, enabled: bool | None = None, mode: str | None = None) -> dict:
        from .. import config
        patch: dict = {}
        if enabled is not None:
            patch["enabled"] = bool(enabled)
        if mode in ("confirm", "auto"):
            patch["mode"] = mode
        if patch:
            config.patch({"danmaku_cmd": patch})
        return self.state()

    # ──────────── 弹幕指令队列(最新优先, 5s 一跳) ────────────

    def enqueue(self, nick: str, content: str) -> None:
        """弹幕到达进缓冲队列(最近 8 条), worker 每 read_interval_s 全扫一遍。
        2026-10-13: 指令读取太频繁 → 排队节流, LLM 调用同步大降。
        2026-10-19: 单槽"最新覆盖"改为队列 —— 洪峰里 8 条指令不再只剩最后 1 条活着;
        全扫阶段只跑 T0(免费), 每拍最多 1 条走 T2(有预算, 超出的计数丢弃)。"""
        if not self._config()["enabled"]:
            return
        if len(self._inbox) >= (self._inbox.maxlen or 8):
            self._inbox_dropped += 1
        self._inbox.append({"nick": (nick or "").strip(),
                            "content": (content or "").strip(), "ts": _now()})

    def _drain_inbox(self) -> list[dict]:
        items = list(self._inbox)
        self._inbox.clear()
        return items

    async def _inbox_worker(self) -> None:
        while True:
            await asyncio.sleep(self._config()["read_interval_s"])
            try:
                items = self._drain_inbox()
                if not items:
                    continue
                t2_left = 1                        # 每拍只允许 1 次 T2(成本闸门)
                for it in items:
                    try:
                        status, used_t2 = await self._process_one(
                            it.get("nick") or "", it.get("content") or "",
                            allow_t2=(t2_left > 0))
                    except Exception as e:           # noqa: BLE001
                        print(f"[dmcmd] 单条处理异常: {e}", flush=True)
                        continue
                    if used_t2:
                        t2_left -= 1
                    if status in ("none", "defer"):
                        self._t2_skipped += 1
                        if status == "defer":
                            print(f"[dmcmd] ⏭ 本拍 T2 预算用完, 留到下一拍: "
                                  f"{str(it.get('content'))[:24]}", flush=True)
            except Exception as e:                   # noqa: BLE001
                print(f"[dmcmd] 队列 worker 异常: {e}", flush=True)

    def state(self) -> dict:
        c = self._config()
        return {"enabled": c["enabled"], "mode": c["mode"], "cooldown_s": c["cooldown_s"],
                "read_interval_s": c["read_interval_s"],
                "same_action_windows": c["same_action_windows"],
                "top": self.top(10), "pending": list(self._prune_pending()),
                "names_loaded": len(self._names),
                # 2026-10-19 新增: 队列/预算可视 + 两个新通道是否开着
                "inbox_depth": len(self._inbox), "inbox_dropped": self._inbox_dropped,
                "t2_skipped": self._t2_skipped,
                "composite": self._composite_config(), "prop_wrap_on": bool(self._prop_config().get("pattern"))}
