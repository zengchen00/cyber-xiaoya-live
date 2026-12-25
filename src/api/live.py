"""直播会话域: 开播/状态/挂断 + 服务端录播 + 打断与动作队列控制。"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from .. import config
from .. import dm_router
from . import deps
from .deps import _credits_state, err

router = APIRouter()


# ───────────────────────── 会话 ─────────────────────────

class StartBody(BaseModel):
    model: str | None = None
    avatar_id: str | None = None
    image_uri: str | None = None
    mode: str | None = None            # managed | customer
    managed_provider: str | None = None
    customer_provider: str | None = None
    channel_id: str | None = None


@router.post("/api/live/start")
async def live_start(body: StartBody | None = None):
    _credits_state.update({"start": None, "spent": 0, "remain": None})   # 新一场: 积分基线重置
    try:
        return await deps.ENGINE.start((body.model_dump(exclude_none=True) if body else {}))
    except RuntimeError as e:
        deps.ENGINE.transcript_add("sys", f"启动失败: {e}")
        raise err(502, str(e)) from e


@router.get("/api/live/status")
async def live_status(since: int = -1):
    st = deps.ENGINE.status(since)
    # 指令流水(2026-10-14): 舞台页画面中间偏右的"动作指令"特效用 —— 从弹幕里精简出的
    # 指令滚动展示, 最近真正执行的那条高亮放大 + 小礼花。只读, 不影响任何主链路。
    try:
        st["dm_feed"] = dm_router.cmd_feed()
    except Exception:                                # noqa: BLE001
        st["dm_feed"] = {"last": {}, "recent": []}
    st = st
    try:
        st.setdefault('stats', {})['credits'] = dict(_credits_state)
    except Exception:
        pass
    return st


@router.post("/api/live/stop")
async def live_stop():
    return await deps.ENGINE.stop("user_end")


# ───────────────────────── 服务端录播(2026-10-23) ─────────────────────────

class RecordBody(BaseModel):
    enabled: bool


@router.get("/api/record")
async def record_get():
    """开关状态 + 当前场次的录播进度。开关取 config(下次连线生效), 进度取引擎实时状态。"""
    conf = config.load().get("rtc") or {}
    return {"enabled": bool(conf.get("managed_recording")),
            "record_dir": conf.get("record_dir") or "",
            "state": dict(deps.ENGINE.record)}


@router.post("/api/record")
async def record_set(body: RecordBody):
    """开/关服务端录播。⚠ 建会话时才生效 —— 直播中切换要下一场才起作用。"""
    config.patch({"rtc": {"managed_recording": bool(body.enabled)}})
    conf = config.load().get("rtc") or {}
    return {"ok": True, "enabled": bool(conf.get("managed_recording")),
            "note": "已保存；本场已连线的话，下一场生效"}


class RecordFetchBody(BaseModel):
    live_id: str = ""


@router.post("/api/record/fetch")
async def record_fetch(body: RecordFetchBody | None = None):
    """手动再拉一次录播(自动等待超时/漏掉时用)。不传 live_id 就用最近一场。"""
    lid = (body.live_id if body else "") or ""
    return await deps.ENGINE.fetch_recording(lid)


@router.post("/api/interrupt")
async def interrupt():
    return await deps.ENGINE.interrupt()


@router.post("/api/cmd/clear")
async def cmd_clear():
    """只清空待发的动作队列（不打断正在说的话）。"""
    return {"ok": True, "cleared": deps.ENGINE.clear_actions()}


@router.post("/api/cmd/stop")
async def cmd_stop():
    """停止动作：清空队列 + type7 打断当前播报。"""
    return await deps.ENGINE.action_interrupt()


@router.post("/api/act/interrupt")
async def action_interrupt():
    """⏹ 中断当前动作：清空待执行队列 + 停掉正在念的话（已在 Vidu 播的动作撤不回）。"""
    try:
        return await deps.ENGINE.action_interrupt()
    except Exception as e:                          # noqa: BLE001
        raise err(409, f"中断失败: {type(e).__name__}: {str(e)[:160]}") from e