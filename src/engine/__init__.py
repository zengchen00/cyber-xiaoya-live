"""引擎包: 组件版会话生命周期 + 说话管线。Engine 按领域拆分, 此处统一导出。"""
from .core import Engine

BUILD = Engine.BUILD
__all__ = ["BUILD", "Engine"]
