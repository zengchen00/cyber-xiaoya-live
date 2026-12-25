"""对话域: 打字聊天 / 快捷指令直通 / 清对话记忆 / 直接开口与点播文件。"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from .. import dm_router
from . import deps
from .deps import err

router = APIRouter()


# ───────────────────────── 对话 ─────────────────────────

class ChatBody(BaseModel):
    content: str


@router.post("/api/chat")
async def chat(body: ChatBody):
    try:
        return await deps.ENGINE.chat(body.content)
    except RuntimeError as e:
        raise err(409, str(e)) from e


class CmdBody(BaseModel):
    text: str
    silent: bool = False      # 随机表演(2026-10-17): 不写字幕流/不亮特效/不计 Top10


@router.post("/api/cmd")
async def vidu_cmd(body: CmdBody):
    """快捷指令直通 Vidu(type9): 不经 LLM/TTS/队列, 她默默做动作。
    ⭐ 手动路径不受任何时间闸限制(用户 2026-10-13 拍板)。
    ⭐ 2026-10-16: 唱歌窗口内由 engine 侧做"最小间隔 + 最新优先合并"(防 Vidu 队列积压
       → 症状"卡在一个动作一直做"); 返回值带 `deferred=True` 表示这条被合并/排队了。
       手动登记(note_manual: 特效高亮 + 日志)已改为 engine 的 on_action_fire 回调,
       在**真正发出**那一刻触发(见文件顶部 `engine.on_action_fire = ...`)。
    ⭐ 2026-10-17: `silent=True`(随机表演) → source="random": 不写字幕流、不回调特效、
       不计 Top10 —— 观众不该在画面上看到一串随机动作名。"""
    try:
        if body.silent:
            return await deps.ENGINE.cmd(body.text, source="random")
        r = await deps.ENGINE.cmd(body.text, source="manual")
        dm_router.count(body.text)          # Top10 计数: 手点/直发输入框/确认条 都汇于此
        return r
    except RuntimeError as e:
        raise err(409, str(e)) from e


@router.post("/api/llm/reset")
async def llm_reset():
    deps.ENGINE.llm.reset_history()
    return {"ok": True}


# ───────────────────────── 直接开口 / 点播 ─────────────────────────

class SayBody(BaseModel):
    text: str


@router.post("/api/say")
async def say(body: SayBody):
    try:
        return await deps.ENGINE.say_text(body.text)
    except RuntimeError as e:
        raise err(409, str(e)) from e


class SayFileBody(BaseModel):
    file_name: str
    script: str = ""


@router.post("/api/say/file")
async def say_file(body: SayFileBody):
    try:
        return await deps.ENGINE.say_file(body.file_name, body.script)
    except RuntimeError as e:
        raise err(409, str(e)) from e