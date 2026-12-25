r"""启动器: 起 uvicorn(默认 127.0.0.1:8795)。默认不自动开浏览器(2026-12-25 用户要求),
需要自动开时加 --browser。

用法(见根目录 启动-组件版DEV.cmd, 在项目根目录):
  .venv\Scripts\python.exe -m src.main [--port 8795] [--host 127.0.0.1] [--browser]
"""
from __future__ import annotations

import argparse
import threading
import time
import webbrowser

# 支持在 IDE 里直接右键 Run src/main.py(脚本模式没有包上下文, 相对导入会炸)。
# 这里补上 sys.path / __package__ / 工作目录, 行为对齐 启动-组件版DEV.cmd。
# 以 python -m src.main 运行时 __package__ == "src", 此分支自动跳过。
if __package__ in (None, ""):
    import os
    import pathlib
    import sys
    _ROOT = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(_ROOT))
    __package__ = "src"
    os.chdir(_ROOT)


def _open_browser_when_ready(url: str, host: str, port: int, timeout_s: float = 60.0) -> None:
    """等桥真正可访问再开浏览器(2026-12-25 用户反馈: 原来固定 1.2s 就弹页面,
    而桥导入要好几秒, 弹出来的是"无法连接")。轮询 /api/health, 通了才弹;
    超时兜底仍弹一次。本地探测不走系统代理。"""
    import socket
    import urllib.request
    probe = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((probe, port), timeout=0.5):
                pass
            with opener.open(f"http://{probe}:{port}/api/health", timeout=2) as r:
                if getattr(r, "status", 200) == 200:
                    break
        except Exception:                                      # noqa: BLE001
            pass
        time.sleep(0.3)
    webbrowser.open(url)


def main() -> int:
    ap = argparse.ArgumentParser(description="Vidu S2 组件版数字人 · 桥")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--browser", action="store_true",
                    help="就绪后自动打开舞台页(默认不开, 自己开)")
    # 兼容旧脚本(start-component-stack.ps1 等)仍传 --no-browser: 现在默认就不开, 此开关为空操作
    ap.add_argument("--no-browser", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()

    from . import config
    conf = config.load()
    port = args.port or int((conf.get("bridge") or {}).get("port", 8795))
    url = f"http://{args.host}:{port}/stage"

    print()
    print("  Vidu S2 组件版数字人(源码 DEV)")
    print(f"  → {url}")
    print(f"  会话端点: https://{(conf.get('vidu') or {}).get('host') or 'api.vidu.cn'}  (组件版 /live/s_avatar/component)")
    print(f"  LLM    : {(conf.get('llm') or {}).get('base_url')}  {(conf.get('llm') or {}).get('model')}")
    tts_config = conf.get("tts") or {}
    _prov = str(tts_config.get("provider") or "omnivoice").strip().lower()
    if _prov in ("say", "macos"):
        print(f"  TTS    : macOS say(本机)  音色={tts_config.get('voice') or tts_config.get('say_voice') or 'Tingting'}")
    elif _prov in ("edge", "edge-tts"):
        print(f"  TTS    : edge-tts(微软在线)  音色={tts_config.get('voice') or tts_config.get('edge_voice') or '晓晓'}")
    elif _prov in ("mlx", "mlx-audio"):
        print(f"  TTS    : MLX OmniVoice(本机 Apple Silicon)  音色={tts_config.get('voice') or 'mlx_default'}")
    elif _prov in ("siliconflow", "cosyvoice", "sf"):
        print(f"  TTS    : siliconflow(CosyVoice2)  音色={tts_config.get('voice') or tts_config.get('sf_voice') or 'bella'}")
    elif _prov in ("bailian", "dashscope", "aliyun", "qwen-tts", "qwen3-tts", "modelstudio"):
        print(f"  TTS    : bailian({tts_config.get('bailian_model') or 'qwen3-tts-flash'})  "
              f"音色={tts_config.get('voice') or tts_config.get('bailian_voice') or 'Cherry'}")
    else:
        print(f"  TTS    : {tts_config.get('omnivoice_base')}  音色={tts_config.get('voice')}")
    print()

    if args.browser and not args.no_browser:
        threading.Thread(target=_open_browser_when_ready,
                         args=(url, args.host, port), daemon=True).start()

    import uvicorn
    from .bridge import app
    uvicorn.run(app, host=args.host, port=port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
