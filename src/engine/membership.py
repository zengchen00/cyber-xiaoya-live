"""专属会员欢迎(99 钻贵宾登记已抽到 vip_registry.VipRegistry)。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio


from .. import config



class MembershipMixin:

    def _patron_config(self) -> dict:
        c = (config.load().get("patrons") or {})
        return {"enabled": bool(c.get("enabled", True)),
                "once_per_session": bool(c.get("once_per_session", True))}

    async def welcome_patron(self, nick: str, uid: str = "", note: str = "") -> dict:
        """专属会员进场: 生成一句含名字的欢迎词, 以最高优先级走语音通道。

        规则(用户 2026-11-01 拍板): **永不打断歌曲** —— 歌在播就等歌结束再说;
        其它情况抢断当前语音。一场只欢迎一次同一个人。
        """
        cfg = self._patron_config()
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
            self.transcript_add("sys", "⭐ 欢迎专属会员进场")
            self._speak_task = asyncio.create_task(
                self._safe_say_text(line, display_text=line))
        except Exception as e:                               # noqa: BLE001
            print(f"[patron] 欢迎词播报失败: {e}", flush=True)
