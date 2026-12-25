"""固定编排: 多组随机、组内按序、桥侧调度。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import time


from .. import config
from .helpers import PROJECT_ROOT, log_timestamp



class ChoreographyMixin:

    def _choreography_load(self) -> dict:
        """读 data/choreo.json(按 mtime 热读)。结构:
        {"enabled":false,"step_gap_s":2,"group_gap_s":15,
         "groups":[{"id":"g1","name":"招牌","steps":[{"cmd":"双马尾","gap_s":null}, ...]}]}"""
        import json as _json
        f = PROJECT_ROOT / "data" / "choreo.json"
        try:
            m = f.stat().st_mtime
        except OSError:
            return {"enabled": self._choreography_enabled, "groups": [], "step_gap_s": 2.0, "group_gap_s": 15.0}
        if m != self._choreography_config_mtime:
            try:
                d = _json.loads(f.read_text(encoding="utf-8")) or {}
            except Exception as e:                      # noqa: BLE001
                print(f"[choreo] 配置解析失败: {e}", flush=True)
                d = self._choreography_config or {}
            self._choreography_config = d if isinstance(d, dict) else {}
            self._choreography_config_mtime = m
        d = dict(self._choreography_config or {})
        try:
            d["step_gap_s"] = max(0.5, float(d.get("step_gap_s") or 2.0))
        except Exception:                                # noqa: BLE001
            d["step_gap_s"] = 2.0
        try:
            d["group_gap_s"] = max(1.0, float(d.get("group_gap_s") or 15.0))
        except Exception:                                # noqa: BLE001
            d["group_gap_s"] = 15.0
        d.setdefault("groups", [])
        d.setdefault("step_order", "random")     # random=组内随机 / order=按顺序
        return d

    def _choreography_pause(self, seconds: float = 4.5) -> None:
        """让编排暂停 N 秒(高优先级动作, 如 99 钻贵宾动作, 要独占画面时用)。"""
        try:
            self._choreography_pause_until = max(self._choreography_pause_until,
                                          asyncio.get_running_loop().time() + float(seconds))
        except Exception:                                # noqa: BLE001
            pass

    async def _choreography_loop(self) -> None:
        """固定编排调度器(2026-11-01): 随机挑一组 → 组内按序发动作 → 等 group_gap_s → 再挑。

        · 只走动作通道, 不碰语音/喂流 → 放歌时照跑
        · 与 🎲 随机表演互斥: 编排运行时丢弃弹幕动作(cmd() 里判)
        · 可被高优先级(贵宾动作)暂停若干秒
        · 调度在桥里, 不是页面定时器 → 刷新/掉线不影响
        """
        loop = asyncio.get_running_loop()
        while True:
            try:
                await asyncio.sleep(0.5)
                cfg = self._choreography_load()
                if not self._choreography_enabled or self.phase != "live" or not self._ws_ok():
                    continue
                groups = [g for g in (cfg.get("groups") or []) if (g.get("steps") or [])]
                if not groups:
                    continue
                # 高优先级暂停中
                if loop.time() < self._choreography_pause_until:
                    continue
                import random as _rnd
                g = _rnd.choice(groups)
                self._choreography_group = str(g.get("name") or g.get("id") or "")
                steps = [s for s in (g.get("steps") or []) if str(s.get("cmd") or "").strip()]
                # 2026-11-01 用户想试: 组内**随机**而非固定顺序(顺序感太机械)。
                # 每组可单独覆盖 order, 否则用全局 step_order(random 默认 / order 按顺序)。
                _order = str(g.get("order") or cfg.get("step_order") or "random").lower()
                if _order == "random" and len(steps) > 1:
                    steps = _rnd.sample(steps, len(steps))
                print(f"[choreo] ▶ 开演「{self._choreography_group}」({len(steps)} 步)", flush=True)
                for idx, st in enumerate(steps):
                    self._choreography_step = idx + 1
                    # 暂停(贵宾动作)/停用/断线 → 中断本组
                    while loop.time() < self._choreography_pause_until:
                        await asyncio.sleep(0.2)
                    if not self._choreography_enabled or self.phase != "live" or not self._ws_ok():
                        break
                    text = str(st.get("cmd") or "").strip()
                    if (bw := self.blocklist.blocked(text, "choreo")):
                        print(f"[choreo] 🚫 跳过被屏蔽动作: {text} ← '{bw}'", flush=True)
                        continue
                    # 2026-11-01: Vidu 一条动作动画 3~5 秒。发太快会在 Vidu 侧排队,
                    # 观感是"卡在同一个动作反复演"。这里强制一个最小间隔(默认 3.5s)。
                    # 2026-11-01 用户拍板: **不要最小间隔** —— 动作演到一半插入新动作反而更戏剧化,
                    # 而且有些动作 1 秒就演完。默认 0 = 不设地板; 想限速就把 action.choreo_min_gap_s 调大。
                    try:
                        _min_gap = max(0.0, float((config.load().get("action") or {})
                                                  .get("choreo_min_gap_s", 0)))
                    except Exception:                    # noqa: BLE001
                        _min_gap = 0.0
                    if _min_gap > 0:
                        _wait = getattr(self, "_action_last", 0.0) + _min_gap - loop.time()
                        while _wait > 0:
                            await asyncio.sleep(min(0.2, _wait))
                            _wait = getattr(self, "_action_last", 0.0) + _min_gap - loop.time()
                    try:
                        await self._action_send(text, "choreo")
                        self._choreography_last_fire = time.time()
                        print(f"[choreo {log_timestamp()}]   {idx + 1}/{len(steps)} → {text}", flush=True)
                    except Exception as e:               # noqa: BLE001
                        print(f"[choreo] 发送失败: {e}", flush=True)
                        break
                    gap = st.get("gap_s")
                    try:
                        gap = float(gap) if gap is not None else cfg["step_gap_s"]
                    except Exception:                    # noqa: BLE001
                        gap = cfg["step_gap_s"]
                    await asyncio.sleep(max(0.3, gap))
                self._choreography_runs += 1
                self._choreography_step = 0
                # 组间间隔: 从**最后一个动作结束后**起算
                waited = 0.0
                while waited < cfg["group_gap_s"]:
                    if not self._choreography_enabled or self.phase != "live":
                        break
                    await asyncio.sleep(0.5)
                    waited += 0.5
            except asyncio.CancelledError:
                raise
            except Exception as e:                       # noqa: BLE001
                print(f"[choreo] 调度异常: {type(e).__name__}: {e}", flush=True)
                await asyncio.sleep(2)
