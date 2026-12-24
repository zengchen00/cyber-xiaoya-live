"""百炼 LLM / 百炼 TTS / Vidu key 一键连通自检(2026-12 切换 provider 后)。

用法: .venv\\Scripts\\python.exe tools\\verify_bailian.py
key 按 config.json 解析(llm.key_env / tts.bailian_key_env / 环境变量)。
TTS 试听落盘 audio/preview-bailian.wav(gitignore 内), 双击可听。
"""
import asyncio
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config as appconf
from src import llm as llmmod
from src.tts import build as build_tts, voices as tts_voices
from src.tts import audio
from src.vidu import client as vu


async def main() -> int:
    conf = appconf.load()
    ok = True

    # 1) LLM 流式
    c = conf.get("llm") or {}
    key = llmmod.resolve_key(c)
    print(f"[llm] provider={c.get('provider')} model={c.get('model')} key={'有' if key else '无!'}")
    if not key:
        ok = False
    else:
        cli = llmmod.LLMClient(lambda: appconf.load().get("llm") or {})
        t0 = time.monotonic()
        try:
            pieces = [p async for p in cli.stream("你好，用一句话介绍自己。", record=False)]
            txt = "".join(pieces)
            print(f"[llm] OK {int((time.monotonic() - t0) * 1000)}ms usage={cli.usage} 回复={txt[:80]!r}")
        except Exception as e:
            ok = False
            print(f"[llm] FAIL {type(e).__name__}: {e}")

    # 2) TTS 合成
    tc = conf.get("tts") or {}
    tts = build_tts(tc)
    preset = tts_voices(tc).get(tc.get("voice") or "", {})
    try:
        t0 = time.monotonic()
        pcm = await tts.synth_pcm("大家好，我是小雅，很高兴见到你。", preset)
        out = ROOT / "audio" / "preview-bailian.wav"
        out.write_bytes(audio.wav_bytes(pcm))
        print(f"[tts] OK {int((time.monotonic() - t0) * 1000)}ms "
              f"音频{audio.pcm_seconds(pcm):.1f}s -> {out}")
    except Exception as e:
        ok = False
        print(f"[tts] FAIL {type(e).__name__}: {e}")

    # 3) Vidu 积分(验证 vda_ key)
    vu.configure(conf.get("vidu") or {})
    try:
        r = await vu.credits()
        rem = next((x.get("credit_remain") for x in (r.get("remains") or [])
                    if x.get("credit_remain") is not None), None)
        print(f"[vidu] OK credit_remain={rem}")
    except Exception as e:
        ok = False
        print(f"[vidu] FAIL {type(e).__name__}: {e}")

    print("ALL OK" if ok else "HAS FAILURES")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
