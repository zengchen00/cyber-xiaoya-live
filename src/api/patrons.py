"""专属会员域(2026-11-01): 名单维护 + 进场欢迎。"""
from __future__ import annotations

import pathlib
import time

from fastapi import APIRouter
from pydantic import BaseModel

from . import deps
from .deps import ROOT, err

router = APIRouter()


# ───────────────────────── 专属会员(2026-11-01) ─────────────────────────
# data/patrons.json: 手动维护的会员名单; 进场时由 reader 转发过来 → 播欢迎词。

class PatronJoinBody(BaseModel):
    nick: str = ""
    uid: str = ""
    note: str = ""


class PatronsSaveBody(BaseModel):
    items: list = []


def _patrons_path() -> pathlib.Path:
    d = ROOT / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d / "patrons.json"


def _patrons_read() -> dict:
    import json as _json
    try:
        d = _json.loads(_patrons_path().read_text(encoding="utf-8")) or {}
    except Exception:                                    # noqa: BLE001
        d = {}
    if not isinstance(d.get("items"), list):
        d["items"] = []
    return d


@router.get("/api/patrons")
async def patrons_list():
    d = _patrons_read()
    return {"ok": True, "items": d["items"], "path": str(_patrons_path()),
            "state": {"welcomed": len(deps.ENGINE._patron_welcomed), "count": deps.ENGINE._patron_welcomes}}


@router.get("/api/patrons/ids")
async def patrons_ids():
    """给 reader 用: 只要昵称列表(进场时本地比对, 避免全量转发进场事件)。"""
    items = _patrons_read()["items"]
    return {"nicks": [str(x.get("nick") or "").strip() for x in items if x.get("nick")],
            "uids": [str(x.get("uid") or "").strip() for x in items if x.get("uid")]}


@router.post("/api/patrons/save")
async def patrons_save(body: PatronsSaveBody):
    items = []
    for x in (body.items or []):
        if not isinstance(x, dict):
            continue
        nick = str(x.get("nick") or "").strip()
        if not nick:
            continue
        items.append({"nick": nick,
                      "alias": str(x.get("alias") or "").strip(),
                      "note": str(x.get("note") or "").strip(),
                      "since": str(x.get("since") or time.strftime("%Y-%m-%d"))})
    import json as _json
    _patrons_path().write_text(_json.dumps({"items": items}, ensure_ascii=False, indent=2),
                               encoding="utf-8")
    return {"ok": True, "count": len(items)}


@router.post("/api/patron/join")
async def patron_join(body: PatronJoinBody):
    """reader 转发: 名单里的会员进场 → 播欢迎词。"""
    nick = (body.nick or "").strip()
    if not nick:
        raise err(400, "nick 为空")
    items = _patrons_read()["items"]
    hit = next((x for x in items
                if str(x.get("nick") or "").strip() == nick
                or (body.uid and str(x.get("uid") or "").strip() == body.uid)), None)
    if not hit:
        return {"ok": True, "skipped": "not_patron"}
    if deps.ENGINE.phase != "live":
        return {"ok": True, "skipped": "idle"}
    r = await deps.ENGINE.welcome_patron(nick, uid=body.uid, note=body.note or hit.get("note") or "")
    return r


@router.post("/api/patron/welcome")
async def patron_welcome(body: PatronJoinBody):
    """手动测试: 强制给某个名字播一句欢迎词。"""
    if deps.ENGINE.phase != "live":
        raise err(409, "先连线再试")
    return await deps.ENGINE.welcome_patron((body.nick or "").strip(),
                                       uid=body.uid, note=body.note)
