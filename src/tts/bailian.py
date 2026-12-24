"""阿里百炼 DashScope TTS(Qwen-TTS)适配 —— 2026-12 从本地 OmniVoice 切到云端。

为什么要有它: 不折腾本地 GPU/WSL, 百炼 Qwen-TTS 生成式韵律接近真人, 按字符计费,
一场直播几毛到几元。纯 HTTP 调用, 不引入 dashscope SDK 依赖。

接口(非实时语音合成, 见 help.aliyun.com/zh/model-studio/qwen-tts-api):
    POST {base}/services/aigc/multimodal-generation/generation
    body = {"model": "qwen3-tts-flash",
            "input": {"text": ..., "voice": "Cherry", "language_type": "Chinese"}}
    返回 output.audio.url(wav, 24h 有效) 或 output.audio.data(base64 音频)。
wav → ffmpeg 统一转 PCM s16le/24kHz/mono(与其它 provider 出口一致);
base64  data 按文档流式播放示例即 24kHz mono s16le 裸 PCM, 带 RIFF 头则走 ffmpeg。

配置(config.json → tts):
    "provider": "bailian",
    "voice": "bl_cherry",               ← 音色预设名(见 BUILTIN_VOICES)
    "bailian_api_key": "",              ← 留空走环境变量
    "bailian_key_env": "DASHSCOPE_API_KEY",  ← key 存在别的变量名下时指定它
    "bailian_model": "qwen3-tts-flash",
    "bailian_voice": "Cherry",          ← 自定义音色时直接填平台音色名
    "bailian_language": "Chinese",
    "bailian_base": ""                  ← 默认 https://dashscope.aliyuncs.com/api/v1
"""
from __future__ import annotations

import asyncio
import base64
import collections
import json
import os
import pathlib
import time

import httpx

from . import audio

try:                                                   # 与 src/llm.py 同一套证书策略
    import certifi
    _VERIFY = certifi.where()
except Exception:                                      # noqa: BLE001
    _VERIFY = True

DEFAULT_BASE = "https://dashscope.aliyuncs.com/api/v1"
DEFAULT_MODEL = "qwen3-tts-flash"
DEFAULT_VOICE = "Cherry"

# 系统预置音色(qwen-tts 系列通用)。label 是大致风格, 以实听为准。
BUILTIN_VOICES: dict[str, dict] = {
    "bl_cherry": {"name": "bl_cherry", "label": "百炼·Cherry·甜美女声",
                  "kind": "bailian", "voice": "Cherry"},
    "bl_serena": {"name": "bl_serena", "label": "百炼·Serena·温柔女声",
                  "kind": "bailian", "voice": "Serena"},
    "bl_chelsie": {"name": "bl_chelsie", "label": "百炼·Chelsie·知性女声",
                   "kind": "bailian", "voice": "Chelsie"},
    "bl_ethan": {"name": "bl_ethan", "label": "百炼·Ethan·阳光男声",
                 "kind": "bailian", "voice": "Ethan"},
}


def _env_key(names: list[str]) -> str:
    for n in names:
        v = (os.environ.get(n) or "").strip()
        if v:
            return v
    return ""


def _key_names(cfg: dict) -> list[str]:
    names: list[str] = []
    ke = (cfg or {}).get("bailian_key_env")
    if isinstance(ke, str) and ke.strip():
        names.append(ke.strip())
    elif isinstance(ke, (list, tuple)):
        names.extend(str(x).strip() for x in ke if str(x).strip())
    return names + ["DASHSCOPE_API_KEY", "BAILIAN_API_KEY"]


def scan_voices(voices_dir: str) -> dict[str, dict]:
    """音色目录兼容: 子文件夹含 bl.json 的也算一个预设。"""
    out: dict[str, dict] = {}
    base = pathlib.Path(voices_dir or "")
    if not base.is_dir():
        return out
    for entry in sorted(base.iterdir()):
        f = entry / "bl.json"
        if not (entry.is_dir() and f.is_file()):
            continue
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception:                                  # noqa: BLE001
            continue
        out[entry.name] = {
            "name": entry.name,
            "label": str(p.get("label") or entry.name),
            "kind": "bailian",
            "voice": str(p.get("voice") or DEFAULT_VOICE),
            "language": str(p.get("language") or "Chinese"),
        }
    return out


