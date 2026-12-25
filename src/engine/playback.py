"""直接开口/点播文件/裸 PCM 播放(say_text / say_file / say_pcm)。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import re
import time


from .. import config
from .. import llm
from ..tts import audio
from .helpers import PROJECT_ROOT



_FILE_RE = re.compile(r"^[^\\/]+$")

class PlaybackMixin:

    # ---- 直接开口(点播/试播/开场白) ----

    async def say_text(self, text: str, send_transcript: bool = True) -> dict:
        if not self._ws_ok():
            raise RuntimeError("没有进行中的会话")
        text = text.strip()
        if not text:
            raise RuntimeError("text 为空")
        await self._barge_in()
        self.last_activity = time.time()
        self._speak_task = asyncio.create_task(self._safe_say_text(text, send_transcript))
        return {"ok": True}

    async def _safe_say_text(self, text: str, send_transcript: bool = True,
                             display_text: str | None = None,
                             own: bool = True, skip_tr: bool = False) -> None:
        """TTS 朗读 text; 字幕/type10 用 display_text(缺省同 text)。
        own=True(默认): 自己拿喂流权再喂(开场白/直接开口走这);
        **歌曲优先权最高**(歌曲 > 打字聊天 > 弹幕) → 取权用 respect_song=True,
        歌在播时排队等歌播完, 不会掐歌;
        调用方已持有喂流权(弹幕 item 横跨复读+回答)时必须传 own=False。
        skip_tr=True: 只发 type10、**不写本地字幕** —— 弹幕复读用: 调用方
          (_speak_danmaku_item) 已经写过一行【弹幕】, 再写一次就会"显示两遍"
          (用户 2026-10-10 反馈)。
        可 await 也可作任务。"""
        if own:
            await self._own_audio(preempt=True, respect_song=True)
        self._speak_seq += 1
        evt = asyncio.Event()
        self._current_event = evt
        try:
            # 2026-10-13 用户反馈断句问题: 复读/开口不再整条一坨喂 TTS,
            # 统一走 split_for_tts(强标点即切/弱标点≥10字/硬上限30字)逐段合成。
            # 字幕仍整条一次(首段合成后立即出), 喂流逐段, 首包更快。
            segs = [s for s in llm.split_for_tts(text) if s.strip()] or [text]
            # 2026-10-17 方案B: 短句合并(第一块 first_min 字就出保开口快, 之后 merge_min 字一块)
            try:
                _tc = config.load().get("tts") or {}
                _mm = max(8, int(_tc.get("merge_min_chars", 30)))
                _fm = max(6, int(_tc.get("merge_first_chars", 14)))
            except Exception:  # noqa: BLE001
                _mm, _fm = 30, 14
            _raw_n = len(segs)
            segs = llm.merge_for_tts(segs, min_chars=_mm, first_min=_fm)
            if len(segs) < _raw_n:
                print(f"[tts] 短句合并: {_raw_n} 段 → {len(segs)} 段 (少 {_raw_n - len(segs)} 次 GPU 合成)", flush=True)
            pcm = await self.tts.synth_pcm(segs[0], self._voice_preset())
            if not pcm or evt.is_set():
                return
            if send_transcript:
                shown = display_text or text
                # ⚠ 这里原来也是直连 self.signaling: TTS 合成(可能几秒)期间挂断就崩。
                #   护栏返回 False 说明连线没了 → 后面也别喂了。
                if not await self._out_text(shown, f"字幕({text[:12]!r})"):
                    return
                if not skip_tr:
                    self.transcript_add("dh", shown)
            # 2026-10-17: 边放边合成下一段(预取) —— 原来第 2 段起是"喂完再合成",
            #   每段合成 1.4~1.8s 而音频只有 2~5s → 段间静默, 听感断续。
            async def _synth_seg(seg_: str) -> bytes:
                try:
                    return await self.tts.synth_pcm(seg_, self._voice_preset())
                except Exception as e:  # noqa: BLE001
                    self.transcript_add("sys", f"TTS 失败(续段): {str(e)[:160]}")
                    return b""

            _nxt: asyncio.Future | None = (asyncio.ensure_future(_synth_seg(segs[1]))
                                            if len(segs) > 1 else None)
            try:
                for i, seg in enumerate(segs):
                    if evt.is_set():
                        return
                    if i > 0:
                        pcm = await _nxt
                        _nxt = (asyncio.ensure_future(_synth_seg(segs[i + 1]))
                                if i + 1 < len(segs) else None)
                        if not pcm:
                            continue
                    self.speaking_text = seg
                    if not await self._feed_pcm(pcm, evt):
                        return
            finally:
                if _nxt is not None and not _nxt.done():
                    _nxt.cancel()
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self._log_exc("_safe_say_text 开口", e)
            self.transcript_add("sys", f"开口失败: {type(e).__name__}: {str(e)[:160]}")
        finally:
            if own:
                self._release_audio()
            self.speaking_text = ""

    async def say_file(self, file_name: str, script: str = "") -> dict:
        if not self._ws_ok():
            raise RuntimeError("没有进行中的会话")
        if not _FILE_RE.match(file_name or ""):
            raise RuntimeError("file_name 只能是音频目录下的文件名")
        tts_config = config.load().get("tts") or {}
        base = PROJECT_ROOT
        dirs = [pathlib.Path(tts_config.get(
            "files_dir", str(base / "audio")))]
        dirs += [pathlib.Path(d) for d in (tts_config.get("song_dirs") or [])]
        dirs += [pathlib.Path(p).parent for p in (tts_config.get("song_files") or []) if p]
        path = next((d / file_name for d in dirs if (d / file_name).is_file()), None)
        if path is None:
            raise RuntimeError(f"音频文件不存在: {file_name}")

        # 歌词打轴缓存(方案C) → 逐行字幕事件; 优先级: 打轴 > 手动script > 同名txt > 无
        events: list = []
        self.caption_lines = []
        self.caption_idx = -1
        cache = base / (tts_config.get("lyrics_cache_dir") or "lyrics-cache") / f"{path.stem}.lrc.json"
        if cache.is_file():
            try:
                data = json.loads(cache.read_text(encoding="utf-8"))
                lines = data.get("lines") or []
                if lines:
                    events.append((0, f"♪ {path.stem}", -1))
                    events += [(int(l["start"]), str(l["text"]), k) for k, l in enumerate(lines)]
                    events.sort(key=lambda x: x[0])
                    self.caption_lines = [str(l["text"]) for l in lines]
                    print(f"[lyrics] 载入 {len(lines)} 行: {cache.name}", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"[lyrics] 缓存解析失败: {e}", flush=True)
                events = []
                self.caption_lines = []
        if not events and not script.strip():     # 同名 .txt 兜底(整段字幕)
            txt = path.with_suffix(".txt")
            if txt.is_file():
                try:
                    script = txt.read_text(encoding="utf-8", errors="replace")[:4000]
                except Exception:
                    script = ""
        await self._barge_in()
        self.last_activity = time.time()
        self.transcript_add("sys", f"点播: {file_name}" +
                    (f"(歌词字幕 {len(events)-1} 行)" if events else ""))
        # ═══ 歌曲优先权: 从"点播受理"这一刻就置位 ═══
        # 原来在 run() 里才置位 → 解码窗口内弹幕可能先把音频抢走/抢占歌。
        # epoch 用于区分新旧歌: 旧歌任务的 finally 不会清掉新歌的标记。
        self._song_epoch += 1
        my_song_epoch = self._song_epoch
        self._song_playing = True
        loop = asyncio.get_running_loop()
        try:
            pcm = await loop.run_in_executor(None, audio.decode_to_pcm, str(path), None, "")
        except Exception:
            if self._song_epoch == my_song_epoch:
                self._song_playing = False
            raise

        async def run():
            self._speak_seq += 1
            if not await self._own_audio(preempt=True):   # 唯一喂流权(新歌可打断旧歌)
                if self._song_epoch == my_song_epoch:
                    self._song_playing = False
                return
            # ⚠ 必须在拿到喂流权之后才注册自己的中断标记:
            #   抢权过程可能触发 _current_event 操作, 提前注册会把标记设到自己头上(自杀)
            evt = asyncio.Event()
            self._current_event = evt
            try:
                if events:
                    pass                            # 字幕由 _feed_pcm 按进度逐行发
                elif script.strip():
                    self.transcript_add("dh", script.strip())
                    await self._out_text(script.strip(), "点播整段字幕")
                self.speaking_text = f"[文件] {file_name}"
                ok = await self._feed_pcm(pcm, evt, events or None)
                if not ok and self.phase == "live" and self._song_epoch == my_song_epoch:
                    # 歌没播完就退出: 是 evt 被别人 set 了? 还是 sig 掉了? 取证
                    self._trace(f"⚠ 歌曲喂流提前结束(evt_set={evt.is_set()} "
                                f"sig={self.signaling is not None} playing={self._song_playing}) "
                                f"file={file_name}")
            except asyncio.CancelledError:
                if self._song_epoch == my_song_epoch:
                    self._trace(f"⚠ 歌曲任务被 cancel: file={file_name}")
                raise
            except Exception as e:  # noqa: BLE001
                self._log_exc("say_file 播放", e)
                self.transcript_add("sys", f"点播失败: {type(e).__name__}: {str(e)[:160]}")
            finally:
                if self._song_epoch == my_song_epoch:
                    self._song_playing = False      # 只由"当前这首歌"清标记
                self._release_audio()
                self.speaking_text = ""
                self.caption = ""
                self.caption_lines = []
                self.caption_idx = -1
                if self._song_epoch == my_song_epoch and self.phase == "live":
                    # 2026-10-16 晚 用户澄清: **歌一停她就不再循环做同一个动作** ——
                    # "歌停了还卡着"这个症状从未出现过(那是我基于日志 87 次"歌被 cancel"
                    # 的过度推测)。所以这里**不再**自动补发 type7: 没有症状就别发多余信号
                    # (它会打断刚起来的弹幕播报, 还得靠一堆护栏去挡)。
                    # 万一以后真出现"歌停了还卡", 手动点「🔇 打断」即可(= POST /api/interrupt)。
                    pass

        self._speak_task = asyncio.create_task(run())
        return {"ok": True, "seconds": round(audio.pcm_seconds(pcm), 2),
                "lyrics_lines": max(0, len(events) - 1)}

    async def say_pcm(self, pcm: bytes, script: str = "", label: str = "pcm", barge: bool = True) -> dict:
        """直接喂已解码的 PCM（口播预解码队列用）：
        与 say_file 相同的喂流/打断/字幕逻辑，但跳过解码，切换延迟只剩网络与调度。"""
        if not self._ws_ok():
            raise RuntimeError("没有进行中的会话")
        if barge:
            await self._barge_in()
        self.last_activity = time.time()
        self.transcript_add("sys", f"口播: {label}")
        self._song_epoch += 1
        my_song_epoch = self._song_epoch
        self._song_playing = True

        async def run():
            self._speak_seq += 1
            if not await self._own_audio(preempt=True):
                if self._song_epoch == my_song_epoch:
                    self._song_playing = False
                return
            evt = asyncio.Event()
            self._current_event = evt
            try:
                if script.strip():
                    self.transcript_add("dh", script.strip())
                    await self._out_text(script.strip(), "口播整段字幕")
                self.speaking_text = f"[口播] {label}"
                await self._feed_pcm(pcm, evt, None)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self._log_exc("say_pcm 播放", e)
                self.transcript_add("sys", f"口播失败: {type(e).__name__}: {str(e)[:160]}")
            finally:
                if self._song_epoch == my_song_epoch:
                    self._song_playing = False
                self._release_audio()
                self.speaking_text = ""
                self.caption = ""
                self.caption_lines = []
                self.caption_idx = -1

        self._speak_task = asyncio.create_task(run())
        return {"ok": True, "seconds": round(audio.pcm_seconds(pcm), 2)}
