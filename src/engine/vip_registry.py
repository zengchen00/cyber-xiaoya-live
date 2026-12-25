"""99 钻贵宾登记服务: 本场有效, MRU 排序, 冷却控制。

从 Engine/membership 抽出, 状态独立(users/cooldown/actions), 可单独测试。
"""
from __future__ import annotations

import time

from .. import config as appconf


class VipRegistry:

    def __init__(self):
        self.users: dict[str, dict] = {}      # key(nick或uid) → {nick, at, spent, count}
        self.cooldown: dict[str, float] = {}  # key → 下次可触发的 time.time
        self.actions = 0                      # 本场触发过几次贵宾动作(诊断)

    def config(self) -> dict:
        g = (appconf.load().get("gift_vip") or {})
        def _f(k, d):
            try:
                return float(g.get(k, d))
            except Exception:                            # noqa: BLE001
                return float(d)
        return {
            "enabled": bool(g.get("enabled", True)),
            "threshold_diamond": int(_f("threshold_diamond", 99)),
            "cooldown_s": _f("cooldown_s", 30),
            "template": str(g.get("template") or '拿出一个"{item}"玩具，对着镜头展示并用脸颊贴贴'),
        }

    @staticmethod
    def key(nick: str = "", uid: str = "") -> str:
        return (str(uid or "").strip() or str(nick or "").strip())

    def touch(self, nick: str = "", uid: str = "", spent: int = 0) -> str:
        """把这个人记进本场贵宾名单(按最近一次达标时间 MRU)。返回 key。"""
        k = self.key(nick, uid)
        if not k:
            return ""
        cur = self.users.get(k) or {"nick": nick or k, "at": 0.0, "spent": 0, "count": 0}
        cur["at"] = time.time()
        cur["spent"] = int(cur.get("spent") or 0) + int(spent or 0)
        cur["count"] = int(cur.get("count") or 0) + 1
        cur["nick"] = nick or cur.get("nick") or k
        self.users[k] = cur
        return k

    def is_vip(self, user: str = "") -> bool:
        u = str(user or "").strip()
        if not u:
            return False
        if u in self.users:
            return True
        return any(v.get("nick") == u for v in self.users.values())

    def list(self) -> list[dict]:
        """本场贵宾名单, 按最近一次达标时间倒序(MRU)。"""
        items = sorted(self.users.values(), key=lambda v: v.get("at") or 0, reverse=True)
        return [{"nick": v.get("nick"), "spent": v.get("spent"), "count": v.get("count"),
                 "ago_s": round(time.time() - (v.get("at") or 0), 1)} for v in items]
