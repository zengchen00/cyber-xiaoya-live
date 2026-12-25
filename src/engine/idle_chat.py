"""冷场主动搭话: 空闲检测 + 话题轮换。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import time


from .. import config
from .. import llm



class IdleChatMixin:

    # ---- 空闲主动搭话(2026-10-28 用户反馈"冷场很久") ----
    async def _idle_chat_loop(self) -> None:
        """直播间安静 N 秒（session.idle_chat_seconds，默认 30，0=关）就自己找个话题说一句。

        只在"真的没事"时才动：有弹幕待播报 / 在说话 / 在放歌 / 礼物感谢在路上 → 一律让位。
        用 LLM 现写一句，再走正常 TTS + 喂流，不写入对话 history（避免污染上下文）。"""
        await asyncio.sleep(5)                      # 刚开播别急着自言自语
        while self.phase == "live":
            try:
                conf = config.load().get("session") or {}
                gap = int(conf.get("idle_chat_seconds", 30) or 0)
                if gap <= 0:
                    await asyncio.sleep(15)
                    continue
                await asyncio.sleep(3)
                if self.phase != "live":
                    break
                if self._speak_task and not self._speak_task.done():
                    continue
                if self._song_playing or self._chat_busy:
                    continue
                if self._danmaku_buf or self._danmaku_vipq or self._gift_buf:
                    continue
                if self._gift_task and not self._gift_task.done():
                    continue
                quiet = time.time() - max(self.last_activity, self.started_at)
                if quiet < gap:
                    continue
                await self._idle_say(quiet)
                await asyncio.sleep(gap)
            except asyncio.CancelledError:
                raise
            except Exception as e:                  # noqa: BLE001
                self._log_exc("空闲搭话", e)
                await asyncio.sleep(10)

    async def _idle_say(self, quiet_s: float) -> None:
        """空闲主动搭话。

        ⚠ 2026-10-29 修(用户实测"话说一半就断了"): 原来是 `"".join(sents)[:120]`,
        按**字数**硬截 → 必然切在句子中间。现在：
          ① 只取**完整句子**, 累计超过 idle_max_chars 就停(绝不切半句);
          ② 用 merge_for_tts 合并成标点边界的块;
          ③ 逐块合成 + 预取下一块, 和弹幕回答同一套喂流逻辑(句间不断档)。
        """
        if not self._ws_ok():
            return
        # 话题轮换: 免得她每次冷场都问同一句(用户反馈"老是问听出是哪首改编的没")
        _topics = (
            "聊刚才放的那首歌——但**不要**问“听出是哪首改编的没有”这种问题，可以聊编曲/歌词/自己唱的这段",
            "抛一个跟观众自己有关的小问题（最近在听什么歌 / 几点睡 / 在哪个城市）",
            "说一句眼前正在发生的事（灯光、镜头、你自己的状态、刚才那个动作）",
            "自嘲一下自己（数字人身份、记性差、唱歌跑调、反应慢，都行）",
            "给观众派个小任务（扣个 1 / 报个城市 / 说一个词，挑一个）",
        )
        _topic = _topics[self._idle_turn % len(_topics)]
        self._idle_turn += 1
        _recent = list(self._idle_recent)
        _avoid = ("\n最近你已经说过下面这些，**不要重复、也不要换个说法说同一件事**：\n"
                  + "\n".join(f"- {x}" for x in _recent)) if _recent else ""
        prompt = (f"【直播间实时】现在直播间安静了大约 {int(quiet_s)} 秒，没人发弹幕、也没人说话。"
                  "主动开个话题，用主播口吻说一到两句（不超过 40 字）。"
                  f"\n这次的方向：{_topic}。"
                  "\n别问“在吗”，别提“我在等弹幕”这件事，别重复上一次的话。" + _avoid)
        try:
            sents = await asyncio.wait_for(self._llm_collect(prompt, record=False), timeout=25)
        except Exception:                            # noqa: BLE001
            return
        limit = int((config.load().get("session") or {}).get("idle_max_chars", 110) or 110)
        picked: list[str] = []
        total = 0
        for piece in sents:
            piece = (piece or "").strip()
            if not piece:
                continue
            if picked and total + len(piece) > limit:
                break
            picked.append(piece)
            total += len(piece)
        if not picked:
            return
        mm, fm = self._merge_chars()
        blocks = llm.merge_for_tts(picked, min_chars=mm, first_min=fm) or picked
        if not await self._own_audio(preempt=False, wait_only=True):
            return
        evt = asyncio.Event()
        self._current_event = evt
        self._speak_seq += 1

        async def _synth(seg: str) -> bytes:
            try:
                return await self.tts.synth_pcm(seg, self._voice_preset())
            except Exception as e:                   # noqa: BLE001
                self.transcript_add("sys", f"空闲搭话 TTS 失败: {str(e)[:120]}")
                return b""

        nxt: asyncio.Future | None = asyncio.ensure_future(_synth(blocks[0]))
        try:
            for i, seg in enumerate(blocks):
                if evt.is_set() or self.phase != "live" or self.signaling is None:
                    return
                pcm = await nxt
                nxt = (asyncio.ensure_future(_synth(blocks[i + 1]))
                       if i + 1 < len(blocks) else None)
                if not pcm or evt.is_set():
                    return
                self.speaking_text = seg
                self.transcript_add("dh", seg)
                print(f"[idle] 安静 {int(quiet_s)}s → 搭话({i + 1}/{len(blocks)}): {seg[:26]}", flush=True)
                await self._out_text(seg, "空闲搭话")
                self._idle_recent.append(seg)
                self.last_activity = time.time()
                if not await self._feed_pcm(pcm, evt):
                    return
        finally:
            if nxt is not None and not nxt.done():
                nxt.cancel()
            if self._current_event is evt:
                self._current_event = None
            self._release_audio()
