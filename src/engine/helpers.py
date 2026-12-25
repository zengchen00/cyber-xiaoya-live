"""引擎通用小工具: 项目根目录 / nonce 后缀 / 日志时间戳 / JSON 截断。"""
from __future__ import annotations

import pathlib
import time

# 项目根目录: 本文件在 src/engine/helpers.py, 上溯三级才是根。
# 引擎包内定位项目资源(tools/data/audio/logs/recordings)一律用这个常量,
# 不要各自写 __file__ 相对路径 —— 文件移动层级时极易指错(拆分时已踩过一次)。
PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent



def nonce_suffix() -> str:
    return str(time.time_ns() % 10**10)



def log_timestamp() -> str:
    """日志前缀时间戳: bridge.log 里的 app 行原本没有时间, 排查"什么时候不说话"极度费劲。"""
    return time.strftime("%H:%M:%S ")



def json_truncate(obj, n: int = 200) -> str:
    try:
        import json as _json
        return _json.dumps(obj, ensure_ascii=False)[:n]
    except Exception:
        return str(obj)[:n]
