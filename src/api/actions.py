"""动作库域: Vidu 平台动作库/动作的 CRUD。"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ..vidu import client as vidu_client
from .deps import _configure_vu, err

router = APIRouter()


# ───────────────────────── 动作库 ─────────────────────────

@router.get("/api/actions/libs")
async def actions_libs():
    _configure_vu()                      # 空闲态也要注入 key(否则 _headers KeyError: api_key → 500)
    try:
        return await vidu_client.list_action_libraries()
    except RuntimeError as e:
        raise err(502, str(e)) from e


class LibBody(BaseModel):
    name: str
    description: str = ""


@router.post("/api/actions/libs")
async def actions_libs_create(body: LibBody):
    _configure_vu()
    try:
        return await vidu_client.create_action_library(body.name.strip(), body.description.strip())
    except RuntimeError as e:
        raise err(502, str(e)) from e


@router.delete("/api/actions/libs/{lib_id}")
async def actions_libs_delete(lib_id: str):
    _configure_vu()
    try:
        return await vidu_client.delete_action_library(lib_id)
    except RuntimeError as e:
        raise err(502, str(e)) from e


@router.get("/api/actions/libs/{lib_id}/actions")
async def actions_list(lib_id: str):
    _configure_vu()
    try:
        return await vidu_client.list_actions(lib_id)
    except RuntimeError as e:
        raise err(502, str(e)) from e


class ActionBody(BaseModel):
    name: str
    description: str


@router.post("/api/actions/libs/{lib_id}/actions")
async def actions_create(lib_id: str, body: ActionBody):
    _configure_vu()
    try:
        return await vidu_client.create_action(lib_id, body.name.strip(), body.description.strip())
    except RuntimeError as e:
        raise err(502, str(e)) from e


@router.delete("/api/actions/libs/{lib_id}/actions/{action_id}")
async def actions_delete(lib_id: str, action_id: str):
    _configure_vu()
    try:
        return await vidu_client.delete_action(lib_id, action_id)
    except RuntimeError as e:
        raise err(502, str(e)) from e