"""打字聊天回复管线: LLM 流式 → 增量分句 → 短句合并 TTS → 逐句喂流。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import time


from .. import config
from .. import llm
from ..tts import audio
from ..tts import voices as tts_voices



class ChatSpeechMixin:

    # ============ 会话启动 / 结束 ============

    def _voices(self) -> dict:
        return tts_voices(config.load().get("tts") or {})

    def _voice_preset(self) -> dict:
        c = config.load().get("tts") or {}
        voices = self._voices()
        want = c.get("voice", "")
        if want in voices:
            return voices[want]
        return next(iter(voices.values()), {"name": "", "kind": "clone",
                                            "ref_audio": "", "ref_text": ""})

    async def chat(self, user_text: str) -> dict:
        """打字聊天入口: 前端输入框 → POST /api/chat → bridge.py → 这里。
        本方法只"点火": 校验 + 记录 + 上报用户输入 + 挂后台任务, 立即返回 {"ok": True}。
        回复不在返回值里 —— 由后台任务 LLM → TTS → 喂流, 让数字人"亲口说出来"。"""
        if not self._ws_ok():                      # ① 必须已连线 Vidu, 否则抛错 → bridge 转成 409
            raise RuntimeError("没有进行中的会话")
        user_text = user_text.strip()
        if not user_text:                          # ② 空内容拒绝
            raise RuntimeError("content 为空")
        # 优先级(用户拍板): 歌曲 > **打字聊天** > 弹幕。
        # 这里不再无条件 barge_in(那会掐掉正在放的歌) —— 由 _speak_llm_task 里的
        # _own_audio(respect_song=True) 决定: 歌在播就排队等歌, 弹幕在播则抢占。
        self.last_activity = time.time()           # ③ 刷新活跃时间(冷场闲聊计时器用)
        self.transcript_add("user", user_text)             # ④ 把用户这句话写进本机字幕/转写流, 面板上能看到
        # ⑤ type9(input_transcription): 把"用户说了什么"上报给 Vidu, 让云端数字人知道观众说了什么。
        #    她的回答不走这条路, 是后台任务里 LLM → TTS → PCM 喂流。
        #    连线可能在两个 await 之间断掉, 所以包 try, 不能崩。
        if self._ws_ok():
            try:
                await self.signaling.send_input_text(user_text)
            except Exception as e:  # noqa: BLE001
                self._log_exc("chat 上报用户话", e)
        self.llm.trim_history()                    # ⑥ 裁剪 LLM 上下文历史, 防止无限增长
        self._chat_busy = True                     # ⑦ 标记"打字聊天进行中", 弹幕 worker 看到会让位
        # ⑧ 后台任务: 抢唯一喂流权(歌在播排队/弹幕在播抢占) → LLM → TTS → 喂流。
        #    整条回复可能持续几十秒, 不能挂在 HTTP 请求里同步等。
        self._speak_task = asyncio.create_task(self._speak_llm_task(user_text))
        return {"ok": True}                        # ⑨ 立即返回, 前端只确认"已受理"

    def _merge_chars(self) -> tuple[int, int]:
        """短句合并阈值 (merge_min, first_min)；配置热改即生效（tts.merge_*）。"""
        c = config.load().get("tts") or {}
        try:
            mm = max(8, int(c.get("merge_min_chars", 30)))
        except Exception:  # noqa: BLE001
            mm = 30
        try:
            fm = max(6, int(c.get("merge_first_chars", 14)))
        except Exception:  # noqa: BLE001
            fm = 14
        return mm, fm

    async def _speak_llm_task(self, user_text: str) -> None:
        """打字聊天回复的喂流权外壳: 整条回复持有喂流权, 逐句 TTS 在内部。
        **歌曲优先权最高**: respect_song=True → 歌在播时排队等歌播完再说,
        但会抢占正在念的弹幕(打字聊天 > 弹幕)。"""
        try:
            if not await self._own_audio(preempt=True, respect_song=True):
                return
            await self._speak_llm(user_text)
        finally:
            # 关键: 无论任务在哪个阶段被取消都必须清 _chat_busy,
            # 否则弹幕 worker 卡死在让位循环 → 队列塞满只丢不播
            self._chat_busy = False
            self._release_audio()

    async def _speak_llm(self, user_text: str) -> None:
        self._speak_seq += 1
        gen = self._speak_seq
        evt = asyncio.Event()
        self._current_event = evt
        queue: asyncio.Queue = asyncio.Queue(maxsize=8)
        preset = self._voice_preset()
        sstream = llm.SentenceStream()
        pieces: list[str] = []

        async def synth_one(text: str) -> bytes:
            loop = asyncio.get_running_loop()
            try:
                return await self.tts.synth_pcm(text, preset)
            except Exception as e:  # noqa: BLE001
                self.transcript_add("sys", f"TTS 失败({type(e).__name__}): {str(e)[:160]}")
                return b""

        # 2026-10-17 方案B: 短句合并合成 —— 每次 GPU 合成 1.9~3.5s 只换 2s 音频时, 串行合成
        # 补不上队列, 听感"一卡一卡"。两级阈值: 第一块攒 first_min 字就出(开口快),
        # 之后每块攒 merge_min 字再合成(少 2~3 倍 GPU 调用, 句间空档基本消失)。
        merge_min, first_min = self._merge_chars()

        async def produce():
            pending: list[str] = []          # 待合并的短句
            _chunk_no = 0
            got_first = False
            try:
                async def flush(force: bool = False) -> None:
                    nonlocal pending, got_first
                    if not pending:
                        return
                    target = first_min if not got_first else merge_min
                    if not force and len("".join(pending)) < target:
                        return
                    text = "".join(pending)
                    pending = []
                    got_first = True
                    _t0 = time.monotonic()
                    _pcm = await synth_one(text)
                    _ms = int((time.monotonic() - _t0) * 1000)
                    nonlocal _chunk_no
                    _chunk_no += 1
                    print(f"[tts] 块{_chunk_no} {len(text)}字 合成{_ms}ms 音频{audio.pcm_seconds(_pcm):.1f}s 「{text[:20]}」", flush=True)
                    await queue.put((text, _pcm))

                async for delta in self.llm.stream(user_text):
                    if evt.is_set():
                        return
                    for s in sstream.feed(llm.clean_for_speech(delta)):
                        if evt.is_set():
                            return
                        if not s.strip():
                            continue
                        pending.append(s)
                        await flush()          # 首块 first_min / 之后 merge_min
                tail = sstream.flush()
                if tail.strip():
                    pending.append(tail)
                await flush(force=True)
            except Exception as e:  # noqa: BLE001
                self.transcript_add("sys", f"LLM 管线异常: {str(e)[:200]}")
            finally:
                try:
                    await queue.put(None)
                except Exception:
                    pass

        prod = asyncio.create_task(produce())
        per_sentence = bool((config.load().get("session") or {})
                            .get("send_output_per_sentence", True))
        try:
            if per_sentence:
                _rep_t0 = time.monotonic()
                _gap_sum = 0.0
                _audio_sum = 0.0
                _n = 0
                while True:
                    _q0 = time.monotonic()
                    item = await queue.get()
                    _gap = time.monotonic() - _q0
                    _gap_sum += _gap
                    if item is None:
                        break
                    if evt.is_set():
                        break
                    s, pcm = item
                    _n += 1
                    if _gap > 0.15:
                        print(f"[tts] 喂流 块{_n}: 等队列 {_gap:.2f}s（前面音频已放完，合成没跟上）", flush=True)
                    pieces.append(s)
                    if not pcm:
                        continue
                    self.speaking_text = s
                    _audio_sum += audio.pcm_seconds(pcm)
                    # ⚠ 这里是线上崩溃点(2026-10-10): 必须走 _out_text 的护栏 ——
                    #   两个 await 之间可能正好挂断, 直连 self.signaling 会 AttributeError。
                    await self._out_text(s, "聊天字幕")
                    self.last_activity = time.time()
                    ok = await self._feed_pcm(pcm, evt)
                    if not ok:
                        if not self._ws_ok():
                            # 不是被打断, 是连线没了 → 留证据(不然只看到"回复没念完")
                            self._trace(f"⚠ 聊天喂流因连线结束而中断(phase={self.phase})")
                        break
            else:
                # 整段模式: 等全部句子合成完, type10 发全量, 再顺序喂
                items = []
                while True:
                    item = await queue.get()
                    if item is None:
                        break
                    if evt.is_set():
                        break
                    items.append(item)
                full = "".join(s for s, _ in items)
                if full and not evt.is_set():
                    await self._out_text(full, "聊天字幕(整段)")
                for s, pcm in items:
                    if evt.is_set():
                        break
                    pieces.append(s)
                    if not pcm:
                        continue
                    self.speaking_text = s
                    ok = await self._feed_pcm(pcm, evt)
                    if not ok:
                        break
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self._log_exc("_speak_llm 喂流", e)
            self.transcript_add("sys", f"喂流异常: {type(e).__name__}: {str(e)[:160]}")
        finally:
            prod.cancel()
            self.speaking_text = ""
            self._chat_busy = False
            if pieces and not evt.is_set():
                self.transcript_add("dh", "".join(pieces))
