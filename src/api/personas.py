"""人设库域(2026-10-29): 多套人设的列表/切换/保存/删除。"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from .. import config as appconf
from . import deps
from .deps import err

router = APIRouter()


# ───────────────────────── 人设库(2026-10-29) ─────────────────────────
# 多套人设并存: personas/<id>.json; config.llm.persona 指向当前那套。
# llm.py 的 system_prompt() 会优先读它 —— 切人设不用改 config 里那一大段 prompt。

class PersonaSelBody(BaseModel):
    id: str = ""


class PersonaSaveBody(BaseModel):
    id: str = ""
    name: str = ""
    tagline: str = ""
    voice: str = ""
    avatar_note: str = ""
    system_prompt: str = ""


@router.get("/api/personas")
async def personas_list():
    from .. import personas as _per
    conf = appconf.load()
    cur = _per.active_id(conf)
    items = [_per.brief(d) for d in _per.load_all()]
    act = _per.get(cur) if cur else None
    return {"ok": True, "active": cur, "items": items,
            "dir": str(_per.DIR),
            # 当前人设的完整提示词 —— 设置里那个「人设 system」文本框要显示它,
            # 否则会一直显示旧的全局 llm.system_prompt(表现为"选了小汐还写着小雅")
            "prompt": (act or {}).get("system_prompt") or "",
            "prompt_chars": len((act or {}).get("system_prompt") or "")}


@router.post("/api/personas/select")
async def personas_select(body: PersonaSelBody):
    from .. import personas as _per
    pid = (body.id or "").strip()
    d = _per.get(pid)
    if not d:
        raise err(404, f"人设不存在: {pid}")
    appconf.patch({"llm": {"persona": pid}})
    print(f"[persona] 已切换到 {pid}（{d.get('name')}）· {len(d.get('system_prompt') or '')} 字", flush=True)
    # 提示词换了 → 之前的对话记忆没意义了, 清掉免得串味
    try:
        deps.ENGINE.llm.reset_history()
    except Exception:                            # noqa: BLE001
        pass
    return {"ok": True, "active": pid, "name": d.get("name"), "chars": len(d.get("system_prompt") or "")}


@router.post("/api/personas/save")
async def personas_save(body: PersonaSaveBody):
    from .. import personas as _per
    try:
        d = _per.save(body.id, body.model_dump())
    except ValueError as e:
        raise err(400, str(e)) from e
    return {"ok": True, "persona": _per.brief(d)}


@router.delete("/api/personas/{pid}")
async def personas_delete(pid: str):
    from .. import personas as _per
    if _per.active_id(appconf.load()) == pid:
        raise err(409, "不能删当前正在用的人设，先切到别的")
    ok = _per.delete(pid)
    if not ok:
        raise err(404, f"人设不存在: {pid}")
    return {"ok": True, "deleted": pid}