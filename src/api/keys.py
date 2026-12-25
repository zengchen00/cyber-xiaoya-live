"""密钥与积分域: Vidu API Key 管理(额度用完换号) + 积分余额查询。"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from .. import config as appconf
from ..vidu import client as vu
from .deps import _configure_vu, err

router = APIRouter()


# ───────────────────────── Vidu API Key 管理(额度用完换号) ─────────────────────────

def _key_name(key: str) -> str:
    return key[-8:] if len(key) > 8 else key


def _vidu_keys() -> list[str]:
    vidu = appconf.load().get("vidu") or {}
    keys = [k for k in (vidu.get("api_keys") or []) if isinstance(k, str) and k]
    active = vidu.get("api_key") or _env_vidu_key()
    if active and active not in keys:
        keys.insert(0, active)               # 当前生效的 key 永远在列表里
    return keys


def _env_vidu_key() -> str:
    """环境变量里的 Vidu key(约定不写进 config, 2026-12)。"""
    import os
    vidu = appconf.load().get("vidu") or {}
    name = str(vidu.get("key_env") or "").strip() or "VIDU_API_KEY"
    return (os.environ.get(name) or "").strip()


def _keys_view() -> dict:
    active = (appconf.load().get("vidu") or {}).get("api_key") or _env_vidu_key()
    masked = (active[:6] + "…" + active[-4:]) if len(active) > 12 else active
    return {"active": _key_name(active), "active_masked": masked,
            "keys": [_key_name(k) for k in _vidu_keys()]}


@router.get("/api/vidu/keys")
async def vidu_keys_get():
    """首次访问把当前 key 落进备用列表(以后切走还能切回来)。"""
    vidu = appconf.load().get("vidu") or {}
    active = vidu.get("api_key") or ""
    stored = vidu.get("api_keys") or []
    if active and active not in stored:
        appconf.patch({"vidu": {"api_keys": [active] + [k for k in stored if k]}})
    return _keys_view()


class ViduKeyBody(BaseModel):
    action: str                      # add | activate | delete
    key: str = ""
    name: str = ""                   # key 尾8位
    activate: bool = True            # add 时是否立即启用


@router.post("/api/vidu/keys")
async def vidu_keys_post(body: ViduKeyBody):
    if body.action == "add":
        key = body.key.strip()
        if not key.startswith("vda_") or len(key) < 16:
            raise err(400, "key 格式不对: 应以 vda_ 开头")
        keys = _vidu_keys()
        if key not in keys:
            keys.append(key)
        updates: dict = {"vidu": {"api_keys": keys}}
        if body.activate:
            updates["vidu"]["api_key"] = key
        appconf.patch(updates)
        return {"ok": True, **_keys_view()}
    if body.action == "activate":
        target = next((k for k in _vidu_keys() if _key_name(k) == body.name), "")
        if not target:
            raise err(404, "备用列表里没有这个 key")
        if target == _env_vidu_key() and target != ((appconf.load().get("vidu") or {}).get("api_key") or ""):
            # 切到环境变量 key = 清掉 config 明文, 回落环境变量(绝不把 env key 写进文件)
            appconf.patch({"vidu": {"api_key": ""}})
        else:
            appconf.patch({"vidu": {"api_key": target}})
        return {"ok": True, **_keys_view()}
    if body.action == "delete":
        active = (appconf.load().get("vidu") or {}).get("api_key") or ""
        if body.name == _key_name(active):
            raise err(400, "不能删除当前生效的 key, 先切到别的")
        if not active and body.name == _key_name(_env_vidu_key()):
            raise err(400, "环境变量里的 key 不能在这里删除, 请改环境变量本身")
        appconf.patch({"vidu": {"api_keys": [k for k in _vidu_keys()
                                             if _key_name(k) != body.name]}})
        return {"ok": True, **_keys_view()}
    raise err(400, f"未知 action: {body.action}")


# ───────────────────────── 其他 ─────────────────────────

@router.get("/api/credits")
async def credits():
    _configure_vu()
    try:
        return await vu.credits()
    except RuntimeError as e:
        raise err(502, str(e)) from e