"""动作指令调度: type9 直发/节流合并/黑名单/手动日志。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import json
import time


from .. import config as appconf
from .helpers import PROJECT_ROOT, _ts



class ActionMixin:

    # ── 动作指令调度器(2026-10-16): 唱歌窗口节流 + 最新优先合并 ──

    # ── 🚫 动作黑名单(2026-10-20 用户要求屏蔽"站起来"这类) ──
    # 与 dm_router 共用同一份 tools/dm-filter.json 的 block_commands; 按 mtime 热读,
    # 改文件不用重启桥。这里拦的是**手动路径**(面板手点/直发输入框/随机表演)。
    _BLOCK_CACHE: dict = {"mtime": -1.0, "words": []}

    def _block_exempt_sources(self) -> list[str]:
        """哪些来源豁免词表过滤(2026-11-01 用户拍板): 你本人发起的通道不过滤。
        红线(政治/色情/暴力)不在词表里, 仍然照拦。"""
        fp = PROJECT_ROOT / "tools" / "dm-filter.json"
        try:
            d = json.loads(fp.read_text(encoding="utf-8"))
            b = d.get("block_commands") or {}
            return [str(x).lower() for x in (b.get("exempt_sources") or [])]
        except Exception:                                # noqa: BLE001
            return ["manual", "confirm", "vip", "choreo"]

    def _block_words(self) -> tuple[list[str], list[str]]:
        """返回 (全来源都拦, 只拦弹幕自动触发的)。
        全来源 = 站起来/腿这类(安全问题); 只管自动 = 舌头类(别被观众带节奏, 手点照做)。"""
        fp = PROJECT_ROOT / "tools" / "dm-filter.json"
        try:
            m = fp.stat().st_mtime
        except OSError:
            return ([], [])
        c = self._BLOCK_CACHE
        if c["mtime"] != m:
            allw: list[str] = []
            autow: list[str] = []
            try:
                d = json.loads(fp.read_text(encoding="utf-8"))
                b = d.get("block_commands") or {}
                if b.get("enabled", True):
                    allw = [str(w) for w in (b.get("words") or []) if str(w).strip()]
                    autow = [str(w) for w in (b.get("auto_only_words") or []) if str(w).strip()]
            except Exception:                                # noqa: BLE001
                allw, autow = [], []
            c["mtime"], c["words"] = m, allw
            c["auto"] = autow
        return (c["words"], c.get("auto") or [])

    def _blocked_cmd(self, text: str, source: str = "manual") -> str | None:
        """source: manual/random(用户发起) 只受"全来源"清单约束;
        auto(弹幕自动) 还受 auto_only_words 约束。"""
        t = (text or "").strip()
        if not t:
            return None
        _src = str(source or "").lower()
        if _src in self._block_exempt_sources():
            return None
        allw, autow = self._block_words()
        for w in allw:
            if w in t:
                return w
        if str(source or "").lower() not in ("manual", "confirm", "random"):
            for w in autow:
                if w in t:
                    return w
        return None

    def _act_cfg(self) -> dict:
        """动作调度参数(2026-10-19 改为按动作区分)。
        ⚠ 走 appconf.load()(带缓存) → 改完要 POST /api/settings/reload 才热生效。"""
        try:
            a = appconf.load().get("action") or {}
        except Exception:                                        # noqa: BLE001
            a = {}

        def _f(key: str, default: float) -> float:
            try:
                return max(0.0, float(a.get(key, default)))
            except Exception:                                    # noqa: BLE001
                return default

        try:
            qmax = max(1, int(a.get("act_queue_max", 3)))
        except Exception:                                        # noqa: BLE001
            qmax = 3
        return {"manual_speaking_guard": bool(a.get("manual_speaking_guard", False)),
                "different": _f("action_gap_s", 2.0),
                "same": _f("same_action_gap_s", 8.0),
                "song": _f("song_action_gap_s", 6.0),
                # 2026-10-20 用户反馈"手点也有冷却": 手点/直发单独一套, 默认几乎不挡
                "manual": _f("manual_action_gap_s", 0.0),
                "manual_same": _f("manual_same_action_gap_s", 2.0),
                "qmax": qmax}

    @staticmethod
    def _act_prio(source: str) -> int:
        """动作来源优先级(2026-11-01 用户拍板):
        vip(99钻贵宾,3) > manual(手点/直发,2) > choreo(编排,1) > 弹幕/t0/t2/auto(0)。
        数值大的先发; 同优先级保持到达顺序(FIFO)。"""
        s = str(source or "").lower()
        if s == "vip":
            return 3
        if s == "manual":
            return 2
        if s == "choreo":
            return 1
        return 0

    def _act_gap_for(self, text: str, source: str = "auto") -> float:
        """这条动作要等多久(秒)。
        ⭐ 2026-10-20: **手点/直发(manual)单独一套间隔**(默认 换动作 0s / 同动作 2s),
        因为用户测试和直播手点时"点了没反应"体验很差; 弹幕自动触发仍走 2s/8s。"""
        c = self._act_cfg()
        same = (text or "").strip() == (self._act_last_text or "").strip() and bool(self._act_last_text)
        # 2026-10-28 用户要求"打字直发/手点快捷指令不受任何冷却限制":
        # 手动源**连唱歌窗口的 6s 闸门也跳过** —— 点了就立刻发, 不再排队。
        if str(source or "").lower() == "manual":
            gap = c["manual_same"] if same else c["manual"]
            # 2026-10-29 合并口播分支时保留的可选保护(默认关):
            # 口播分支实测「朗读中连点手点动作」会把 Vidu 动作队列塞满 → 卡在同一个动作上。
            # 主线 2026-10-28 定的是手动完全免冷却, 所以这里默认不生效, 需要时打开
            # action.manual_speaking_guard = true。
            if bool(c.get("manual_speaking_guard")) and getattr(self, "speaking_text", ""):
                gap = max(gap, c["same"] if same else max(2.0, c["different"]))
            return gap
        if self._song_playing:
            return c["song"]
        return c["same"] if same else c["different"]

    def _act_gap(self) -> float:
        """兼容旧调用: 当前待发动作的最小间隔(没有待发就用"不同动作"档)。"""
        if not self._act_q:
            return 0.0
        _p, _t, _s = self._act_q[0]
        return self._act_gap_for(_t, _s)

    async def _act_send(self, text: str, source: str) -> None:
        """动作的**唯一出口**(type9): 发送 + 记时刻 + 回调登记。
        手动源(source="manual")发出后回调 on_action_fire —— 特效高亮/日志要反映
        "真正发出去的那一条", 而不是被节流延后/丢弃的中间点击。"""
        try:
            await self.sig.send_input_text(text)
        except Exception as e:  # noqa: BLE001
            self._log_exc("cmd 直发 Vidu", e)
            raise RuntimeError("指令发送失败: 会话可能刚断开") from e
        self._act_last = asyncio.get_running_loop().time()
        self._act_last_text = (text or "").strip()
        if source == "manual" and callable(self.on_action_fire):
            try:
                self.on_action_fire(text)
            except Exception as e:  # noqa: BLE001
                print(f"[dmcmd] ⚠ on_action_fire 回调异常: {e}", flush=True)

    async def _act_drain(self) -> None:
        """按**到达顺序**补发队列里的动作(2026-10-19): 每条各自算间隔(同动作 8s /
        不同动作 2s / 唱歌 6s), 队列为空才退出。分片睡(0.25s)以便歌一结束立刻续上。"""
        try:
            loop = asyncio.get_running_loop()
            while self._act_q:
                # 队列按优先级降序维护(插入时排好), 头部就是最该先发的
                _prio, text, source = self._act_q[0]
                wait = self._act_last + self._act_gap_for(text, source) - loop.time()
                if wait > 0:
                    await asyncio.sleep(min(wait, 0.25))       # 分片睡: 歌一结束立刻补发
                    continue
                self._act_q.popleft()
                if (bw := self._blocked_cmd(text, source)):
                    print(f"[dmcmd] 🚫 队列里这条已屏蔽, 丢弃: {text} ← '{bw}'", flush=True)
                    continue
                if not self._ws_ok():
                    print(f"[dmcmd] ⏳ 队列动作丢弃(连线已结束): {text}", flush=True)
                    self._act_q.clear()
                    return
                try:
                    await self._act_send(text, source)
                except Exception:                             # noqa: BLE001
                    self._act_q.clear()                       # 已记异常日志, 不再重试
                    return
                print(f"[dmcmd] ⏳ 顺序补发(队列剩 {len(self._act_q)}): {text}", flush=True)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self._log_exc("动作调度器", e)

    async def cmd(self, text: str, source: str = "auto", user: str = "") -> dict:
        """快捷指令直通 Vidu(type9 input_transcription): 不经 LLM、不经 TTS、不经队列——
        动作匹配在 Vidu 侧, 她只做动作不出声(用户 2026-10-11 拍板: 指令不让 LLM 知道)。
        与 chat() 的区别: chat=对话(LLM 回答并说话), cmd=纯动作指令。

        ⭐ 2026-10-16: 增加动作调度(见 _act_gap_for/_act_drain)。
        ⭐ 2026-10-19 用户实测反馈改造: 原来是"全局 4s + 只留最新一条"——但观众看到的
           自然演出恰恰是「别头发」2 秒后接「凑近看弹幕」这种**不同动作连做**; 而同一动作
           反复做才机器人。现在:
             · 不同动作 → action_gap_s(默认 2s), 按顺序执行(队列 FIFO, 最多 act_queue_max 条)
             · 同一动作 → same_action_gap_s(默认 8s)
             · 唱歌窗口 → song_action_gap_s(默认 6s)
           `deferred=True` 表示已排队(桥会如实回给前端), 不是丢了。"""
        if not self._ws_ok():
            raise RuntimeError("没有进行中的会话")
        text = (text or "").strip()
        if not text:
            raise RuntimeError("text 为空")
        if (bw := self._blocked_cmd(text, source)):
            print(f"[dmcmd] 🚫 已屏蔽的动作(不入 Vidu): {text} ← '{bw}'", flush=True)
            raise RuntimeError(f"这个动作已被屏蔽（命中黑名单「{bw}」）")
        # source="random"(随机表演): **不出现在字幕流/特效里**(用户 2026-10-17 要求) ——
        # 观众不该看到一串随机动作名; 日志仍留一行便于排查。
        if source == "random":
            print(f"[dmcmd] 🎲 随机表演: {text}", flush=True)
        else:
            self.tr_add("user", text)
        # ── 2026-11-01 优先级(用户拍板) ──
        # ① 本场贵宾(送过 >99 钻)的弹幕动作 → 升级为 vip 源(直发, 最高优先级)
        _src = str(source or "").lower()
        if user and _src not in ("manual", "vip") and self._is_vip(user):
            print(f"[vip] 贵宾 {user} 的弹幕动作升到最高优先: {text}", flush=True)
            _src = source = "vip"
        # 2026-11-01 修正: 原来"编排运行中就丢弃弹幕动作" → 实战里观众点的动作全没了。
        # 改成默认**排队**(编排仍在跑, 弹幕动作插在队列里等空档); 想要纯独占再打开
        # action.choreo_drop_danmaku=true。
        if self._choreo_enabled and _src in ("t0", "t2", "auto", "confirm", "random"):
            try:
                _drop = bool((appconf.load().get("action") or {}).get("choreo_drop_danmaku", False))
            except Exception:                        # noqa: BLE001
                _drop = False
            if _drop:
                print(f"[dmcmd {_ts()}] ⏭ 编排进行中, 丢弃{_src}动作: {text}", flush=True)
                return {"ok": True, "deferred": False, "dropped": "choreo_running"}
            print(f"[dmcmd {_ts()}] ⏳ 编排进行中, 弹幕动作排队: {text}", flush=True)
        # ② 99钻贵宾动作: 最高优先级, **直接发**(绕过队列), 并让编排暂停等它演完
        if _src == "vip":
            try:
                await self._act_send(text, "vip")
            except Exception as e:                       # noqa: BLE001
                raise RuntimeError(f"贵宾动作发送失败: {e}") from e
            self._choreo_pause(4.5)
            print(f"[dmcmd {_ts()}] ⭐ 贵宾动作直发(编排暂停 4.5s): {text}", flush=True)
            return {"ok": True, "deferred": False, "vip": True}
        cfg = self._act_cfg()
        gap = self._act_gap_for(text, source)
        if gap > 0 and (asyncio.get_running_loop().time() - self._act_last) < gap:
            q = self._act_q
            _pr = self._act_prio(source)
            if any(t == text for _p, t, _s in q):
                print(f"[dmcmd] ⏳ 队列里已有同一动作, 不重复排: {text}", flush=True)
            else:
                if len(q) >= cfg["qmax"]:
                    old = q.pop()                      # 队列按优先级降序, 尾部最不重要
                    self._act_dropped += 1
                    print(f"[dmcmd] ⏳ 队列满({cfg['qmax']}), 丢最不重要 '{old[1]}' → 排入 '{text}'",
                          flush=True)
                # 按优先级插入(同级 FIFO): 插到所有 prio >= 自己的元素之后
                pos = len(q)
                for i, (pp, _t, _s) in enumerate(q):
                    if pp < _pr:
                        pos = i
                        break
                q.insert(pos, (_pr, text, source))
                self._act_merged += 1
                why = "唱歌中" if self._song_playing else ("同动作" if gap == cfg["same"] else "换动作")
                print(f"[dmcmd] ⏳ 动作排队({gap:.0f}s·{why}, 队列 {len(q)}): {text}", flush=True)
            if self._act_task is None or self._act_task.done():
                self._act_task = asyncio.create_task(self._act_drain())
            return {"ok": True, "deferred": True, "gap_s": round(gap, 1),
                    "queued": len(q), "merged": self._act_merged}
        await self._act_send(text, source)
        if str(source or "").lower() == "manual":
            _now = time.time()
            _prev = self.manual_sends[-1][0] if self.manual_sends else 0.0
            self.manual_sends.append((_now, text))
            self._manual_log_write(text)
            print(f"[dmcmd] 🖐 手动直发完成 +{(_now - _prev) * 1000:.0f}ms(距上次手点): {text}",
                  flush=True)
        return {"ok": True, "deferred": False}

    async def act_interrupt(self) -> dict:
        """⏹ 中断当前动作（2026-10-28 用户点单）。

        能做的三件事：
          · 清空**尚未发出**的动作队列（cmd() 里按 action_gap 排队的那部分）
          · 取消排队调度任务
          · (2026-10-29 起) **不再**停音频 —— 只清动作队列; 要停话用「🔇 打断」
        ⚠ 已经在 Vidu 侧开始播放的动作**无法撤回**（协议没有"停止动作"信号），
          只能等它演完；所以按钮的真实效果就是"别再往下排了"。
        """
        n = len(self._act_q)
        self._act_q.clear()
        if self._act_task is not None and not self._act_task.done():
            try:
                self._act_task.cancel()
            except Exception:                       # noqa: BLE001
                pass
        self._act_task = None
        self._act_last = 0.0                        # 清掉闸门时间戳, 下一个动作立刻能发
        # 2026-10-29 修: 原来这里还调 `_barge_in()`, 会把正在放的歌一起弄死(全局 evt),
        # 造成"歌尾 + 新话叠音"。本按钮只负责"别再排动作", 停话请用「🔇 打断」。
        self.tr_add("sys", "⏹ 已清动作队列" + (f"（清掉 {n} 条排队）" if n else "（队列本来就空）"))
        print(f"[dmcmd] ⏹ 中断动作: 清掉 {n} 条排队", flush=True)
        return {"ok": True, "cleared": n}

    def clear_actions(self) -> int:
        """清空待发动作队列（不打断正在播的语音）。"""
        n = len(self._act_q)
        self._act_q.clear()
        if self._act_task is not None and not self._act_task.done():
            self._act_task.cancel()
        self._act_task = None
        self._act_last = 0.0
        self._act_last_text = ""
        return n

    async def stop_action(self) -> dict:
        """停止当前动作并清空队列：type7 打断 + 清队列。"""
        n = self.clear_actions()
        if self.sig is not None:
            try:
                await self.sig.interrupt()
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True, "cleared": n}

    def _manual_log_write(self, text: str) -> None:
        """本场手动直发记录: logs/manual-actions/<live_id>.log, 一行一条(带时分秒)。

        一场一个文件, 方便事后复盘"这场我手动让她做了哪些动作"; 写失败不影响发送。
        """
        try:
            if self._manual_log_path is None:
                d = PROJECT_ROOT / "logs" / "manual-actions"
                d.mkdir(parents=True, exist_ok=True)
                lid = self.live_id or time.strftime("%Y%m%d-%H%M%S")
                self._manual_log_path = d / f"{lid}.log"
                self._manual_log_path.write_text(
                    "# 本场手动直发动作记录\n"
                    f"# live_id = {self.live_id or '(未连线)'}\n"
                    f"# 开始    = {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                    f"# 人设    = {self.persona_name()}\n", encoding="utf-8")
            with self._manual_log_path.open("a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%H:%M:%S')}  {text}\n")
            self._manual_log_count += 1
        except Exception as e:                       # noqa: BLE001
            print(f"[manual-log] 写记录失败: {type(e).__name__}: {e}", flush=True)
