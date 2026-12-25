"""口播工作台 API 请求体模型(按域聚合; 路由在 __init__.py)。"""
from __future__ import annotations

from pydantic import BaseModel


class SplitBody(BaseModel):
    text: str | None = None
    max_chars: int | None = None


class SegBody(BaseModel):
    id: str
    text: str | None = None


class MergeBody(BaseModel):
    ids: list[str]


class SplitSegBody(BaseModel):
    id: str
    pos: int


class TakeBody(BaseModel):
    id: str
    take: int


class PlayBody(BaseModel):
    id: str | None = None
    gap: float = 0.0


class TtsAllBody(BaseModel):
    only_missing: bool = True
