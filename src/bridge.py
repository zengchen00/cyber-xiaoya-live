"""FastAPI 桥: 舞台页 + 会话/聊天/点播/设置/动作库 路由。密钥只在本进程, 不下浏览器。

端点一览:
  页面    GET  /stage                     舞台页
  会话    POST /api/live/start            创建组件版会话 + conn_init(可带覆盖参数)
          GET  /api/live/status?since=N   状态 + 增量字幕
          POST /api/live/stop             挂断
          POST /api/interrupt             打断(type7)
  对话    POST /api/chat {content}        用户话 → LLM → TTS → 喂流(自动打断上一轮)
          POST /api/llm/reset             清对话记忆
  开口    POST /api/say {text}            直接开口(TTS)
          POST /api/say/file {file_name}  点播音频目录里的文件
          GET  /api/tts/files             音频目录列表
          POST /api/tts/upload            上传音频文件到点播目录(multipart)
  声音    GET  /api/tts/voices            音色预设列表
          POST /api/tts/voice {name}      热切音色(立即生效, 持久化)
          POST /api/tts/preview {text}    试听(返回 wav, 不进会话)
  设置    GET/POST /api/settings          读取(脱敏)/深合并更新 config.json
          POST /api/settings/reload       外部手改 config.json 后强制重读
  动作库  GET/POST /api/actions/libs      列表/新建; .../actions 列表/新增
  其他    GET  /api/credits               积分余额

2026-12-25 路由拆分: 各域路由在 src/api/ 下(APIRouter 模块), 经 src/api/__init__.py
的 install() 按原注册顺序平铺进 app(保持 len(app.routes)==69); 本文件只做装配:
日志落盘 → engine 实例化与接线 → startup 后台任务 → 页面/静态挂载/中间件。
"""
from __future__ import annotations

import asyncio
import pathlib

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import api as _api
from . import config
from . import logging_setup
from . import dm_router
from . import koubo
from .api import deps
from .api import startup as _startup
from .api.deps import NO_CACHE
from .engine import Engine
from .vidu import client as vidu_client

# 日志落盘(必须在 engine 实例化之前): 事故现场(完整堆栈/断线原因)不再只留在那个
# 最小化的控制台窗口里 → logs/bridge.log, 用 tools/watch-bridge-log.ps1 跟屏看。
LOG_PATH = logging_setup.attach()

ROOT = pathlib.Path(__file__).resolve().parent.parent
STAGE = ROOT / "stage"

app = FastAPI(title="vidu-dh-s2-component")
app.include_router(koubo.router)   # 口播工作台(切分/分段合成/连播)
engine = Engine()
deps.init(engine, LOG_PATH)
koubo.init(engine)
# 动作**真正发出**时的回调(2026-10-16): 手动直发登记改由 engine 回调触发, 而不是
# 在 /api/cmd 里"受理即登记" —— 唱歌窗口内连点会被节流合并, 特效高亮/日志必须反映
# 真正发给 Vidu 的那一条(否则画面亮 10 次、她只做 3 个)。
engine.on_action_fire = dm_router.note_manual

# ── 弹幕→指令 自动触发路由(Stage B): T0本地匹配 / T2编译器 / 确认条 / Top10 ──
async def _fetch_action_names() -> list[str]:
    """dm_router 的动态词表来源: 连线所带动作库(默认自建库)的全部动作名。"""
    deps._configure_vu()
    libs = await vidu_client.list_action_libraries()
    items = libs.get("items") or []
    lib_id = str((config.load().get("action") or {}).get("library_id") or "")
    lib = next((l for l in items if str(l.get("id")) == lib_id), None) or (items[0] if items else {})
    if not lib:
        return []
    acts = await vidu_client.list_actions(str(lib.get("id")))
    return [a.get("name") for a in (acts.get("items") or []) if a.get("name")]

dm_router.init(engine, fetch_names=_fetch_action_names,
               conf_get=lambda: (config.load().get("danmaku_cmd") or {}))


@app.on_event("startup")
async def _dmcmd_startup():
    await dm_router.start()
    asyncio.create_task(_startup._tts_cache_gc_loop())
    asyncio.create_task(_startup._tts_health_loop())
    asyncio.create_task(_startup._credits_loop())          # Vidu 积分轮询(2026-11-01)


print(f"[bridge] BUILD = {engine.BUILD} (进程加载的代码版本; 改代码后必须重启桥才生效)", flush=True)
if LOG_PATH:
    print(f"[bridge] 日志落盘 = {LOG_PATH}", flush=True)


# ───────────────────────── 页面 ─────────────────────────

@app.get("/")
async def index():
    return RedirectResponse("/stage")


@app.get("/stage")
async def stage():
    return FileResponse(STAGE / "index.html", headers=NO_CACHE)


# 2026-12-25 前端拆分: index.html 只留骨架, css/ js/ partials/ 全走静态服务。
# 上面显式的 /stage 路由先注册、优先命中(返回 index.html); /stage/... 子路径落到这个 mount。
# ⚠ 改完本文件必须重启桥才生效(进程加载的是旧代码)。
app.mount("/stage", StaticFiles(directory=STAGE, html=True), name="stage-static")


@app.middleware("http")
async def _stage_no_cache(request, call_next):
    """舞台页的前端资源一律禁缓存: 拆分成几十个小文件后, 改任何一个都要刷新即见。"""
    response = await call_next(request)
    if request.url.path.startswith("/stage"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


# 各域 /api/* 路由按拆分前的注册顺序平铺进来(见 src/api/__init__.py 的说明)。
_api.install(app)


@app.exception_handler(Exception)
async def unhandled(request, exc):  # pragma: no cover
    return JSONResponse(status_code=500, content={"detail": f"{type(exc).__name__}: {exc}"})
