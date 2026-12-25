"""dm_router — 弹幕→指令 自动触发路由(Stage B, 2026-10-12 用户拍板)。

漏斗:
  T0 本地匹配  归一化(去称呼/请求壳/量词/语气词) + 别名表 → 动作名命中, 零 token 零延迟
  预筛        启发式判断弹幕"像不像指令", 不过的不花 T2
  T2 编译器    独立 LLM 调用(无历史, flash+thinking disabled, 纯 JSON): 槽位白名单
              (吃X/喝X/拿出X + 外表封闭集) + 红线正则双重拦截 → fire|none|deny
  模式(用户定稿) off=纯手点 | confirm=T0直发+T2结果进确认条 | auto=T2结果也直发
  护栏        全局冷却(cooldown_s, 仅自动触发), 红线, 疑似队列(确认条, 180s 过期)
  Top10       触发即计数, 按天分桶落盘 tools/dm-stats.json, 排序取近 1 天(1 天滚动)

铁律: 指令静默不出声、不进对话记忆; 主聊天 LLM 永远看不到本模块的任何调用;
     T2 与聊天是两个独立调用, prompt cache 按前缀各存各份互不干扰。


按领域拆分为包(matching/compiler/pipeline/queue), 此处保留单例与模块级直通,
桥仍以 dm_router.xxx 调用, 行为不变。
"""
from .constants import (ALIAS_PATH, AUTO_SOURCES, CALL_RE, FILTER_PATH,
                        MANUAL_SOURCES, PREFILTER_WORDS, PREFIXES, REDLINE_RES,
                        ROOT, SEQ_RE, SHELL_RE, STATIC_NAMES, STATS_PATH,
                        TAIL_WORDS, log_timestamp)
from .core import DanmakuRouter

__all__ = ["DanmakuRouter", "router",
           "ALIAS_PATH", "AUTO_SOURCES", "CALL_RE", "FILTER_PATH",
           "MANUAL_SOURCES", "PREFILTER_WORDS", "PREFIXES", "REDLINE_RES",
           "ROOT", "SEQ_RE", "SHELL_RE", "STATIC_NAMES", "STATS_PATH",
           "TAIL_WORDS", "log_timestamp",
           "init", "start", "enqueue", "note_manual", "looks_like_cmd",
           "count", "state", "cmd_feed", "set_config", "confirm", "dismiss"]

router = DanmakuRouter()

# ── 模块级直通(桥以 dm_router.xxx 调用) ──
def init(*args, **kwargs):                           # noqa: ANN002, ANN003
    router.init(*args, **kwargs)


async def start() -> None:
    await router.start()


def enqueue(nick: str, content: str) -> None:
    router.enqueue(nick, content)


def note_manual(text: str) -> None:
    router.note_manual(text)


def looks_like_cmd(content: str) -> bool:
    """零成本判定"这条弹幕是不是动作指令"(播报通道不念动作类弹幕用)。
    ⚠ 2026-10-20 踩过: 只在类里加了方法、忘了这个模块级直通 →
      桥调用时 AttributeError 被 except 吞掉, answer_only 永远是 False。"""
    return router.looks_like_cmd(content)


def count(cmd: str) -> None:
    router.count(cmd)


def state() -> dict:
    return router.state()


def cmd_feed() -> dict:
    """指令流水(舞台页"动作指令"特效): {"last": 最近执行, "recent": 最近 24 条}。"""
    return router.cmd_feed()


def set_config(enabled: bool | None = None, mode: str | None = None) -> dict:
    return router.set_config(enabled, mode)


def confirm(item_id: int) -> bool:
    return router.confirm(item_id)


def dismiss(item_id: int) -> bool:
    return router.dismiss(item_id)