class BailianTTS:
    """与 OmniVoiceTTS / MacSayTTS / EdgeTTS / SiliconFlowTTS 鸭子类型一致。"""

    def __init__(self, cfg: dict):
        cfg = cfg or {}
        self.cfg_base = (cfg.get("bailian_base") or DEFAULT_BASE).rstrip("/")
        self.key_env_names = _key_names(cfg)
        self.api_key = (cfg.get("bailian_api_key") or "").strip() or _env_key(self.key_env_names)
        self.model = str(cfg.get("bailian_model") or DEFAULT_MODEL)
        self.default_voice = str(cfg.get("bailian_voice") or DEFAULT_VOICE)
        self.default_language = str(cfg.get("bailian_language") or "Chinese")
        self.timeout_sec = 60.0
        self.recent_ms = collections.deque(maxlen=12)
        self.restart_count = 0
        self.last_restart_at = 0.0
        self.fail_streak = 0
        self._lock = asyncio.Lock()

    def slow_recent(self, limit_ms: int, n: int) -> bool:
        if n <= 0:
            return False
        vals = list(self.recent_ms)[-n:]
        return len(vals) >= n and all(v > limit_ms for v in vals)

    def active_base(self) -> str:
        return f"bailian({self.model})"

    def _params(self, preset: dict) -> dict:
        preset = preset or {}
        return {
            "voice": str(preset.get("voice") or self.default_voice),
            "language": str(preset.get("language") or self.default_language),
        }

    async def synth_pcm(self, text: str, preset: dict) -> bytes:
        if not text.strip():
            return b""
        if not self.api_key:                       # 启动后补设环境变量也能生效
            self.api_key = _env_key(self.key_env_names)
        if not self.api_key:
            raise RuntimeError("bailian TTS 未配置 key: config.json → tts.bailian_api_key "
                               "或 tts.bailian_key_env 指定的环境变量(默认 DASHSCOPE_API_KEY)")
        params = self._params(preset)
        async with self._lock:
            loop = asyncio.get_running_loop()
            t0 = time.monotonic()
            body = {
                "model": self.model,
                "input": {
                    "text": text,
                    "voice": params["voice"],
                    "language_type": params["language"],
                },
            }

            async def _post() -> bytes:
                async with httpx.AsyncClient(verify=_VERIFY,
                                             timeout=httpx.Timeout(self.timeout_sec)) as cli:
                    r = await cli.post(
                        f"{self.cfg_base}/services/aigc/multimodal-generation/generation",
                        headers={"Authorization": f"Bearer {self.api_key}",
                                 "Content-Type": "application/json"},
                        json=body)
                    if r.status_code >= 400:
                        raise RuntimeError(f"bailian TTS HTTP {r.status_code}: {r.text[:200]}")
                    obj = r.json()
                    au = (obj.get("output") or {}).get("audio") or {}
                    data = au.get("data") or ""
                    url = au.get("url") or ""
                    if data:
                        return base64.b64decode(data)
                    if url:
                        dl = await cli.get(url)
                        if dl.status_code >= 400:
                            raise RuntimeError(f"bailian 音频下载 HTTP {dl.status_code}")
                        return dl.content
                    raise RuntimeError(f"bailian 返回空音频: {r.text[:200]}")

            try:
                raw = await asyncio.wait_for(_post(), timeout=self.timeout_sec)
                if not raw:
                    raise RuntimeError("bailian 返回空音频")
                self.fail_streak = 0
            except Exception:
                self.fail_streak += 1
                raise
            finally:
                self.recent_ms.append(int((time.monotonic() - t0) * 1000))

            if raw[:4] == b"RIFF":                 # wav 容器 → ffmpeg 统一转 PCM
                return await loop.run_in_executor(
                    None, lambda: audio.decode_to_pcm(src_bytes=raw, src_mime="audio/wav"))
            # 文档流式播放示例: base64 解码后即 24kHz mono s16le 裸 PCM, 直接可用
            return raw
