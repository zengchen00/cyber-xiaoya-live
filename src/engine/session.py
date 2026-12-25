"""会话生命周期: 创建/conn_init/事件泵/看门狗/重连/挂断。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import time


from .. import config
from .. import rtc_tokens
from ..vidu import client as vidu_client
from ..vidu import signaling
from .helpers import nonce_suffix, json_truncate



class SessionMixin:

    def _build_body(self, overrides: dict) -> tuple[dict, dict]:
        conf = config.load()
        model = (overrides.get("model") or conf.get("model") or "vidu-s2").strip()
        avatar = conf.get("avatar") or {}
        image_uri = (overrides.get("image_uri") or avatar.get("image_uri") or "").strip()
        avatar_id = (overrides.get("avatar_id") or avatar.get("avatar_id") or "").strip()
        body: dict = {"model": model}
        if image_uri:
            body["image_uri"] = image_uri
        elif avatar_id:
            body["avatar_id"] = avatar_id
        else:
            raise RuntimeError("未配置形象: avatar.avatar_id / avatar.image_uri 至少一项")
        act = conf.get("action") or {}
        if act.get("enabled"):
            body["action"] = {"enabled": True, "library_id": str(act.get("library_id") or "0")}
        rtc_config = conf.get("rtc") or {}
        mode = (overrides.get("mode") or rtc_config.get("mode") or "managed").strip()
        extra = {"mode": mode}
        if mode == "managed":
            mr: dict = {}
            mp = (overrides.get("managed_provider") or rtc_config.get("managed_provider") or "").strip()
            if mp:
                mr["provider"] = mp
            if (rtc_config.get("managed_recording")):
                mr["enable_recording"] = True
            body["managed_rtc"] = mr
        else:
            provider = (overrides.get("customer_provider")
                        or rtc_config.get("customer_provider") or "artc").strip().lower()
            channel_id = (overrides.get("channel_id") or "").strip() or f"dh-{nonce_suffix()}"
            pusher_uid = f"vidu-push-{nonce_suffix()}"
            viewer_uid = f"viewer-{nonce_suffix()}"
            signed = rtc_tokens.sign_viewers(provider, rtc_config, channel_id,
                                             [pusher_uid, viewer_uid])
            cr: dict = {"provider": provider, "channel_id": channel_id,
                        "user_id": pusher_uid, "token": signed[pusher_uid]["token"]}
            if provider == "artc":
                cr["app_id"] = (rtc_config.get("artc") or {}).get("app_id", "")
            body["customer_rtc"] = cr
            extra.update({"provider": provider, "channel_id": channel_id,
                          "viewer_uid": viewer_uid,
                          "viewer_sign": signed[viewer_uid]})
        return body, extra

    async def start(self, overrides: dict | None = None) -> dict:
        overrides = overrides or {}
        if self.phase == "live":
            await self.stop("reconnect")
        self.phase = "creating"
        self.error = ""
        self.ended = None
        rec_config = (config.load().get("rtc") or {})
        self.record = {"enabled": bool(rec_config.get("managed_recording")), "state": "idle",
                       "live_id": "", "files": [], "error": "", "updated": time.time()}
        # 本次连接在 conn_init 成功后才挂到 self.signaling; 失败路径必须自己关掉(issue #2)
        connection = None
        try:
            conf = config.load()
            vidu_client.configure(conf.get("vidu") or {})
            body, extra = self._build_body(overrides)
            self.model = body.get("model", "")
            self.mode = extra["mode"]
            try:
                resp = await vidu_client.create_component(body)
            except RuntimeError as _e:
                # 2026-10-30: 换了 API key(新账号)后, 旧的 action.library_id 不属于该账号 →
                # Vidu 返回 403 "action library forbidden", 整个连线就失败。
                # 这里降级: 去掉 action 段再建一次, 并明确提示去新建/换库。
                _msg = str(_e)
                if "action library" in _msg.lower() and "action" in body:
                    body.pop("action", None)
                    print(f"[vidu] ⚠ 动作库无权限({_msg[:120]}) → 本次连线不带动作库, 动作可能不生效; "
                          f"请在新账号下建一个动作库并更新 config.action.library_id", flush=True)
                    self.transcript_add("sys", "⚠ 动作库无权限：本次连线没带动作库，动作指令可能无效")
                    resp = await vidu_client.create_component(body)
                else:
                    raise
            live = resp.get("live") or {}
            self.live_id = str(live.get("id") or "")
            if not self.live_id:
                raise RuntimeError(f"创建响应缺 live.id: {json_truncate(resp)}")
            self.transcript_add("sys", f"会话已创建 live_id={self.live_id} model={self.model} mode={self.mode}")
            if self.record.get("enabled"):
                self.record.update({"state": "recording", "live_id": self.live_id, "updated": time.time()})
                if self.mode == "managed":
                    self.transcript_add("sys", "⏺ 本场已开启服务端录播 · 播完自动下载到本地")
                else:
                    self.transcript_add("sys", "⚠ 录播只在 managed RTC 模式可用，本场是 customer 模式 → 不会录")
            # --- WS ---
            vconf = conf.get("vidu") or {}
            connection = signaling.ComponentSignaling(vconf.get("host", "api.vidu.cn"), self.live_id,
                                               vconf.get("ws_path", ""),
                                               api_key=vidu_client.effective_key())
            await connection.connect()
            self.transcript_add("sys", "WS 已连接, 发送 conn_init…")
            await connection.conn_init(retries=15, interval=2.0)
            self.signaling = connection
            self.started_at = time.time()
            # 新会话: 参考图是**会话级**的, 上一场的挂载/回执全部作废
            self._prompt_mounted = []
            self._prompt_last = {}
            self._prompt_ack = {}
            self.last_activity = time.time()
            self.phase = "live"
            self._danmaku_buf.clear()       # 新一场, 丢弃上一场的残留弹幕
            self._danmaku_vipq.clear()
            self._danmaku_last_read = 0.0
            self._gift_diamonds = 0
            self._gift_count = 0
            try:
                self.llm.reset_stats()        # 本场 token 用量/记忆轮数归零
            except Exception:                 # noqa: BLE001
                pass
            self._patron_welcomed.clear()     # 新一场: 会员欢迎重新计
            self._manual_log_path = None      # 换场: 新的手点记录文件, 旧场记录保留
            self._manual_log_count = 0
            self._danmaku_song_note = False
            self._song_epoch += 1       # 旧场次的歌曲任务失效
            self._song_playing = False
            self.transcript_add("sys", "conn_init_ack 成功, 渲染侧就绪")
            # --- 舞台页入会凭证 ---
            if self.mode == "managed":
                mr = resp.get("managed_rtc") or {}
                self.rtc = {"source": "managed", "provider": mr.get("provider", "artc"),
                            "app_id": mr.get("app_id", ""), "channel_id": mr.get("channel_id", ""),
                            "user_id": mr.get("user_id", ""), "token": mr.get("token", ""),
                            "timestamp": mr.get("token_expire_at", "")}
            else:
                s = extra["viewer_sign"]
                rc = conf.get("rtc") or {}
                # 观看端 AppID 要和签 UserSig/token 用的那个一致:
                # TRTC 是 trtc.sdk_app_id, ARTC 是 artc.app_id。
                # (issue #1: 原来一律取 artc.app_id → customer+trtc 下舞台页拿到空串, enterRoom 传 0)
                if extra["provider"] == "trtc":
                    viewer_app_id = str((rc.get("trtc") or {}).get("sdk_app_id") or "")
                else:
                    viewer_app_id = str((rc.get("artc") or {}).get("app_id") or "")
                self.rtc = {"source": "customer", "provider": extra["provider"],
                            "app_id": viewer_app_id,
                            "channel_id": extra["channel_id"], "user_id": extra["viewer_uid"],
                            "token": s["token"], "timestamp": s["timestamp"],
                            "shape": s.get("shape", "authinfo")}
            # --- 后台任务 ---
            self._pump_task = asyncio.create_task(self._pump())
            self._watch_task = asyncio.create_task(self._watchdog())
            self._idle_task = asyncio.create_task(self._idle_chat_loop())
            # 弹幕看门狗(2026-10-20): 每场起一份; 有弹幕在等而 worker 不在 → 立刻拉起
            if self._danmaku_wd_task is None or self._danmaku_wd_task.done():
                self._danmaku_wd_task = asyncio.create_task(self._danmaku_watchdog_loop())
            self._choreography_task = asyncio.create_task(self._choreography_loop())    # 固定编排(2026-11-01)
            self._audio_guard_task = asyncio.create_task(self._audio_guard_loop())
            # --- 开场白 ---
            greeting = ((conf.get("session") or {}).get("greeting") or "").strip()
            if greeting:
                self._speak_task = asyncio.create_task(self._safe_say_text(greeting))
            return {"live_id": self.live_id, "model": self.model, "mode": self.mode,
                    "rtc": self.rtc}
        except Exception as e:  # noqa: BLE001
            self.phase = "idle"
            self.error = f"{type(e).__name__}: {e}"
            self.transcript_add("sys", f"启动失败: {self.error}")
            # conn_init 失败时 self.signaling 还没赋值 → 必须把本次局部 connection 也关掉,
            # 否则引擎已回 idle, WebSocket 与监听任务却还留着(issue #2)
            closing_sigs = [self.signaling] if self.signaling else []
            if connection is not None and connection is not self.signaling:
                closing_sigs.append(connection)
            for _sig in closing_sigs:
                try:
                    await _sig.close()
                except Exception:
                    pass
            self.signaling = None
            raise

    def _ws_stalled(self, connection) -> bool:
        """WS 是否"半死": 下行很久无回包 + 推音频速度明显低于实时。

        只判 idle_recv 会误伤 —— Vidu 纯 TTS 期间本来就可能长时间不回包(实测 252s),
        所以要叠加"推流速率"这个硬指标: 正常 ≈1.0x 实时, 被对端卡住会掉到 0.3x 以下。
        """
        try:
            if self.phase != "live" or connection is None or not getattr(connection, "init_ok", False):
                return False
            now = time.time()
            idle = now - (getattr(connection, "last_recv", 0) or 0)
            if idle < 75:
                return False
            self._ws_rate_samples.append((now, (getattr(connection, "audio_bytes", 0) or 0) / 48000.0))
            if len(self._ws_rate_samples) < 3:
                return False
            t0, a0 = self._ws_rate_samples[0]
            dt = now - t0
            if dt < 20:
                return False
            rate = ((self._ws_rate_samples[-1][1] - a0) / dt) if dt > 0 else 1.0
            if rate > 0.55:
                return False
            if now - self._ws_last_reconnect < 60:
                return False
            print(f"[live] ⚠ WS 收包 {idle:.0f}s 无回包 + 推流仅 {rate:.2f}x 实时 → 判定断流", flush=True)
            return True
        except Exception:                       # noqa: BLE001
            return False

    async def _ws_reconnect(self, old):
        """原地重建 component WS(同一个 live_id), 失败返回 None。"""
        now = time.time()
        if now - self._ws_last_reconnect < 20 or self._ws_reconnects >= 6 or not self.live_id:
            return None
        self._ws_last_reconnect = now
        self._ws_reconnects += 1
        vconf = config.load().get("vidu") or {}
        try:
            vidu_client.configure(vconf)   # 与 start() 一致: key 解析走 config → key_env → VIDU_API_KEY
            new = signaling.ComponentSignaling(
                vconf.get("host", "api.vidu.cn"), self.live_id, vconf.get("ws_path", ""),
                api_key=vidu_client.effective_key())
            await new.connect()
            await new.conn_init(retries=6, interval=1.5)
        except Exception as e:                  # noqa: BLE001
            print(f"[live] ⚠ WS 重连失败: {type(e).__name__}: {e}", flush=True)
            self.transcript_add("sys", f"WS 重连失败: {str(e)[:100]}")
            return None
        try:
            await old.close()
        except Exception:                       # noqa: BLE001
            pass
        self.signaling = new
        self._ws_rate_samples.clear()
        self._audio_last_feed = time.time()
        print(f"[live] 🔄 WS 已重连(本场第 {self._ws_reconnects} 次)", flush=True)
        self.transcript_add("sys", "🔄 WS 断流已自动重连")
        return new

    async def _audio_guard_loop(self) -> None:
        """喂流权守卫(2026-10-30): 持有者占着权却长时间不出音频 → 收回。

        线上事故: 弹幕批拿到喂流权后去等 LLM(503 抖动时可能 60s+), 期间礼物/空闲搭话全排队,
        表现就是"整体卡住"。这里不依赖"有没有弹幕在等", 一直盯着。
        """
        while True:
            try:
                await asyncio.sleep(5)
                if self.phase != "live":
                    continue
                owner = self._audio_owner
                if owner is None:
                    continue
                if owner.done():
                    self._audio_owner = None
                    self._audio_owner_since = 0.0
                    continue
                if owner is self._speak_task and self._song_playing:
                    continue
                stale = time.time() - (self._audio_last_feed or 0)
                hold = time.time() - (self._audio_owner_since or 0)
                if stale > 30 and hold > 30:
                    try:
                        nm = getattr(owner.get_coro(), "__qualname__", "") or repr(owner)
                    except Exception:           # noqa: BLE001
                        nm = repr(owner)
                    print(f"[audio] 🐕 喂流权被 {nm} 占了 {hold:.0f}s、{stale:.1f}s 没出音频 → 收回",
                          flush=True)
                    self.transcript_add("sys", f"🐕 喂流权卡死已收回({nm.split('.')[-1]})")
                    owner.cancel()
                    try:
                        if self.signaling and self.phase == "live":
                            await self.signaling.interrupt()
                    except Exception:           # noqa: BLE001
                        pass
                    self._audio_owner = None
                    self._audio_owner_since = 0.0
                    self._audio_last_feed = time.time()
            except asyncio.CancelledError:
                raise
            except Exception as e:              # noqa: BLE001
                print(f"[audio] 守卫异常: {type(e).__name__}: {e}", flush=True)

    async def _pump(self) -> None:
        connection = self.signaling
        while self.phase == "live" and connection is not None:
            try:
                ev = await asyncio.wait_for(connection.events.get(), timeout=1.0)
            except asyncio.TimeoutError:
                # 2026-10-30 收包看门狗: 下行长时间无回包 + 推流速率明显低于实时
                # → 判定 WS 半死(能发不能收), 原地重连, 不再整条链路重启。
                if self._ws_stalled(connection):
                    _new = await self._ws_reconnect(connection)
                    if _new is None:
                        await self.finalize("ws_stalled")
                        return
                    connection = _new
                continue
            t = ev.get("type")
            if t == signaling.TYPE_FORCE_HANGUP:
                reason = ((ev.get("payload") or {}).get("hangup") or {}).get("hangup_reason", "?")
                print(f"[live] ❌ 服务端强制挂断: {reason}{self._close_note(connection)}", flush=True)
                self.transcript_add("sys", f"服务端强制挂断: {reason}"
                                   f"{self._close_note(connection)}")
                await self.finalize("server_force_hangup")
                return
            if t == -1:
                if self.phase == "live":
                    print(f"[live] ❌ WS 断开{self._close_note(connection)}", flush=True)
                    self.transcript_add("sys", f"WS 断开{self._close_note(connection)}")
                    _new = await self._ws_reconnect(connection)      # 先试原地重连
                    if _new is not None:
                        connection = _new
                        continue
                    await self.finalize("ws_closed")
                return
            # 参考图回执(2026-10-17 实锤): type=12 prompt_operation_ack {success:true/false}
            # 交接笔记说"成功无回执", 但实测**有** —— 用它确认换装/商品/背景到底成没成。
            if t == signaling.TYPE_PROMPT_OPERATION_ACK:
                ack = ((ev.get("payload") or {}).get("prompt_operation_ack") or {})
                ok = bool(ack.get("success"))
                self._prompt_ack = {"success": ok, "at": time.time(), "raw": json_truncate(ev, 300)}
                if not ok:
                    # 失败就撤销"已挂载"记录 —— 否则下一轮会白白先 remove + 等 16 秒
                    self._prompt_mounted = []
                print(f"[prompt] {'✅' if ok else '❌'} 服务端回执 success={ok}"
                      f"{'' if ok else ' ← 地址/顺序/图片内容有问题(详见 server raw)'}", flush=True)
                self.transcript_add("sys", f"🖼 参考图{'已生效 ✅' if ok else '失败 ❌'}(服务端回执)")
                continue
            if t == signaling.TYPE_PROMPT_OPERATION_ERR:
                self._prompt_ack = {"success": False, "at": time.time(), "err": json_truncate(ev, 200)}
                print(f"[prompt] ❌ 服务端报错(type14): {json_truncate(ev, 200)}", flush=True)
                self.transcript_add("sys", "🖼 参考图报错(type=14)：多半是顺序问题（先 remove 再等 15~20s）")
                continue
            # 其他未知信号: 记录到字幕流(srv), 组件版协议里理论上只有 2/6
            self.transcript_add("srv", json_truncate(ev))

    def _close_note(self, connection) -> str:
        """断线取证摘要 → 接在"WS 断开/服务端强制挂断"后面, 区分"对端关"还是"我们这边关"。"""
        try:
            ci = getattr(connection, "close_info", None) or {}
            if not ci:
                return ""
            bits = [str(ci.get("who") or "")]
            if ci.get("code") is not None:
                bits.append(f"code={ci['code']}")
            if ci.get("reason"):
                bits.append(f"reason={ci['reason']}")
            if ci.get("error"):
                bits.append(ci["error"])
            return "（" + " ".join(b for b in bits if b) + "）"
        except Exception:  # noqa: BLE001
            return ""

    async def _watchdog(self) -> None:
        # ⚠ 2026-10-10: 1 秒一拍(原 5 秒) + **心跳卡顿检测**。
        #   为什么要测: "喂流落后"只在**正在喂 PCM 时**才会出现; 若事件循环在
        #   空闲态(等 LLM/TTS)被卡住, 用户看到的是"没有落后告警, 但突然断流"。
        #   事件循环卡住 → 心跳(ping 回 pong)发不出去 → 服务端约 15~30s 判死并关
        #   连接, 表现就是"断流"。这里把它记成面板可见的证据。
        #   为什么要测: "喂流落后"只在**正在喂 PCM 时**才会出现; 若事件循环在
        #   空闲态(等 LLM/TTS、或同步任务)被卡住, 用户看到的是"没有落后告警, 但
        #   会突然断流"。事件循环卡住 → 心跳(ping 回 pong)发不出去 → 服务端约
        #   15~30s 判死并关连接, 表现就是"断流"。这里把它记录下来变成面板可见证据。
        self._beat_last = time.time()
        while self.phase == "live":
            try:
                await asyncio.sleep(1.0)
            except asyncio.CancelledError:
                return
            if self.phase != "live":
                return
            now = time.time()
            blocked = now - self._beat_last - 1.0
            if blocked > 1.2:
                if now - self._feed_lag_warn > 10:
                    self._feed_lag_warn = now
                    self._feed_lag_n += 1
                    self.transcript_add("sys", f"⚠ 事件循环卡顿 {blocked * 1000:.0f}ms"
                                       f"（喂流/心跳被堵, 连着几次就断流）")
            self._beat_last = now
            conf = config.load().get("session") or {}
            idle_max = int(conf.get("idle_timeout_seconds", 300))
            hard_max = int(conf.get("max_duration_seconds", 1800))
            if now - self.last_activity > idle_max:
                print(f"[live] ⏹ 闲置超 {idle_max}s 自动挂断", flush=True)
                self.transcript_add("sys", f"闲置超 {idle_max}s 自动挂断")
                await self.stop("idle_timeout")
                return
            if now - self.started_at > hard_max:
                print(f"[live] ⏹ 单场上限 {hard_max}s 自动挂断", flush=True)
                self.transcript_add("sys", f"单场上限 {hard_max}s 自动挂断")
                await self.stop("max_duration")
                return

    async def finalize(self, reason: str) -> None:
        if self.phase != "live" and not self.live_id:
            return
        phase_before = self.phase
        self.phase = "idle"
        print(f"[live] 会话结束({reason})", flush=True)
        self._danmaku_buf.clear()
        self._danmaku_vipq.clear()
        self._danmaku_song_note = False
        self._song_epoch += 1           # 旧场次歌曲标记失效
        self._song_playing = False
        self._chat_busy = False
        await self._cancel_speak()
        self._audio_owner = None            # 兜底清喂流权(正常由各任务 finally 释放)
        if self.ended is None and self.live_id:
            try:
                l = (await vidu_client.get_live(self.live_id)).get("live", {})
                self.last_live = l
                self.ended = {"reason": reason, "status": l.get("status", ""),
                              "billed_seconds": l.get("billed_seconds"),
                              "credits_cost": l.get("credits_cost"),
                              "end_time": l.get("end_time")}
            except Exception as e:  # noqa: BLE001
                self.ended = {"reason": reason, "error": str(e)[:200]}
        if self.signaling:
            await self.signaling.close()
        self.signaling = None
        for t in (self._pump_task, self._watch_task, self._idle_task):
            if t:
                try:
                    t.cancel()
                except Exception:
                    pass
        self._pump_task = self._watch_task = self._idle_task = None
        # 录播自动下载: 会话结束后服务端要一点时间封盘, 所以丢到后台慢慢轮询
        if self.record.get("enabled") and self.live_id:
            try:
                self.record.update({"state": "waiting", "updated": time.time()})
                self._recording_task = asyncio.create_task(self._fetch_recording(self.live_id))
            except Exception as e:                       # noqa: BLE001
                self.record.update({"state": "error", "error": f"启动下载失败: {e}"[:160],
                                    "updated": time.time()})
        if phase_before == "live":
            self.transcript_add("sys", f"会话结束({reason})")

    async def stop(self, reason: str = "user_end") -> dict:
        if not self.live_id or self.phase != "live":
            await self.finalize(reason)
            return {"ok": True, "note": "没有进行中的会话", "ended": self.ended}
        try:
            await self.signaling.hangup(reason)
        except Exception:
            pass
        await asyncio.sleep(0.4)
        await self.finalize(reason)
        return {"ok": True, "ended": self.ended}
