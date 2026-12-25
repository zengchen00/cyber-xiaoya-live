"""动作黑名单服务: 读 tools/dm-filter.json 的 block_commands(按 mtime 热读)。

与 dm_router 共用同一份词表文件; 独立于 Engine, 可单独测试。
这里拦的是**手动路径**(面板手点/直发输入框/随机表演)。
"""
from __future__ import annotations

import json

from .helpers import PROJECT_ROOT


class ActionBlocklist:
    # ── 🚫 动作黑名单(2026-10-20 用户要求屏蔽"站起来"这类) ──
    # 改文件不用重启桥。

    def __init__(self):
        self._cache: dict = {"mtime": -1.0, "words": []}

    def exempt_sources(self) -> list[str]:
        """哪些来源豁免词表过滤(2026-11-01 用户拍板): 你本人发起的通道不过滤。
        红线(政治/色情/暴力)不在词表里, 仍然照拦。"""
        fp = PROJECT_ROOT / "tools" / "dm-filter.json"
        try:
            d = json.loads(fp.read_text(encoding="utf-8"))
            b = d.get("block_commands") or {}
            return [str(x).lower() for x in (b.get("exempt_sources") or [])]
        except Exception:                                # noqa: BLE001
            return ["manual", "confirm", "vip", "choreo"]

    def words(self) -> tuple[list[str], list[str]]:
        """返回 (全来源都拦, 只拦弹幕自动触发的)。
        全来源 = 站起来/腿这类(安全问题); 只管自动 = 舌头类(别被观众带节奏, 手点照做)。"""
        fp = PROJECT_ROOT / "tools" / "dm-filter.json"
        try:
            m = fp.stat().st_mtime
        except OSError:
            return ([], [])
        c = self._cache
        if c["mtime"] != m:
            allw: list[str] = []
            autow: list[str] = []
            try:
                d = json.loads(fp.read_text(encoding="utf-8"))
                b = d.get("block_commands") or {}
                if b.get("enabled", True):
                    allw = [str(w) for w in (b.get("words") or []) if str(w).strip()]
                    autow = [str(w) for w in (b.get("auto_only_words") or []) if str(w).strip()]
            except Exception:                                # noqa: BLE001
                allw, autow = [], []
            c["mtime"], c["words"] = m, allw
            c["auto"] = autow
        return (c["words"], c.get("auto") or [])

    def blocked(self, text: str, source: str = "manual") -> str | None:
        """source: manual/random(用户发起) 只受"全来源"清单约束;
        auto(弹幕自动) 还受 auto_only_words 约束。"""
        t = (text or "").strip()
        if not t:
            return None
        _src = str(source or "").lower()
        if _src in self.exempt_sources():
            return None
        allw, autow = self.words()
        for w in allw:
            if w in t:
                return w
        if str(source or "").lower() not in ("manual", "confirm", "random"):
            for w in autow:
                if w in t:
                    return w
        return None
