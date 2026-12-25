"""礼物合并感谢: 窗口攒批/防霸屏/话术生成。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import re
import time

import httpx

from .. import config
from .. import llm
from ..tts import audio



class GiftMixin:

    # ============ 礼物合并感谢(2026-10-19) ============

    @staticmethod
    def _short_nick(nick: str) -> str:
        """念出来的昵称 —— 与采集器 abbr_nick 同一套规则(用户 2026-10-09 拍板):
        纯中文→前 2 字; 数字→前 4 位; 英文→首个单词(≤12); 中英数混排→从第一个汉字起
        取 2 个可读字符; 纯符号→空串(调用方用泛称兜底)。"""
        n = (nick or "").strip()
        if not n:
            return ""
        m = re.search(r"[\u4e00-\u9fff]", n)
        if m:
            picked = [ch for ch in n[m.start():]
                      if re.match(r"[\u4e00-\u9fff]", ch) or (ch.isascii() and ch.isalnum())][:2]
            if picked:
                return "".join(picked)
        digits = re.sub(r"\D", "", n)
        if digits:
            return digits[:4]
        m2 = re.search(r"[A-Za-z]+", n)
        if m2:
            return m2.group(0)[:12]
        return ""

    @staticmethod
    def _gift_phrase(item: str, num: int) -> str:
        """礼物短语(与采集器同规则): 单个只说名字 / 2-99 说 N 个 / 100+ 说一大堆。"""
        it = (item or "").strip() or "礼物"
        n = max(int(num or 1), 1)
        if n <= 1:
            return it
        if n <= 99:
            return f"{n}个{it}"
        return f"一大堆{it}"

    def _gift_config(self) -> dict:
        try:
            g = config.load().get("gift_batch") or {}
        except Exception:                                        # noqa: BLE001
            g = {}

        def _i(key: str, default: int) -> int:
            try:
                return max(0, int(g.get(key, default)))
            except Exception:                                # noqa: BLE001
                return default

        try:
            win = max(1.0, float(g.get("window_s", 6)))
        except Exception:                                        # noqa: BLE001
            win = 6.0
        try:
            min_gap = max(0.0, float(g.get("min_interval_s", 25)))
        except Exception:                                        # noqa: BLE001
            min_gap = 25.0
        try:
            urgent_gap = max(0.0, float(g.get("urgent_min_interval_s", 10)))
        except Exception:                                        # noqa: BLE001
            urgent_gap = 10.0
        return {"enabled": bool(g.get("enabled", True)), "window_s": win,
                "flush_people": _i("flush_people", 4), "flush_diamond": _i("flush_diamond", 50),
                "max_names": max(1, _i("max_names", 4)),
                "min_interval_s": min_gap, "urgent_min_interval_s": urgent_gap,
                "max_per_minute": max(1, _i("max_per_minute", 2)),
                "max_items": max(1, _i("max_items", 12))}

    async def enqueue_gift(self, gift: dict) -> dict:
        """礼物事件入窗口(采集器每送一次调一次, kind=gift)。
        同人同礼物在窗口内合并数量; 满足「≥4 人 或 ≥50 钻」立刻到期;
        其余等窗口(默认 6s)结束再一次性生成感谢。"""
        cfg = self._gift_config()
        if not cfg["enabled"]:
            return {"ok": True, "queued": False, "reason": "gift_batch_off"}
        if not self._ws_ok():
            return {"ok": False, "queued": False, "reason": "idle"}
        nick = (gift.get("nick") or "").strip()
        say_nick = (gift.get("say_nick") or "").strip() or self._short_nick(nick)
        item = (gift.get("item") or "礼物").strip()
        try:
            num = max(1, int(gift.get("num") or 1))
        except Exception:                                        # noqa: BLE001
            num = 1
        try:
            val = max(0, int(gift.get("value") or 0))
        except Exception:                                        # noqa: BLE001
            val = 0
        for e in self._gift_buf:                                 # 同人同物: 只累加数量
            if e["nick"] == nick and e["item"] == item:
                e["num"] += num
                e["value"] += val
                break
        else:
            if len(self._gift_buf) >= cfg["max_items"]:
                # 名单太长也没意义(点名最多 4 个) → 只记"还有 N 位", 不丢价值统计
                self._gift_extra_people += 1
                self._gift_dropped += 1
                for e in self._gift_buf:
                    if e.get("_total"):
                        e["_total"] = int(e["_total"]) + val
                        break
            else:
                self._gift_buf.append({"nick": nick, "say_nick": say_nick, "item": item,
                                       "num": num, "value": val, "_total": val,
                                       "platform": (gift.get("platform") or "")[:20]})
        # ── 99 钻贵宾动作(2026-11-01): 按**单个礼物单价**判, 连击不算 ──
        now = time.time()
        if val:
            self._gift_diamonds += int(val)
            self._gift_count += 1
            self.llm.reset_turns()          # 有人送礼 → 记忆倒计时回满(假计数, 不动真实 history)
        try:
            vc = self.vip.config()
            unit = int(val / num) if num else int(val)
            if vc["enabled"] and unit > vc["threshold_diamond"]:
                key = self.vip.key(nick)
                if key:
                    self.vip.touch(nick=nick, spent=unit)
                    cd = float(self.vip.cooldown.get(key) or 0)
                    if now >= cd:
                        self.vip.cooldown[key] = now + vc["cooldown_s"]
                        act = vc["template"].replace("{item}", item)
                        print(f"[vip] ⭐ {nick} 送「{item}」单价 {unit} 钻 > {vc['threshold_diamond']}"
                              f" → 贵宾动作: {act}", flush=True)
                        try:
                            await self.cmd(act, source="vip", user=nick)
                            self.vip.actions += 1
                        except Exception as e:           # noqa: BLE001
                            print(f"[vip] 动作发送失败: {e}", flush=True)
                    else:
                        print(f"[vip] {nick} 达标但冷却中({cd - now:.0f}s 后可再触发)", flush=True)
        except Exception as e:                           # noqa: BLE001
            print(f"[vip] 处理异常: {type(e).__name__}: {e}", flush=True)

        people = len(self._gift_buf)
        total = sum(int(e.get("value") or 0) for e in self._gift_buf)
        urgent = ((cfg["flush_people"] and people >= cfg["flush_people"])
                  or (cfg["flush_diamond"] and total >= cfg["flush_diamond"]))
        # ── 防霸屏闸门(2026-10-20 用户拍板) ──
        floor = self._gift_last_sent + (cfg["urgent_min_interval_s"] if urgent
                                        else cfg["min_interval_s"])
        if cfg["max_per_minute"]:
            recent = [t for t in self._gift_sent_times if now - t < 60.0]
            if len(recent) >= cfg["max_per_minute"]:
                floor = max(floor, min(recent) + 60.0)
        if urgent and now >= floor:
            self._gift_deadline = now                            # 高价/人多 → 立刻发
        else:
            base = self._gift_deadline or (now + cfg["window_s"])
            new_deadline = max(base, floor)
            if new_deadline > base + 0.05:
                self._gift_deferred += 1
                print(f"[gift] ⏳ 防霸屏顺延到 {new_deadline - now:.0f}s 后"
                      f"(窗口内 {people} 人/{total} 钻, 上次感谢 {now - self._gift_last_sent:.0f}s 前)",
                      flush=True)
            self._gift_deadline = new_deadline
        if self._gift_task is None or self._gift_task.done():
            self._gift_task = asyncio.create_task(self._gift_worker())
        print(f"[gift] 入窗 {say_nick or '?'} 送 {self._gift_phrase(item, num)}"
              f"（{val}钻）· 窗口内 {people} 人 / {total} 钻"
              f"{' · 立即发' if urgent and now >= floor else ''}", flush=True)
        return {"ok": True, "queued": True, "reason": "gift",
                "batch_people": people, "batch_diamond": total,
                "flush_in_s": round(max(0.0, self._gift_deadline - now), 1)}

    async def _gift_worker(self) -> None:
        """窗口到期 → 一次性生成并念一条合并感谢。"""
        try:
            while self.phase == "live" and self._gift_buf:
                left = self._gift_deadline - time.time()
                if left > 0:
                    await asyncio.sleep(min(0.5, left))
                    continue
                batch, self._gift_buf = self._gift_buf, []
                self._gift_deadline = 0.0
                try:
                    await self._gift_say(batch)
                except asyncio.CancelledError:
                    raise
                except Exception as e:                           # noqa: BLE001
                    self._log_exc("礼物合并感谢", e)
        finally:
            self._gift_task = None
            if self.phase != "live":
                self._gift_buf.clear()

    def _gift_fallback(self, batch: list[dict], shown: list[str], extra: int) -> str:
        if not shown:
            return "谢谢大家的礼物，我都看到啦～"
        s = "谢谢" + "、".join(shown) + "的礼物，我都收到啦～"
        if extra > 0:
            s = s[:-1] + f"，另有{self._cn_num(extra)}位朋友也谢谢你们～"
        return s

    @staticmethod
    def _cn_num(n: int) -> str:
        """0-99 → 中文数字(念出来才自然: 三位 / 十个, 而不是 3 位 / 10 个)。"""
        d = "零一二三四五六七八九"
        n = max(0, min(99, int(n)))
        if n < 10:
            return d[n]
        if n < 20:
            return "十" + (d[n % 10] if n % 10 else "")
        return d[n // 10] + "十" + (d[n % 10] if n % 10 else "")

    async def _gift_llm(self, batch: list[dict], shown: list[str], extra: int) -> str:
        """一次**无状态**调用(不写主对话 history, 不建新会话): 礼包清单 → 一句感谢。
        失败/超时/空文本 → 返回 "" (调用方用模板兜底)。"""
        try:
            llm_config = config.load().get("llm") or {}
        except Exception:                                        # noqa: BLE001
            llm_config = {}
        key = llm.resolve_key(llm_config)
        if not key:
            return ""
        base = (llm_config.get("base_url") or llm.default_base(llm_config)).rstrip("/")
        # ⚠ 2026-10-20 实测修正: 原来这里把 batch 前 8 个**全列**给模型 → 模型就把 7 个名字全念了,
        #   「点名 ≤4」根本没生效。现在只列 shown 里的名字, 其余只报人数。
        want = set(shown)
        lines = []
        for e in batch[:12]:
            nm = e.get("say_nick") or self._short_nick(e.get("nick") or "") or "一位朋友"
            if nm not in want:
                continue
            lines.append(f"- {nm} 送了 {self._gift_phrase(e['item'], int(e['num']))}"
                         f"（{int(e.get('value') or 0)} 钻）")
        if not lines:                                    # shown 为空(全是泛称)时至少给一条
            e = batch[0]
            nm = e.get("say_nick") or self._short_nick(e.get("nick") or "") or "一位朋友"
            lines.append(f"- {nm} 送了 {self._gift_phrase(e['item'], int(e['num']))}")
        if extra > 0:
            lines.append(f"- 另有{self._cn_num(extra)}位朋友也送了礼物（不要点他们的名字）")
        else:
            lines.append("- （本次没有未点名的朋友：不要说“另有/还有几位/另外几位”这类话）")
        recent = [x for x in list(self._gift_recent) if x]
        _nm = self.persona_name()
        sys_p = (f"你在直播间当主播{_nm}（别人问你是谁，就答{_nm}），"
                 "刚有人送了礼物，你要**随口回一句**，像真人张嘴就说，不是写文案。\n"
                 "硬要求：\n"
                 "① 不超过 30 字，越短越像人；② 昵称清单里的人都要喊到（最多 4 个，**多个名字之间用顿号隔开**），礼物名最多提 1 个；"
                 "清单里写了“另有N位朋友”就补半句带过；③ 数字用中文（三位、十个）；\n"
                 "口语规矩（很重要，这是让人听不出是 AI 的关键）：\n"
                 "· 用短句，中间可以停顿，用逗号断开；不要长句、不要排比、不要形容词堆砌\n"
                 "· 可以只有“名字 + 一句小反应”，不用把“感谢”两个字说满；也不一定每句都夸\n"
                 "· 允许这些口气：诶、哎、哈、哇、行吧、真是的、谢谢啊、我看看、收到了\n"
                 "· 不要书面俏皮（“心里暖暖的”“嘴角压不住”“美滋滋”“心都化了”这类一律不要）\n"
                 "· 不要“宝宝们”“家人们”这类套话，不要括号、表情、markdown\n"
                 "④ 不索要礼物、不提钱和价格、不暗示下次再送；⑤ 跟最近说过的话别撞；只输出这一句。\n"
                 "语感示范（只学口气，别照抄）：\n"
                 "「诶张三送花啦，谢谢啊，我闻到了。」\n"
                 "「阿糖？又送心心，行吧行吧，谢谢。」\n"
                 "「哇跑车…你这是把我当车库了，谢啦。」\n"
                 "「李四王五都送了？谢谢谢谢，今天人手一颗心啊。」")
        user = ("本次礼物：\n" + "\n".join(lines) +
                ("\n\n最近说过的感谢（换个说法，别重复）：\n" + "\n".join(recent) if recent else ""))
        body = {"model": llm_config.get("model") or llm.default_model(llm_config),
                "messages": [{"role": "system", "content": sys_p},
                             {"role": "user", "content": user}],
                "stream": False, "temperature": 0.9, "max_tokens": 160,
                **llm.thinking_extra(llm_config, enabled=False)}
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(10.0)) as cli:
                r = await cli.post(base + "/chat/completions",
                                   headers={"Authorization": f"Bearer {key}",
                                            "Content-Type": "application/json"},
                                   json=body)
            if r.status_code >= 400:
                print(f"[gift] LLM HTTP {r.status_code}: {r.text[:120]}", flush=True)
                return ""
            txt = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        except Exception as e:                                   # noqa: BLE001
            print(f"[gift] LLM 失败: {type(e).__name__}: {e}", flush=True)
            return ""
        line = llm.clean_for_speech(txt).strip().strip('"「」“”')
        line = re.sub(r"\s+", "", line)[:60]
        # TTS 友好: 剩下的阿拉伯数字(3位/10个)换中文, 免得念成"three 位"或断句怪
        line = re.sub(r"(\d+)\s*(位|个|张|朵|颗|次|名|人|只|束|瓶|颗|份)",
                      lambda m: self._cn_num(int(m.group(1))) + m.group(2), line)
        if line:
            print(f"[gift] LLM 生成 {int((time.monotonic() - t0) * 1000)}ms: 「{line}」", flush=True)
        return line

    async def _gift_say(self, batch: list[dict]) -> None:
        """合并播报: 生成一句话 → **先合成出音频**(趁她还在说上一句) → 等歌完/等当前说完 → 无缝插入。"""
        cfg = self._gift_config()
        names: list[str] = []
        for e in batch:
            nm = e.get("say_nick") or self._short_nick(e.get("nick") or "")
            if nm and nm not in names:
                names.append(nm)
        shown = names[:cfg["max_names"]]
        extra = max(0, len(names) - len(shown)) + int(self._gift_extra_people)
        self._gift_extra_people = 0
        line = await self._gift_llm(batch, shown, extra) or self._gift_fallback(batch, shown, extra)
        # 预合成: 她此刻可能正在念上一条弹幕, 这段 1.5s 的合成时间正好被吃掉
        try:
            t0 = time.monotonic()
            pcm = await self.tts.synth_pcm(line, self._voice_preset())
            print(f"[gift] 合并感谢 {len(batch)} 件/{len(names)} 人 → 合成"
                  f"{int((time.monotonic() - t0) * 1000)}ms 音频{audio.pcm_seconds(pcm):.1f}s"
                  f"「{line}」", flush=True)
        except Exception as e:                                   # noqa: BLE001
            self.transcript_add("sys", f"礼物感谢 TTS 失败: {str(e)[:120]}")
            return
        # 歌在播不打断(用户 2026-10-19 拍板: 歌不能续播, 所以歌中无视感谢, 歌完立刻补)
        if self._song_playing:
            self.transcript_add("sys", "歌曲播放中, 礼物感谢等歌完再补…")
            while self._song_playing and self.phase == "live":
                await asyncio.sleep(0.4)
        if not self._ws_ok() or not pcm:
            return
        if not await self._own_audio(preempt=False, wait_only=True):   # 等她这句说完, 不割断
            return
        try:
            evt = asyncio.Event()
            self._current_event = evt
            self.speaking_text = line
            self.transcript_add("dh", line)
            await self._out_text(line, "礼物感谢字幕")
            self.last_activity = time.time()
            if await self._feed_pcm(pcm, evt):
                self._gift_sent += 1
                self._gift_recent.append(line)
                self._gift_last_sent = time.time()
                self._gift_sent_times.append(self._gift_last_sent)
        finally:
            self._release_audio()
            self.speaking_text = ""

    def gift_state(self) -> dict:
        try:
            c = self._gift_config()
            now = time.time()
            return {"enabled": c["enabled"],
                    "pending_people": len(self._gift_buf),
                    "pending_diamond": sum(int(e.get("value") or 0) for e in self._gift_buf),
                    "pending_extra": int(self._gift_extra_people),
                    "flush_in_s": round(max(0.0, self._gift_deadline - now), 1) if self._gift_buf else 0.0,
                    "sent": self._gift_sent, "deferred": self._gift_deferred,
                    "dropped": self._gift_dropped,
                    "last_sent_ago_s": round(now - self._gift_last_sent, 1) if self._gift_last_sent else None,
                    "recent": list(self._gift_recent),
                    "cfg": {"window_s": c["window_s"], "min_interval_s": c["min_interval_s"],
                            "max_per_minute": c["max_per_minute"]}}
        except Exception:                                        # noqa: BLE001
            return {}
