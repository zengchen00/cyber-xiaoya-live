"""喂流权唯一握手 + PCM 实时喂流 + 打断(歌曲>聊天>弹幕的优先级仲裁)。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import time


from .. import config
from ..tts import audio



class AudioFeedMixin:

    # ============ 说话管线 ============

    def _speaking_now(self) -> bool:
        return bool(self._speak_task and not self._speak_task.done())

    def _trace(self, what: str) -> None:
        """取证日志: 歌曲播放期间发生"可能打断歌曲"的动作时, 打印调用栈(只留本项目帧)。
        平时不输出; 只在这类异常时序下打, 用于定位"歌被谁打断"。"""
        try:
            import traceback
            stack = [f"{f.name}:{f.lineno}" for f in traceback.extract_stack()[:-1]
                     if "vidu-dh-s2-component" in str(f.filename)]
            print(f"[trace] {what} | song_playing={self._song_playing} "
                  f"owner={getattr(self._audio_owner, 'get_coro', lambda: None)() is not None} "
                  f"speak_task_is_owner={self._speak_task is self._audio_owner} "
                  f"| 调用链 {' <- '.join(stack[-5:])}", flush=True)
        except Exception:  # noqa: BLE001
            pass

    async def _cancel_speak(self, allow_song: bool = True) -> None:
        """停掉当前播报。allow_song=False 时**正在放歌就不动它**。

        2026-10-29 修「两个流抢话」: `_current_event` 全局唯一, set 它会熄掉当前谁在喂; 于是
        "停止动作/打断"会把正在放的歌弄死(歌缓冲还在 Vidu 里) → 别的任务立刻接管 →
        歌尾 + 新话重叠。
        """
        if self._song_playing and not allow_song:
            self._trace("跳过停话: 当前在放歌且本次调用不允许停歌")
            return
        if self._song_playing:
            self._trace("⚠ _cancel_speak 发生在歌曲播放中(会 set 当前 evt → 歌的喂流循环会退出)")
        if self._current_event:
            self._current_event.set()          # 喂流循环在 ≤100ms 内自行退出
        t = self._speak_task
        self._speak_task = None
        if t and not t.done():
            t.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(t), timeout=1.0)
            except (Exception, asyncio.CancelledError):
                pass                # 超时/外层请求被取消都算"已尽力等", 不炸挂断链路
        self.speaking_text = ""

    # ---- 喂流权唯一握手 ----

    async def _own_audio(self, preempt: bool = True, respect_song: bool = False,
                         wait_only: bool = False, wait_max_s: float = 25.0) -> bool:
        """═══ 拿唯一喂流权 ═══ 所有要喂 PCM 的任务开头必须先过这里, 保证
        任意时刻最多一个喂流者(用户拍板的硬约束; 之前各任务自管 barge-in
        在异步缝隙里会出现双喂 → 音乐断断续续/叠音)。
        preempt=True   : 打断当前持有者(精确 cancel+type7)并等它真正退出, 再接管;
        preempt=False  : 排队等当前持有者自己结束;
        respect_song=True : **歌曲优先权最高** —— 正在放歌时绝不抢占, 改为排队(打字聊天用);
        wait_only=True : **只在空闲时拿权, 绝不 cancel 任何人**(弹幕用 —— 弹幕是最低
                         优先级, 歌曲/打字聊天说多久都得等, 只能等它们说完)。
        拿到后必须在 finally 里 _release_audio()。"""
        me = asyncio.current_task()
        attempts = 0
        while True:
            async with self._audio_gate:
                cur = self._audio_owner
                if cur is None or cur.done() or cur is me:
                    self._audio_owner = me
                    self._audio_owner_since = time.time()
                    if self._song_playing and not wait_only and self._speak_task is not me:
                        # 歌曲在播却有人拿到喂流权 → 必然是"双喂"来源, 必须查
                        # (歌曲自己拿权是合法的, speak_task 就是它, 故排除)
                        self._trace(f"⚠ 歌曲播放中拿到喂流权(preempt={preempt} "
                                    f"respect_song={respect_song} wait_only={wait_only})")
                    return True
                victim = cur
            if preempt and not wait_only and not (respect_song and self._song_playing):
                attempts += 1
                if attempts > 4:
                    print("[audio] ⚠ 4 轮未等到旧持有者退出, 强制接管喂流权", flush=True)
                    async with self._audio_gate:
                        self._audio_owner = me
                    return True
                if self._song_playing:
                    self._trace("⚠ 抢占发生在歌曲播放中(要 cancel 的可能是歌)")
                was_speaking = self._speaking_now()
                # ⚠ 不能在这里 set _current_event: 它可能已经被"抢占者自己"设成自己的 evt
                #   (2026-10-09 线上事故: 歌曲 run() 先设 _current_event 再抢权 → 这里 set 的是
                #    歌自己的标记 → 歌一开始喂流就 evt_set → 秒死, 表现为"点歌放不出来")
                #   cancel() 已足够让旧任务的 await 抛 CancelledError 退出。
                victim.cancel()                  # 精确打断持有者(不动无关任务)
                # ⚠ 必须轮询 done(), 不能 `await shield(victim)`:
                #   victim 被取消时, await 方也会收到 CancelledError → 抢占者自己会死
                #   (2026-10-09 实测: 打字聊天抢占弹幕后整个回复消失就是这个原因)
                loop = asyncio.get_running_loop()
                deadline = loop.time() + 1.5
                while not victim.done() and loop.time() < deadline:
                    await asyncio.sleep(0.05)
                if self._speak_task is victim:
                    self._speak_task = None
                if was_speaking and self.signaling and self.phase == "live":
                    try:
                        await self.signaling.interrupt()
                        # 2026-10-29 修「两个流抢话」: 旧任务喂出去的音频还留在 Vidu 缓冲里,
                        # 新任务紧接着喂就会叠音 → 与"强制接管"分支一致, 留 0.25s。
                        await asyncio.sleep(0.25)
                    except Exception:
                        pass
            else:
                # 排队等它自己结束(歌曲/聊天优先 / wait_only): 同样用轮询,
                # 避免"对方的取消"把等待方一起带走(例如等歌时用户点了停止演唱)
                # ⚠ 2026-10-20 线上事故: 持有者是个"永远不结束"的任务 → 弹幕在这里无限等,
                #   表现为"她突然不说话了"(实测 77s+)。所以这里**封顶**: 超时就查/踢。
                _wait_t0 = time.time()
                _name = ""
                try:
                    _name = getattr(victim.get_coro(), "__qualname__", "") or str(victim)
                except Exception:                            # noqa: BLE001
                    _name = repr(victim)
                while not victim.done():
                    waited = time.time() - _wait_t0
                    if waited > wait_max_s:
                        song_holder = (victim is self._speak_task and self._song_playing)
                        chat_holder = bool(self._chat_busy)
                        print(f"[audio] ⚠ 等喂流权已 {waited:.0f}s (持有者={_name} "
                              f"song={song_holder} chat={chat_holder} wait_only={wait_only})",
                              flush=True)
                        if (time.time() - (self._audio_last_feed or 0)) < 5.0:
                            # 2026-10-29: 持有者还在出音频 = 不是卡死, 继续等; 否则会把
                            # 一个正常说话的任务从中间掐掉(叠音的主要来源之一)。
                            print(f"[audio] 持有者 {_name} 仍在喂流(心跳 "
                                  f"{time.time() - (self._audio_last_feed or 0):.1f}s), 继续等", flush=True)
                            _wait_t0 = time.time()
                            await asyncio.sleep(0.1)
                            continue
                        if not song_holder and not chat_holder:
                            print(f"[audio] ⚠ 强制取消卡死持有者 {_name} 并接管喂流权", flush=True)
                            victim.cancel()
                            _d = asyncio.get_running_loop().time() + 1.5
                            while not victim.done() and asyncio.get_running_loop().time() < _d:
                                await asyncio.sleep(0.05)
                            # ⚠ 2026-10-20 用户反馈"TTS 重叠说": 旧任务被强杀时, 它已经喂出去的
                            #   音频还留在 Vidu 的缓冲里, 新任务紧接着喂 → 两段声音叠在一起。
                            #   所以接管前必须发 type7(audio_interrupted) 把残余冲掉, 再等 0.25s。
                            try:
                                if self.signaling and self.phase == "live":
                                    await self.signaling.interrupt()
                                    await asyncio.sleep(0.25)
                            except Exception:                    # noqa: BLE001
                                pass
                            async with self._audio_gate:
                                self._audio_owner = me
                            return True
                        _wait_t0 = time.time()             # 歌/聊天: 再等一轮, 但每轮都打日志
                        wait_max_s = max(wait_max_s, 30.0)
                    await asyncio.sleep(0.1)

    def _release_audio(self) -> None:
        """喂流结束(正常/取消/异常)释放所有权; 非持有者调用是无害 no-op。"""
        if self._audio_owner is asyncio.current_task():
            self._audio_owner = None

    async def _barge_in(self) -> None:
        """打断当前播报: type7 + 取消喂流。仅当确实在播时发 type7。"""
        was_speaking = self._speaking_now()
        await self._cancel_speak()
        if was_speaking and self.signaling and self.phase == "live":
            try:
                await self.signaling.interrupt()
            except Exception:
                pass

    async def _feed_pcm(self, pcm: bytes, evt: asyncio.Event,
                        events: list | None = None) -> bool:
        """按实时节奏喂 PCM(48B/ms, 漂移校正); 被打断返回 False。
        events: [(at_ms, text, idx)] —— 播放进度过线就更新本机字幕状态。
        ⚠️ 用户拍板(2026-10-09): 歌词字幕不再 type10 推给 Vidu 渲染(不可靠),
        只走本机页面歌词面板(时间轴来自本机 whisper 打轴 = 云端版的"本机识别转字幕"逻辑)。"""
        if not pcm:
            return True
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        played_ms = 0
        # 2026-10-17 取证: 统计"迟到块"(微小的喂流延迟正是句中断续的来源; >300ms 才另打日志)
        _late_n = 0
        _late_max = 0.0
        chunk_ms = int((config.load().get("tts") or {}).get("chunk_ms", 100))
        evs = sorted(events or [], key=lambda x: x[0])
        for piece, _ms in audio.chunk_pcm(pcm, chunk_ms):
            self._audio_last_feed = time.time()   # 心跳: 看门狗判断喂流权持有者是否卡死
            if evt.is_set() or self.signaling is None or self.phase != "live":
                return False
            while evs and evs[0][0] < played_ms + chunk_ms:
                _at, text, idx = evs.pop(0)
                self.caption = text
                self.caption_idx = idx
                self.transcript_add("dh", text)
                print(f"[lyrics] @{_at/1000:.1f}s #{idx} {text}", flush=True)
            # 二次护栏(同步、无 await 缝隙): 上面那句判据与实际发送之间没有让步点,
            # 所以这里只需兜住 send 自身抛的连接异常(挂断清理在别的任务里跑)。
            if not self._ws_ok():
                return False
            try:
                # 2026-10-20: 单块发送加超时 —— WS 背压时 send 可能永久挂住(实测卡 25s+),
                # 那会占着喂流权不放, 触发"强制接管"进而新旧音频重叠。
                await asyncio.wait_for(self.signaling.send_audio(piece), timeout=3.0)
            except Exception as e:  # noqa: BLE001
                self._trace(f"⚠ 音频块发送失败({type(e).__name__}: {str(e)[:80]}) "
                            f"→ 停止喂流")
                return False
            played_ms += len(piece) // audio.BYTES_PER_MS
            delay = t0 + played_ms / 1000.0 - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)
            elif delay < -0.3:
                # 落后 >300ms = 事件循环被别的活卡住了(弹幕洪峰/磁盘 IO/TTS 合成…)
                # 这时 Vidu 侧缓冲会吃不饱 → 听感"断断续续"。留证据(10 秒最多一条)
                now = time.time()
                if now - self._feed_lag_warn > 10:
                    self._feed_lag_warn = now
                    self._feed_lag_n += 1
                    self.transcript_add("sys", f"⚠ 喂流落后 {-delay * 1000:.0f}ms（音频可能断续）")
            # 小额迟到(50~300ms)不会触发上面的告警, 但正是"句中一顿一顿"的常见来源 → 统计
            if delay < -0.05:
                _late_n += 1
                if -delay > _late_max:
                    _late_max = -delay
        if _late_n:
            print(f"[feed] 音频{audio.pcm_seconds(pcm):.1f}s 迟到块 {_late_n} 个, 最大 {_late_max * 1000:.0f}ms",
                  flush=True)
        return True

    async def interrupt(self) -> dict:
        await self._barge_in()
        return {"ok": True}
