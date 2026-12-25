"""API 层共享依赖: engine 单例引用 + 跨域共用的私有辅助。

engine 由 bridge.py 在 Engine() 实例化之后注入(deps.init); 路由函数必须在**调用时**
取 deps.ENGINE, 不得在 import 时访问(import 阶段它还是 None)。
err/NO_CACHE/_configure_vu/_credits_state 是不变量/原地可变对象, 可直接 from-import。
"""
from __future__ import annotations

import pathlib

from fastapi import HTTPException

from .. import config
from ..vidu import client as vidu_client

# 项目根: 拆分后各模块位于 src/api/ 下, 比原 bridge.py 深一层; 原来用
# __file__.parent.parent 锚定的路径(data/ refs/ audio/)统一改从这里取, 值与原实现等价。
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent

ENGINE = None          # bridge.py 创建 Engine() 后经 init() 注入
LOG_PATH = None        # bridge.py 注入 logging_setup.attach() 的返回值(/api/health 用)


def init(engine, log_path=None) -> None:
    global ENGINE, LOG_PATH
    ENGINE = engine
    LOG_PATH = log_path


def _configure_vu() -> None:
    """把当前配置(含切换后的 key)注入 Vidu 客户端 —— 每次打平台接口前都调,
    空闲态也能查资产/积分, 且 key 切换立即对查询类接口生效。"""
    vidu_client.configure(config.load().get("vidu") or {})


NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate"}


def err(status: int, msg: str) -> HTTPException:
    return HTTPException(status, msg)


# Vidu 积分轮询状态: startup._credits_loop 写, live 开播重置/状态页读(共享同一 dict, 原地改)
_credits_state: dict = {"remain": None, "start": None, "spent": 0, "at": 0.0}