"""弹幕域: 采集器转发口 + 弹幕→指令自动匹配(开关/状态/确认条)。"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from .. import dm_router
from . import deps
from .deps import err

router = APIRouter()


class DmToggleBody(BaseModel):
    enabled: bool | None = None
    mode: str | None = None


@router.post("/api/dmcmd/toggle")
async def dmcmd_toggle(body: DmToggleBody):
    """自动匹配开关/模式(确认|auto)。关=恢复纯手点(2026-10-12 用户拍板)。"""
    return {"ok": True, "state": dm_router.set_config(enabled=body.enabled, mode=body.mode)}


@router.get("/api/dmcmd/state")
async def dmcmd_state():
    """开关状态 + Top10(近1天) + 待确认列表(确认条轮询这个)。"""
    return dm_router.state()


class DmIdBody(BaseModel):
    id: int


@router.post("/api/dmcmd/confirm")
async def dmcmd_confirm(body: DmIdBody):
    ok = dm_router.confirm(body.id)
    if not ok:
        raise err(404, "待确认项不存在或已过期")
    return {"ok": True}


@router.post("/api/dmcmd/dismiss")
async def dmcmd_dismiss(body: DmIdBody):
    return {"ok": dm_router.dismiss(body.id)}


class DanmakuBody(BaseModel):
    text: str
    priority: str = "normal"        # "vip" = 送礼观众的弹幕(优先取件, 守 VIP 间隔)
    answer_only: bool = False       # True = 不复读弹幕, 只把 LLM 回答喂给数字人(托盘关"念弹幕"时)
    nick: str = ""                  # 观众名/内容/平台: 给 LLM 打的标签(2026-10-10)
    content: str = ""
    platform: str = ""
    # ---- 礼物合并感谢(2026-10-19): 采集器送礼时带 kind=gift + 结构化字段, 桥侧攒窗口 ----
    kind: str = ""                  # "" 普通弹幕 / "gift" 礼物事件
    gift_item: str = ""             # 礼物名(小星星/入团卡/跑车…)
    gift_num: int = 1               # 数量
    gift_value: int = 0             # 折算钻(采集器算好)
    say_nick: str = ""              # 采集器已经缩写好的念法(桥侧兜底再缩一次)


@router.post("/api/danmaku")
async def danmaku(body: DanmakuBody):
    """弹幕采集器转发口: 数字人主播模式。
    · Stage B 弹幕→指令: 入指令队列(最新优先, 默认 5s 一跳, 2026-10-13 用户拍板节流),
      worker 取最新一条跑 T0/T2 → 命中静默 type9 / 疑似进确认条; 其余照旧复读+LLM。
    · 默认: 复读弹幕 → 再把 LLM 完整回答喂给数字人
    · answer_only=true: 不复读, 只喂 LLM 回答(标签带上观众名/平台, 互动感更好)
    永远返回 200, 结果在字段里(采集器可无脑转发):
    ok/queued/reason=idle|empty|filtered|latest|vip。"""
    content = body.content or body.text
    # 2026-10-19 礼物合并感谢: 采集器送礼时带 kind=gift → 进窗口, 不走走弹幕播报那条路
    if (body.kind or "").strip().lower() in ("gift", "gifts"):
        return await deps.ENGINE.enqueue_gift({"nick": body.nick, "say_nick": body.say_nick,
                                          "item": body.gift_item, "num": body.gift_num,
                                          "value": body.gift_value, "platform": body.platform})
    try:
        dm_router.enqueue(body.nick, content)
    except Exception:                            # noqa: BLE001
        pass
    # 2026-10-19 用户拍板「动作类弹幕不念、其他照旧」: 命中动作指令的弹幕不再复读原话
    # (观众点的动作, 念出来像在念参数), 但仍照常让 LLM 接话 → 复用 answer_only 这条老通道。
    silent_read = False
    try:
        silent_read = dm_router.looks_like_cmd(content)
    except Exception:                            # noqa: BLE001
        silent_read = False
    return deps.ENGINE.enqueue_danmaku(body.text, body.priority,
                                  answer_only=bool(body.answer_only or silent_read),
                                  nick=body.nick, content=body.content,
                                  platform=body.platform)
