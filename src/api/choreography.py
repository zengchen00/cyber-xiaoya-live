"""固定编排域(2026-11-01): 动作组序列的保存/启停/试跑。"""
from __future__ import annotations

import asyncio
import pathlib

from fastapi import APIRouter
from pydantic import BaseModel

from .. import config
from . import deps
from .deps import ROOT, err

router = APIRouter()


# ───────────────────────── 固定编排(2026-11-01) ─────────────────────────
# data/choreo.json: 多组动作序列 + 组内间隔 + 组间间隔。桥侧调度(不依赖页面)。

class ChoreoSaveBody(BaseModel):
    groups: list = []
    step_gap_s: float = 2.0
    group_gap_s: float = 15.0
    step_order: str = "random"     # random=组内随机 / order=按顺序


class ChoreoRunBody(BaseModel):
    group_id: str = ""


def _choreography_path() -> pathlib.Path:
    d = ROOT / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d / "choreo.json"


def _choreography_read() -> dict:
    import json as _json
    f = _choreography_path()
    try:
        d = _json.loads(f.read_text(encoding="utf-8")) or {}
    except Exception:                                    # noqa: BLE001
        d = {}
    d.setdefault("enabled", False)
    d.setdefault("step_gap_s", 2)
    d.setdefault("group_gap_s", 15)
    d.setdefault("groups", [])
    return d


def _choreography_write(d: dict) -> dict:
    import json as _json
    _choreography_path().write_text(_json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    # 引擎按 mtime 热读, 写完把缓存失效
    deps.ENGINE._choreography_config_mtime = -1.0
    return d


@router.get("/api/choreo")
async def choreo_get():
    d = _choreography_read()
    d["state"] = {
        "running": deps.ENGINE._choreography_enabled,
        "group": deps.ENGINE._choreography_group,
        "step": deps.ENGINE._choreography_step,
        "runs": deps.ENGINE._choreography_runs,
    }
    d["path"] = str(_choreography_path())
    return d


@router.post("/api/choreo/save")
async def choreo_save(body: ChoreoSaveBody):
    d = _choreography_read()
    d["groups"] = body.groups or []
    d["step_gap_s"] = max(0.5, float(body.step_gap_s or 2))
    d["group_gap_s"] = max(1.0, float(body.group_gap_s or 15))
    d["step_order"] = "order" if str(body.step_order).lower() == "order" else "random"
    _choreography_write(d)
    return {"ok": True, "groups": len(d["groups"]),
            "steps": sum(len(g.get("steps") or []) for g in d["groups"])}


@router.post("/api/choreo/start")
async def choreo_start():
    d = _choreography_read()
    groups = [g for g in (d.get("groups") or []) if (g.get("steps") or [])]
    if not groups:
        raise err(400, "编排里还没有动作组，先建一组")
    if deps.ENGINE.phase != "live":
        raise err(409, "先连线再开编排")
    if getattr(deps.ENGINE, "_song_random_on", False):
        pass
    deps.ENGINE._choreography_enabled = True
    deps.ENGINE._choreography_runs = 0
    deps.ENGINE._choreography_group = ""
    deps.ENGINE._choreography_step = 0
    print(f"[choreo] 已启动 · {len(groups)} 组 · 组内 {d.get('step_gap_s')}s / 组间 {d.get('group_gap_s')}s",
          flush=True)
    return {"ok": True, "groups": len(groups)}


@router.post("/api/choreo/stop")
async def choreo_stop():
    deps.ENGINE._choreography_enabled = False
    print("[choreo] 已停止", flush=True)
    return {"ok": True, "runs": deps.ENGINE._choreography_runs}


@router.post("/api/choreo/run_once")
async def choreo_run_once(body: ChoreoRunBody):
    """试跑某一组(不进循环, 方便调参数)。"""
    d = _choreography_read()
    g = next((x for x in (d.get("groups") or []) if str(x.get("id")) == body.group_id), None)
    if not g:
        raise err(404, f"没有这个动作组: {body.group_id}")
    if deps.ENGINE.phase != "live":
        raise err(409, "先连线再试跑")
    gap = float(d.get("step_gap_s") or 2)
    try:
        min_gap = max(0.0, float((config.load().get("action") or {}).get("choreo_min_gap_s", 0)))
    except Exception:                                    # noqa: BLE001
        min_gap = 0.0
    n = 0
    loop = asyncio.get_running_loop()
    _steps = [x for x in (g.get("steps") or []) if str(x.get("cmd") or "").strip()]
    _order = str(g.get("order") or d.get("step_order") or "random").lower()
    if _order == "random" and len(_steps) > 1:
        import random as _r
        _steps = _r.sample(_steps, len(_steps))
    for st in _steps:
        text = str(st.get("cmd") or "").strip()
        if not text:
            continue
        # 与循环模式一致: 相邻两次发送至少间隔 min_gap, 免得堆在 Vidu 侧
        if min_gap > 0:
            _w = getattr(deps.ENGINE, "_action_last", 0.0) + min_gap - loop.time()
            while _w > 0:
                await asyncio.sleep(min(0.2, _w))
                _w = getattr(deps.ENGINE, "_action_last", 0.0) + min_gap - loop.time()
        try:
            await deps.ENGINE.cmd(text, source="choreo")
            n += 1
            print(f"[choreo] 试跑 {n}/{len(g.get('steps') or [])} → {text}", flush=True)
        except Exception as e:                           # noqa: BLE001
            raise err(400, f"第 {n + 1} 条发送失败: {str(e)[:100]}") from e
        await asyncio.sleep(max(0.3, float(st.get("gap_s") or gap)))
    return {"ok": True, "sent": n, "group": g.get("name") or g.get("id")}