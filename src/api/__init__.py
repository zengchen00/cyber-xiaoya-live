"""API 层: bridge.py 的路由按领域拆成 APIRouter 模块, 在此按原注册顺序装配进 app。

⚠ FastAPI 0.168 的 include_router 每调一次只往 app.routes 追加一个 _IncludedRouter
包装对象(整体懒展开), 而拆分前 61 条 /api/* 路由是 app 上的**独立路由对象**
(len(app.routes)==69)。为保持路由数与注册顺序逐项不变, 这里把各域 router 的路由
**平铺**进 app.router.routes —— 等价于旧版 FastAPI include_router 的展开行为。
koubo 仍走 bridge.py 里原来的 app.include_router(koubo.router)(它本来就是包装对象)。

engine 单例经 deps.init() 由 bridge.py 注入; 路由函数在调用时取 deps.ENGINE。
"""
from __future__ import annotations

from . import (actions, avatars, chat, choreography, danmaku, health, keys,
               live, patrons, personas, settings, tts)

_MODULES = (health, live, chat, danmaku, tts, settings, patrons, choreography,
            personas, actions, avatars, keys)

# 拆分前 bridge.py 里 61 条路由的注册顺序(端点函数名)。Starlette 按注册顺序取首个
# 匹配, 照此平铺保证 app.routes 与拆分前逐项一致; 也兼作完整性校验(缺/多即报错)。
_ORIGINAL_ORDER = [
    "health",
    "live_start", "live_status", "live_stop",
    "record_get", "record_set", "record_fetch",
    "interrupt", "cmd_clear", "cmd_stop", "action_interrupt",
    "chat", "vidu_cmd",
    "dmcmd_toggle", "dmcmd_state", "dmcmd_confirm", "dmcmd_dismiss",
    "llm_reset", "say", "say_file",
    "tts_files", "tts_upload", "tts_import_folder",
    "danmaku", "tts_delete",
    "tts_voices", "tts_set_voice", "tts_preview",
    "settings_get", "settings_post", "settings_reload",
    "patrons_list", "patrons_ids", "patrons_save", "patron_join", "patron_welcome",
    "choreo_get", "choreo_save", "choreo_start", "choreo_stop", "choreo_run_once",
    "personas_list", "personas_select", "personas_save", "personas_delete",
    "actions_libs", "actions_libs_create", "actions_libs_delete",
    "actions_list", "actions_create", "actions_delete",
    "prompt_state", "prompt_op", "refs_list",
    "avatars_list", "avatars_upload", "avatars_use", "avatars_delete",
    "vidu_keys_get", "vidu_keys_post",
    "credits",
]


def install(app) -> None:
    """把各域路由按原注册顺序平铺进 app.router.routes(在页面/静态挂载注册之后调用)。"""
    by_name: dict = {}
    for mod in _MODULES:
        for r in mod.router.routes:
            assert r.name not in by_name, f"路由重名: {r.name}"
            by_name[r.name] = r
    missing = [n for n in _ORIGINAL_ORDER if n not in by_name]
    extra = [n for n in by_name if n not in _ORIGINAL_ORDER]
    assert not missing and not extra, f"路由顺序表不匹配 missing={missing} extra={extra}"
    for n in _ORIGINAL_ORDER:
        r = by_name[n]
        # 与 app.include_router 的生效上下文对齐: 依赖覆盖提供者指向 app
        r.dependency_overrides_provider = app
        app.router.routes.append(r)
    app.router._mark_routes_changed()   # 失效路由缓存(0.168 的懒展开缓存钩子)


__all__ = ["install"]