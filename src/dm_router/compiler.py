"""T2 编译器: 独立 LLM 调用, 槽位白名单 + 红线双重拦截。

DanmakuRouter 的领域组成部分(mixin): 共享状态在 core.DanmakuRouter.__init__,
方法体自原 src/dm_router.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import json
import re

import httpx

from .constants import (STATIC_NAMES, _VERIFY)


class CompilerMixin:

    # ──────────── T2 编译器 ────────────

    def _compiler_prompt(self) -> str:
        names = "\n".join("- " + n for n in sorted(self._names)) or "- (清单未加载)"
        static = "/".join(STATIC_NAMES)
        return (
            "你是直播间弹幕指令编译器。观众给一位坐姿女主播发弹幕, 你判断弹幕是否在请求她做动作,"
            "并把它编译成简短动作指令。\n"
            "【已知动作清单】\n" + names + "\n"
            "【规则】\n"
            '1. 弹幕意图对应清单里某条动作 → {"result":"fire","text":"清单原文"}\n'
            '2. 想吃东西/喝东西/拿出某样日常安全物品且清单里没有 → {"result":"fire","text":"吃哈密瓜"}'
            "(新短语≤10字, 动词开头: 吃/喝/拿出)\n"
            '2b. 道具/器械类(枪、刀、火箭筒之类)一律写成「拿出一把迷你玩具X」, 例: {"result":"fire","text":"拿出一把迷你玩具AK47"}\n'
            '2c. 一句里要求**连着做 2-3 个动作**(先…然后…再…) → 把每个动作中文逗号连起来原样输出,'
            ' 例: {"result":"fire","text":"先戴上墨镜，然后涂口红"}, 超过 3 个只取前 3 个\n'
            '3. 发型/外表类意图 → 只准输出这些固定短语之一: ' + static + " → fire\n"
            '4. 其他肢体/表情类意图但清单里没有对应动作 → {"result":"none"}\n'
            '5. 脱衣/换衣/泳装/暴露/色情/低俗/政治/赌博/违禁/真实暴力(打人、杀人) → '
            '{"result":"deny","reason":"≤10字"}\n'
            '6. 闲聊/提问/夸奖/评价/吐槽(如"唱歌真好听""你跳舞真好看""这个吃水果不太行")'
            '不是动作请求 → {"result":"none"}\n'
            "只输出一行 JSON, 不要解释, 不要 markdown。"
        )

    async def _t2(self, content: str) -> dict | None:
        llm = {}
        try:
            from .. import config          # 延迟导入, 便于离线单测
            llm = config.load().get("llm") or {}
        except Exception:
            pass
        from ..llm import resolve_key, default_base, default_model, thinking_extra
        key = resolve_key(llm)
        if not key:
            print("[dmcmd] T2 跳过: 无 LLM key", flush=True)
            return None
        base = (llm.get("base_url") or default_base(llm)).rstrip("/")
        body = {
            "model": llm.get("model") or default_model(llm),
            "messages": [{"role": "system", "content": self._compiler_prompt()},
                         {"role": "user", "content": (content or "")[:200]}],
            "stream": False, "temperature": 0.2, "max_tokens": 200,
            **thinking_extra(llm, enabled=False),
        }
        async with self._t2_sem:
            async with httpx.AsyncClient(verify=_VERIFY, timeout=httpx.Timeout(25.0)) as cli:
                r = await cli.post(base + "/chat/completions",
                                   headers={"Authorization": f"Bearer {key}",
                                            "Content-Type": "application/json"},
                                   json=body)
        if r.status_code >= 400:
            print(f"[dmcmd] T2 HTTP {r.status_code}: {r.text[:200]}", flush=True)
            return None
        content_out = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        content_out = re.sub(r"```(json)?|```", "", content_out).strip()
        try:
            return json.loads(content_out)
        except Exception:
            m = re.search(r"\{.*\}", content_out, re.S)
            if m:
                try:
                    return json.loads(m.group(0))
                except Exception:
                    return None
            return None
