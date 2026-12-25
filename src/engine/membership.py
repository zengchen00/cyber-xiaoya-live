"""专属会员欢迎 + 99 钻贵宾登记/冷却。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import time


from .. import config as appconf



class MembershipMixin:

    def _patron_cfg(self) -> dict:
        c = (appconf.load().get("patrons") or {})
        return {"enabled": bool(c.get("enabled", True)),
                "once_per_session": bool(c.get("once_per_session", True))}

    async def welcome_patron(self, nick: str, uid: str = "", note: str = "") -> dict:
        """专属会员进场: 生成一句含名字的欢迎词, 以最高优先级走语音通道。

        规则(用户 2026-11-01 拍板): **永不打断歌曲** —— 歌在播就等歌结束再说;
        其它情况抢断当前语音。一场只欢迎一次同一个人。
        """
        cfg = self._patron_cfg()
        if not cfg["enabled"]:
            return {"ok": True, "skipped": "patrons_off"}
        name = (nick or "").strip()
        if not name:
            return {"ok": False, "skipped": "no_name"}
        key = str(uid or "").strip() or name
        if cfg["once_per_session"] and key in self._patron_welcomed:
            print(f"[patron] {name} 本场已欢迎过, 跳过", flush=True)
            return {"ok": True, "skipped": "already"}
        self._patron_welcomed.add(key)
        prompt = (f"【直播间实时】专属会员「{name}」刚进直播间"
                  + (f"（{note}）" if note else "")
                  + "。用主播口吻欢迎他一句：不超过 18 字，**必须出现他的名字**，"
                    "不要说“会员”“打赏”“老板”这类词，像熟人进门那样自然。只输出这一句。")
        line = ""
        try:
            sents = await asyncio.wait_for(self._llm_collect(prompt, record=False), timeout=15)
            line = "".join(sents).strip()
        except Exception as e:                               # noqa: BLE001
            print(f"[patron] 欢迎词生成失败: {e}", flush=True)
        if not line:
            line = f"诶，{name}来啦，欢迎欢迎。"
        if name not in line:                                  # 兜底: 必须含名字
            line = f"{name}，" + line
        asyncio.create_task(self._patron_say(line))
        self._patron_welcomes += 1
        print(f"[patron] ⭐ 会员 {name} 进场 → 欢迎词: {line}", flush=True)
        return {"ok": True, "line": line}

    async def _patron_say(self, line: str) -> None:
        """播欢迎词: 歌中排队(绝不掐歌), 其余情况抢断当前语音。"""
        waited = 0.0
        while self._song_playing and self.phase == "live" and waited < 600:
            await asyncio.sleep(0.4)
            waited += 0.4
        if self.phase != "live" or not self._ws_ok():
            return
        try:
            await self._barge_in()          # 此刻已无歌 → 可以安全打断当前语音
        except Exception:                                    # noqa: BLE001
            pass
        try:
            self.tr_add("sys", "⭐ 欢迎专属会员进场")
            self._speak_task = asyncio.create_task(
                self._safe_say_text(line, display_text=line))
        except Exception as e:                               # noqa: BLE001
            print(f"[patron] 欢迎词播报失败: {e}", flush=True)

    def _vip_cfg(self) -> dict:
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
    def _vip_key(nick: str = "", uid: str = "") -> str:
        return (str(uid or "").strip() or str(nick or "").strip())

    def _vip_touch(self, nick: str = "", uid: str = "", spent: int = 0) -> str:
        """把这个人记进本场贵宾名单(按最近一次达标时间 MRU)。返回 key。"""
        k = self._vip_key(nick, uid)
        if not k:
            return ""
        cur = self._vip_users.get(k) or {"nick": nick or k, "at": 0.0, "spent": 0, "count": 0}
        cur["at"] = time.time()
        cur["spent"] = int(cur.get("spent") or 0) + int(spent or 0)
        cur["count"] = int(cur.get("count") or 0) + 1
        cur["nick"] = nick or cur.get("nick") or k
        self._vip_users[k] = cur
        return k

    def _is_vip(self, user: str = "") -> bool:
        u = str(user or "").strip()
        if not u:
            return False
        if u in self._vip_users:
            return True
        return any(v.get("nick") == u for v in self._vip_users.values())

    def _vip_list(self) -> list[dict]:
        """本场贵宾名单, 按最近一次达标时间倒序(MRU)。"""
        items = sorted(self._vip_users.values(), key=lambda v: v.get("at") or 0, reverse=True)
        return [{"nick": v.get("nick"), "spent": v.get("spent"), "count": v.get("count"),
                 "ago_s": round(time.time() - (v.get("at") or 0), 1)} for v in items]
