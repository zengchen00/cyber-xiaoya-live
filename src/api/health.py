"""健康检查域: 进程版本 + 本场断流取证快照。"""
from __future__ import annotations

import time

from fastapi import APIRouter

from . import deps

router = APIRouter()


@router.get("/api/health")
async def health():
    """build = 当前进程加载的代码版本 —— 确认"改动是否真的生效/要不要重启桥"。
    末尾四项是本场"断流/断续"取证(2026-10-10): 一次断流到底发生在哪一步。"""
    sig = deps.ENGINE.signaling
    return {"ok": True, "ts": time.time(), "phase": deps.ENGINE.phase,
            "build": deps.ENGINE.BUILD,
            "song_playing": deps.ENGINE._song_playing,
            "chat_busy": deps.ENGINE._chat_busy,
            "danmaku_pending": len(deps.ENGINE._danmaku_vipq) + (1 if deps.ENGINE._danmaku_latest else 0),
            "audio_owner": "busy" if (deps.ENGINE._audio_owner and not deps.ENGINE._audio_owner.done()) else "free",
            "feed_lag_n": deps.ENGINE._feed_lag_n,
            "ended": deps.ENGINE.ended,
            "ws": (sig.stats() if sig else None),
            "close_info": (getattr(sig, "close_info", {}) or None) if sig else None,
            "log": str(deps.LOG_PATH) if deps.LOG_PATH else None}