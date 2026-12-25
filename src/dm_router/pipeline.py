"""单条处理漏斗 + 触发出口(冷却/登记/回调) + 确认条。

DanmakuRouter 的领域组成部分(mixin): 共享状态在 core.DanmakuRouter.__init__,
方法体自原 src/dm_router.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio


from .constants import (MANUAL_SOURCES, SHELL_RE, _now, log_timestamp)


class PipelineMixin:

    # 2026-10-20 用户要求: 画面右侧那圈"动作指令"特效是给**观众**看的 —— 只该滚观众自己发的弹幕
    # 被翻译成指令、然后被选中的过程。手动点的快捷指令、🎲 随机表演的动作、以及程序直接发给 Vidu
    # 的东西都**不该出现在上面**(观众会以为是自己发的)。
    _FEED_HIDDEN_SOURCES = ("manual", "random")

    def _feed_add(self, kind: str, text: str, name: str = "", source: str = "") -> None:
        """记一条指令流水。kind: cand(提取出的候选) / fire(已执行) / suggest(进确认条) / deny(红线拒绝)。
        只做记账, 任何异常都不影响主链路。"""
        try:
            if str(source or "").lower() in self._FEED_HIDDEN_SOURCES:
                return                      # 手点/随机表演: 不进特效

            item = {"kind": kind, "text": (text or "").strip()[:24],
                    "name": (name or "").strip()[:24], "source": source,
                    "ts": round(_now(), 2)}
            self._cmd_feed.append(item)
            if kind == "fire":
                self._last_cmd = dict(item)
        except Exception:                            # noqa: BLE001
            pass

    def cmd_feed(self) -> dict:
        """给舞台页特效用: {"last": 最近执行的动作, "recent": 指令流水}。"""
        try:
            return {"last": dict(self._last_cmd), "recent": list(self._cmd_feed)}
        except Exception:                            # noqa: BLE001
            return {"last": {}, "recent": []}

    def _cooled(self) -> bool:
        cd = self._config()["cooldown_s"]
        return (_now() - self._last_fire) >= cd

    async def do_fire(self, text: str, source: str, user: str = "") -> bool:
        # 48 字上限(2026-10-19): 复合指令「先戴上墨镜，然后涂口红」要留得下, 原来切 24 会截断
        text = (text or "").strip()[:48]
        if not text:
            return False
        # 🚫 黑名单最先判(2026-10-20): 「站起来」这类不管从 T0/T2/复合/确认条来, 一律不进 Vidu
        if (bw := self.blocked(text, source)) or self.blocked(self._normalize(text), source):
            self._feed_add("blocked", text, "", source)
            print(f"[dmcmd {log_timestamp()}] 🚫 动作已屏蔽({source}): '{text}' ← 黑名单 '{bw or text}'", flush=True)
            return False
        if (hit := self._redlined(text)) or self._redlined(self._normalize(text)):
            self._feed_add("blocked", text, "", source)
            print(f"[dmcmd {log_timestamp()}] 红线拦截({source}): '{text}' ← 命中 '{hit}'", flush=True)
            return False
        canon = self.canonical(text)
        # ⭐ 同动作递增窗口(2026-10-13 引入, 2026-10-14 用户拍板收紧)——
        #    逐动作记账(中间插别的动作也绕不过), 窗口随次数递增, 取值来自
        #    config danmaku_cmd.same_action_windows(默认 [12, 60, 180] 秒):
        #    第 1-2 次 12s → 第 3-5 次 60s → 之后 180s。只限自动源; 手动永久豁免。
        if source not in MANUAL_SOURCES:
            n = int(self._fire_count.get(canon, 0))
            w = self._config()["same_action_windows"]
            win = w[0] if n < 2 else (w[1] if n < 5 else w[2])
            if (_now() - float(self._fire_hist.get(canon, 0))) < win:
                self._feed_add("blocked", text, canon, source)
                print(f"[dmcmd] 同动作 {win}s 窗口不重复自动触发({source}, 本场第{n}次): '{text}'",
                      flush=True)
                return False
        if source not in MANUAL_SOURCES and not self._cooled():
            self._feed_add("blocked", text, canon, source)
            print(f"[dmcmd {log_timestamp()}] 冷却中丢弃({source}): '{text}'", flush=True)
            return False
        try:
            await self.engine.cmd(text, source, user=user)      # 带上来源: t0/t0c/t0p/t2/trust/confirm 一眼可查
        except Exception as e:                       # noqa: BLE001
            self._feed_add("blocked", text, canon, source)
            print(f"[dmcmd] 发送失败({source}) '{text}': {e}", flush=True)
            return False
        self._last_fire = _now()
        self._last_fired_text = canon
        self._fire_hist[canon] = self._last_fire
        self._fire_count[canon] = int(self._fire_count.get(canon, 0)) + 1
        self.count(text)
        self._feed_add("fire", text, canon, source)      # 特效: 高亮放大 + 小礼花
        print(f"[dmcmd {log_timestamp()}] ✅ 触发({source}): {text}", flush=True)
        return True

    def fire_async(self, text: str, source: str, user: str = "") -> None:
        asyncio.get_event_loop().create_task(self.do_fire(text, source, user))

    def note_manual(self, text: str) -> None:
        """手动手点/直发成功后的登记(桥 /api/cmd 调用)。

        ⭐ 2026-10-14 用户纠偏: **手动指令不参与任何时间闸门记账** —— 之前这里会写
        `_last_fire`(启动 5s 全局冷却) 和 `_fire_count`(累加次数→把该动作推进 60s/180s 高档),
        结果"手动点的动作反而给它自己招来冷却": 日志实锤 `冷却中丢弃(t0): 张开双臂求抱抱`、
        `同动作 180s 窗口…本场第9次: 对镜头比心`(第 9 次里含手点)。

        现在: 手动 = 直通且在自动闸门眼里"不存在" ——
        · 不写 `_last_fire`  → 不启动全局冷却(你点完, 自动路径照样能立刻做别的)
        · 不写 `_fire_hist`  → 不产生逐动作窗口
        · 不累加 `_fire_count` → 不会把手动点击算成"本场第 N 次"而升级窗口档位
        只保留 `_last_fired_text`: 让确认条"刚做过 90s 不重复问"仍然生效(避免同一动作反复弹确认条)。
        """
        canon = self.canonical(text)
        if canon:
            self._last_fired_text = canon
            self._feed_add("fire", text, canon, "manual")   # 手点也让特效亮一下
            print(f"[dmcmd {log_timestamp()}] 🖐 手动直发(不入冷却/不升级窗口): {canon}", flush=True)

    async def _process_one(self, nick: str, content: str, allow_t2: bool = True) -> tuple[str, bool]:
        """单条弹幕走完整漏斗。返回 (状态, 是否消耗了 T2)。

        顺序(2026-10-19 用户三条反馈后):
          红线整句 → ① 复合指令直通 → ② 道具玩具包装 → 预筛 → T0 → (可选) T2
        状态: fire / deny / blocked / none(闲聊) / defer(排队等下一拍的 T2 预算)。
        """
        content = (content or "").strip()
        if not content:
            return ("empty", False)
        # 0a) 🚫 动作黑名单(2026-10-20): 「站起来」这类整句直接挡, 连复合/道具都不必再判
        if (bw := self.blocked(content, "t0")):
            self._feed_add("blocked", content, "", "t0")
            print(f"[dmcmd {log_timestamp()}] 🚫 动作已屏蔽: '{content[:30]}' ← 黑名单 '{bw}'", flush=True)
            return ("blocked", False)
        # 0) 红线先挡整句(真实暴力/政治/脱衣类): 后面的包装/编译都不必再猜
        if (hit := self._redlined(content)):
            self._feed_add("blocked", content, "", "t0")
            print(f"[dmcmd] 红线拦截: '{content[:30]}' ← 命中 '{hit}'", flush=True)
            return ("blocked", False)
        # ① 复合指令: 「先戴上墨镜，然后涂口红」→ 整句原样交给 Vidu
        comp = self.composite(content)
        if comp:
            await self.do_fire(comp, "t0c", nick)
            return ("fire", False)
        # ② 道具玩具包装: 「拿出AK47」→「拿出玩具AK47」
        toy = self._prop_rewrite(content)
        if toy:
            await self.do_fire(toy, "t0p", nick)
            return ("fire", False)
        # T0 兜底复查: 上一拍因冷却转成闲聊的, 这一拍直接命中
        hit = self.match(content)
        if hit:
            await self.do_fire(hit, "t0", nick)
            return ("fire", False)
        # 预筛: 不像指令就当闲聊, 不花 T2
        # ⚠ 2026-10-19 把这步挪到 T0 **之后**: T0 免费且更准, 而"比个心/歪头笑"这类
        #   说法并不含预筛词表里的字面词, 先预筛会把它们误判成闲聊丢掉。
        if not any(w in content for w in self._prefilter_words()) and not SHELL_RE.search(content):
            return ("none", False)
        if not allow_t2:
            return ("defer", False)
        res = await self._t2(content)
        if not isinstance(res, dict):
            return ("none", True)
        result = (res.get("result") or "").strip().lower()
        if result == "deny":
            self._feed_add("deny", content, "", "t2")
            print(f"[dmcmd] T2 拒绝: '{content[:30]}' ({res.get('reason', '')})", flush=True)
            return ("deny", True)
        if result != "fire":
            return ("none", True)
        text = (res.get("text") or "").strip()[:48]
        # T2 产物也过一遍玩具包装(模型偶尔直接给「拿出AK47」)
        if (toy2 := self._prop_rewrite(text)):
            text = toy2
        if not text or self._redlined(text) or self._redlined(self._normalize(text)):
            print(f"[dmcmd] T2 产物异常/触红线: '{text[:30]}'", flush=True)
            return ("blocked", True)
        # 确认模式: T2 产物一律进确认条(2026-10-13 用户纠偏: 曾把"命中已知动作
        # 就直发(t2k)"打开导致几乎不弹确认, 已回退)。防刷屏由 suggest() 的
        # 合并×N / 限速 / 刚做过抑制 / 信任学习 / 递增窗口负责, 不靠"少问"。
        canon = self.canonical(text)
        if self._config()["mode"] == "confirm":
            self.suggest(nick, content, canon, "T2")
        else:
            await self.do_fire(canon, "t2", nick)
        return ("fire", True)

    # ──────────── 确认队列(确认条): 合并重复 + 信任学习, 少打扰 ────────────

    def suggest(self, nick: str, content: str, text: str, source: str) -> int:
        """进确认条(已归一化的 canonical 文本)。防刷屏四道闸:
        ①信任(确认过≥2次→直接做) ②刚做过(90s 同动作不问) ③同文本合并×N
        ④新建议限速(6s 一条)。返回 item id(0=没进队列)。"""
        text = (text or "").strip()[:24]
        if not text:
            return 0
        canon = self.canonical(text) or text
        now = _now()
        # ① 信任学习: 同一条指令确认过 ≥2 次 → 以后自动执行, 不再问
        if self._trusted.get(canon, 0) >= 2:
            print(f"[dmcmd] 信任直发(确认×{self._trusted[canon]}): {canon}", flush=True)
            self.fire_async(canon, "trust")
            return 0
        # ② 刚做过: 同动作 90s 内不重复问
        if canon == self._last_fired_text and now - self._last_fire < 90:
            print(f"[dmcmd] 刚做过 '{canon}', 跳过确认", flush=True)
            return 0
        # ③ 同文本/同弹幕已有待确认 → 合并计数, 不新增条目
        for p in self._prune_pending():
            if p.get("key") == canon or p.get("content") == (content or "")[:40]:
                p["count"] = int(p.get("count", 1)) + 1
                p["ts"] = now
                if nick:
                    p["nick"] = nick
                print(f"[dmcmd] 合并确认 ×{p['count']}: '{canon}'", flush=True)
                return p["id"]
        # ④ 新建议限速: 6s 内最多 1 条新的
        if now - self._last_suggest < 6:
            print(f"[dmcmd] 新建议限速丢弃: '{canon}'", flush=True)
            return 0
        self._last_suggest = now
        item = {"id": self._next_id, "nick": nick or "观众", "content": (content or "")[:40],
                "text": canon, "key": canon, "count": 1, "source": source, "ts": now}
        self._next_id += 1
        self._pending.append(item)
        self._pending = self._pending[-6:]
        self._feed_add("suggest", canon, canon, source)   # 特效: 进确认条也算"提取出的指令"
        print(f"[dmcmd] 待确认: '{content}' → {canon}", flush=True)
        return item["id"]

    def _prune_pending(self) -> list[dict]:
        now = _now()
        self._pending = [p for p in self._pending if now - p["ts"] < 180]
        return self._pending

    def confirm(self, item_id: int) -> bool:
        item = next((p for p in self._prune_pending() if p["id"] == item_id), None)
        if not item:
            return False
        self._pending = [p for p in self._pending if p["id"] != item_id]
        canon = item.get("key") or item["text"]
        self._trusted[canon] = int(self._trusted.get(canon, 0)) + 1
        self._dirty = True                     # 信任计数随 stats 落盘(30s 合并写)
        self.fire_async(canon, "confirm")
        return True

    def dismiss(self, item_id: int) -> bool:
        before = len(self._pending)
        self._pending = [p for p in self._prune_pending() if p["id"] != item_id]
        return len(self._pending) < before
