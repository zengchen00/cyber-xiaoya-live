"""设置域: config.json 的读取(脱敏)/深合并更新/强制重读。"""
from __future__ import annotations

from fastapi import APIRouter

from .. import config
from ..tts import build as build_tts
from ..tts import provider_name as tts_provider
from . import deps

router = APIRouter()


# ───────────────────────── 设置 ─────────────────────────

@router.get("/api/settings")
async def settings_get():
    return config.public()


@router.post("/api/settings")
async def settings_post(body: dict):
    merged = config.patch(body or {})
    # 引擎里的 TTS 基址跟随配置
    c = merged.get("tts") or {}
    # provider 换了(omnivoice ↔ say) → 换一个 TTS 实例, 否则要重启桥才生效
    if getattr(deps.ENGINE.tts, "provider", "omnivoice") != tts_provider(c):
        deps.ENGINE.tts = build_tts(c)
    elif tts_provider(c) == "omnivoice":
        # 只有 omnivoice 的基址跟 omnivoice_base; 云端 provider 的 cfg_base 不能被空值覆盖
        deps.ENGINE.tts.cfg_base = (c.get("omnivoice_base") or "").rstrip("/")
    return {"ok": True, "settings": config.public()}


@router.post("/api/settings/reload")
async def settings_reload():
    config.reload()
    c = config.load().get("tts") or {}
    if getattr(deps.ENGINE.tts, "provider", "omnivoice") != tts_provider(c):
        deps.ENGINE.tts = build_tts(c)          # 手改 config.json 后热切 provider 也生效
    return {"ok": True, "settings": config.public()}