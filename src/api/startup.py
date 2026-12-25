"""后台循环: Vidu 积分轮询 + TTS 显存看门狗 + gradio 缓存兜底清理。

由 bridge.py 的 startup 事件创建任务; 不含路由。engine 经 deps 在调用时取。
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
import time

from .. import config
from ..tts import provider_name as tts_provider
from ..vidu import client as vidu_client
from . import deps
from .deps import _configure_vu, _credits_state


async def _credits_loop() -> None:
    """Vidu 积分轮询(2026-11-01): 每 stats.credits_poll_s 秒查一次余额。

    本场消耗 = 开播时余额 - 当前余额; 只在 live 期间记 start。
    """
    while True:
        try:
            c = (config.load().get("stats") or {})
            interval = max(30, int(c.get("credits_poll_s") or 60))
            if deps.ENGINE.phase != "live":
                await asyncio.sleep(5)
                continue
            # 开播第一次: 尽快取基线(2s), 之后按 interval
            await asyncio.sleep(2 if _credits_state.get("start") is None else interval)
            _configure_vu()
            try:
                r = await vidu_client.credits()
            except Exception as e:                      # noqa: BLE001
                _credits_state["err"] = str(e)[:120]
                continue
            rem = None
            for x in (r.get("remains") or []):
                if x.get("credit_remain") is not None:
                    rem = int(x["credit_remain"]); break
            if rem is None:
                continue
            if _credits_state.get("start") is None:
                _credits_state["start"] = rem
            _credits_state.update({"remain": rem, "at": time.time(),
                                   "spent": max(0, int(_credits_state["start"]) - rem),
                                   "err": ""})
        except asyncio.CancelledError:
            raise
        except Exception:                                # noqa: BLE001
            await asyncio.sleep(10)


# ══════════════════════ TTS 显存看门狗(2026-10-29) ══════════════════════
# 背景: OmniVoice 跑久了显存从 5.2GB 涨到 15.7/16.3GB(反复换音色后尤其明显),
# 快打满时每次合成都要腾挪显存 → 偶发 9~35s 停顿(听感就是她突然不说话)。
# 对策: 定期看 ①显存占用 ②最近几次合成耗时, 任一超标 → 重启 WSL 里的 OmniVoice。
# 只在"她没在说话、没在放歌"时动手, 带冷却, 绝不打断正在说的话。

OMNI_RESTART_PS1 = r"<语音桥目录>\start-omnivoice-wsl.ps1"
OMNI_WSL_DISTRO = "Ubuntu-22.04"


def _health_config() -> dict:
    tts_config = config.load().get("tts") or {}
    c = (tts_config.get("health") or {})
    # 本机 TTS(say/edge/mlx)与云端 TTS(siliconflow/bailian)没有"引擎进程"可重启,
    # 看门狗对它们无意义 → 直接停用(2026-12 补上云端 provider, 原来漏了 siliconflow)
    native = tts_provider(tts_config) in ("say", "edge", "mlx", "siliconflow", "bailian")
    return {
        "enabled": bool(c.get("enabled", True)) and not native,
        "check_sec": int(c.get("check_sec", 60) or 60),
        "vram_mb_max": int(c.get("vram_mb_max", 15800) or 15800),
        "slow_ms": int(c.get("slow_ms", 4000) or 4000),
        "slow_n": int(c.get("slow_n", 3) or 3),
        "cooldown_sec": int(c.get("cooldown_sec", 900) or 900),
    }


def _vram_used_mb():
    """nvidia-smi 读显存(MiB)。读不到返回 None(别因此误判)。
    2026-10-29: 计划任务里 PATH 可能不含 System32, 加绝对路径兜底并留诊断日志。"""
    cands = [
        ["nvidia-smi"],
        [r"C:\Windows\System32\nvidia-smi.exe"],
        [r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"],
    ]
    for exe in cands:
        try:
            r = subprocess.run(
                exe + ["--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode != 0:
                print(f"[tts] nvidia-smi({exe[0]}) rc={r.returncode} err={r.stderr[:120]!r}",
                      flush=True)
                continue
            vals = [int(x.strip()) for x in r.stdout.splitlines() if x.strip().isdigit()]
            if vals:
                return max(vals)
            print(f"[tts] nvidia-smi({exe[0]}) 输出异常: {r.stdout[:120]!r}", flush=True)
        except FileNotFoundError:
            continue
        except Exception as e:                          # noqa: BLE001
            print(f"[tts] nvidia-smi({exe[0]}) 异常: {type(e).__name__}: {e}", flush=True)
            continue
    return None


def _port_open(host: str, port: int, timeout: float = 1.5) -> bool:
    import socket as _s
    try:
        with _s.create_connection((host, port), timeout=timeout):
            return True
    except Exception:                                  # noqa: BLE001
        return False


def _restart_omnivoice_sync() -> bool:
    """杀 WSL 里的 OmniVoice → 用现成脚本重新拉起 → 等 9877 就绪。阻塞, 放线程跑。"""
    if sys.platform != "win32":
        # macOS/Linux 上没有 WSL/powershell: 重启逻辑不适用(非 Windows 用户自行重启服务)
        print("[tts] 非 Windows 环境, 跳过 OmniVoice 自动重启", flush=True)
        return False
    print("[tts] ♻ 开始重启 OmniVoice(WSL)…", flush=True)
    try:
        subprocess.run(["wsl", "-d", OMNI_WSL_DISTRO, "--", "bash", "-c",
                        "pkill -f demo_flashinfer.py"],
                       capture_output=True, timeout=25,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:                              # noqa: BLE001
        print(f"[tts] 杀旧进程失败(继续拉起): {type(e).__name__}: {e}", flush=True)
    time.sleep(2)
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                          "-WindowStyle", "Hidden", "-File", OMNI_RESTART_PS1],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:                              # noqa: BLE001
        print(f"[tts] 拉起脚本失败: {type(e).__name__}: {e}", flush=True)
        return False
    for _ in range(90):                                 # 最多 180s
        if _port_open("127.0.0.1", 9877):
            time.sleep(2)
            return True
        time.sleep(2)
    return False


async def _tts_health_loop():
    """见上方说明。状态写 engine.tts_health, 经 /api/live/status 暴露。"""
    print("[tts] 看门狗已启动(45s 后开始巡检)", flush=True)
    await asyncio.sleep(45)                              # 启动别急着判
    while True:
        cfg = _health_config()
        if not cfg["enabled"]:
            await asyncio.sleep(cfg["check_sec"])
            continue
        try:
            vram = await asyncio.to_thread(_vram_used_mb)
            tts = deps.ENGINE.tts
            slow = tts.slow_recent(cfg["slow_ms"], cfg["slow_n"])
            recent = list(tts.recent_ms)[-cfg["slow_n"]:]
            deps.ENGINE.tts_health.update({
                "vram_mb": vram,
                "last_slow_ms": (max(recent) if recent else None),
                "restarts": getattr(tts, "restart_count", 0),
                "last_restart_at": getattr(tts, "last_restart_at", 0) or None,
            })
            fails = getattr(tts, "fail_streak", 0)
            # 2026-10-29 实测: 显存 15.3GB/16.3GB 时合成仍只有 1.5s → **显存高不等于卡**,
            # 所以主判据是"连续慢/连续失败", 显存只在逼近上限(默认 15800MB)时兜底。
            over = vram is not None and vram >= cfg["vram_mb_max"]
            if over or slow or fails >= 3:
                print(f"[tts] 巡检 vram={vram}MB slow={slow} fails={fails}", flush=True)
            elif int(time.time()) % 1800 < cfg["check_sec"]:
                print(f"[tts] 巡检(常规) vram={vram}MB slow={slow}", flush=True)
            if not (over or slow or fails >= 3):
                deps.ENGINE.tts_health["state"] = "ok"
                deps.ENGINE.tts_health["note"] = ""
                await asyncio.sleep(cfg["check_sec"])
                continue
            since = time.time() - (getattr(tts, "last_restart_at", 0) or 0)
            if since < cfg["cooldown_sec"]:
                deps.ENGINE.tts_health["state"] = "throttled"
                deps.ENGINE.tts_health["note"] = f"需重启但冷却中({int(since)}s/{cfg['cooldown_sec']}s)"
                await asyncio.sleep(cfg["check_sec"])
                continue
            if deps.ENGINE._speaking_now() or deps.ENGINE._song_playing or deps.ENGINE._chat_busy:
                deps.ENGINE.tts_health["state"] = "deferred"
                deps.ENGINE.tts_health["note"] = "她正在说/唱, 等空闲再重启"
                await asyncio.sleep(15)
                continue
            why = []
            if over:
                why.append(f"显存 {vram}MB >= {cfg['vram_mb_max']}")
            if slow:
                why.append(f"最近 {cfg['slow_n']} 次合成都 > {cfg['slow_ms']}ms")
            if fails >= 3:
                why.append(f"连续 {fails} 次合成失败")
            reason = "; ".join(why)
            print(f"[tts] ⚠ 触发自动重启 OmniVoice: {reason}", flush=True)
            deps.ENGINE.tts_health["state"] = "restarting"
            deps.ENGINE.tts_health["note"] = reason
            ok = await asyncio.to_thread(_restart_omnivoice_sync)
            tts.restart_count = getattr(tts, "restart_count", 0) + 1
            tts.last_restart_at = time.time()
            tts.recent_ms.clear()
            try:
                tts._reset_client()
            except Exception:                            # noqa: BLE001
                pass
            deps.ENGINE.tts_health.update({
                "state": "ok" if ok else "error",
                "restarts": tts.restart_count,
                "last_restart_at": tts.last_restart_at,
                "note": "已重启" if ok else "重启失败",
            })
            print(f"[tts] {'✅ OmniVoice 已重启' if ok else '❌ OmniVoice 重启失败'}", flush=True)
            try:
                deps.ENGINE.transcript_add("sys", (f"♻ TTS 服务已自愈重启（{reason}）" if ok
                                      else "❌ TTS 服务重启失败，请手动检查"))
            except Exception:                            # noqa: BLE001
                pass
            await asyncio.sleep(60)
        except Exception as e:                           # noqa: BLE001
            print(f"[tts] 看门狗异常(忽略): {type(e).__name__}: {e}", flush=True)
            await asyncio.sleep(cfg["check_sec"])


async def _tts_cache_gc_loop():
    """gradio 客户端缓存兜底清理(详见 omnivoice.sweep_client_cache)。
    启动即清一次, 之后每 30 分钟一次。为什么不能只靠合成后的逐个删:
    `%TEMP%\\gradio` 与 D:\\speech-to-speech 那个语音桥(8765)**共用同一个目录**,
    它下载的 wav 我们没机会删 → 这里按年龄兜底(>2 小时)。开销: 每 30 分钟一次目录遍历。"""
    from ..tts import omnivoice as _ov
    while True:
        try:
            n = await asyncio.to_thread(_ov.sweep_client_cache, 7200)
            if n:
                print(f"[tts] 清理 gradio 客户端缓存: {n} 个超过 2 小时的旧文件", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"[tts] 缓存清理异常(忽略): {type(e).__name__}: {e}", flush=True)
        await asyncio.sleep(1800)
