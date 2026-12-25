"""声音域: 点播音频目录(列表/上传/导入/删除) + 音色预设/热切/试听。"""
from __future__ import annotations

import asyncio
import pathlib
import re
import shutil
import time

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from .. import config as appconf
from ..tts import audio
from . import deps
from .deps import NO_CACHE, ROOT, err

_FILE_RE = re.compile(r"^[^\\/]+$")          # 点播文件名: 只允许纯文件名(防目录穿越)

router = APIRouter()


def _files_dir() -> pathlib.Path:
    d = pathlib.Path((appconf.load().get("tts") or {}).get(
        "files_dir", str(ROOT / "audio")))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _song_dirs() -> list[pathlib.Path]:
    return [pathlib.Path(d) for d in ((appconf.load().get("tts") or {}).get("song_dirs") or [])
            if d]


def _song_files() -> list[pathlib.Path]:
    """单曲入歌单(2026-10-30): 不想整目录挂载时, 把具体文件列进 tts.song_files。"""
    raw = ((appconf.load().get("tts") or {}).get("song_files") or [])
    return [pathlib.Path(x) for x in raw if x]


@router.get("/api/tts/files")
async def tts_files():
    """files_dir + song_dirs 全集; song_dirs 的文件带 lib 标记(只读歌单, 上传/删除仍限 files_dir)。"""
    d = _files_dir()
    items = []
    seen = set()
    for f in sorted(d.iterdir()):
        if f.is_file() and f.suffix.lower() in _AUDIO_EXTS:
            items.append({"name": f.name, "size": f.stat().st_size,
                          "mtime": int(f.stat().st_mtime), "lib": "main"})
            seen.add(f.name)
    for sd in _song_dirs():
        if not sd.is_dir():
            continue
        for f in sorted(sd.iterdir()):
            if f.is_file() and f.suffix.lower() in _AUDIO_EXTS and f.name not in seen:
                items.append({"name": f.name, "size": f.stat().st_size,
                              "mtime": int(f.stat().st_mtime), "lib": sd.name})
                seen.add(f.name)
    # 单文件挂载(tts.song_files): 只收点名的, 不牵扯同目录其它文件
    for sf in _song_files():
        if sf.is_file() and sf.suffix.lower() in _AUDIO_EXTS and sf.name not in seen:
            items.append({"name": sf.name, "size": sf.stat().st_size,
                          "mtime": int(sf.stat().st_mtime), "lib": sf.parent.name})
            seen.add(sf.name)
    return {"dir": str(d), "files": items}


_AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".webm"}


def _clean_upload_name(raw: str) -> str:
    """尽量还原真实文件名; 处理四种形态:
    1. 浏览器 FormData 正常 UTF-8 文件名(直接可用)
    2. RFC 2047 编词(PowerShell 5.1 -Form 实测形态): =?utf-8?B?<base64>?=
    3. RFC5987: filename*=utf-8''%E7%82%B9...
    4. __utf-8_B_<base64>__ 包装(部分客户端变体, base64 里 / 和 = 被换成 _)
    还原不了就退回时间戳名, 保证永远是合法音频文件名。"""
    import base64 as _b64
    import urllib.parse as _up
    name = (raw or "").strip()
    m = re.match(r"=\?([\w-]+)\?[Bb]\?([^?]*)\?=$", name)
    if m:
        try:
            dec = _b64.b64decode(m.group(2)).decode(m.group(1).lower(), "replace")
            if dec and dec.isprintable():
                name = dec
        except Exception:
            pass
    m = re.search(r"utf-8''([^;\s]+)", name, re.I)
    if m:
        name = _up.unquote(m.group(1))
    else:
        m = re.match(r"__utf-8_B_(.+?)_{0,4}$", name)
        if m:
            inner = m.group(1)
            for cand in (inner, inner.replace("_", "/")):
                try:
                    pad = cand + "=" * (-len(cand) % 4)
                    dec = _b64.b64decode(pad).decode("utf-8")
                    if dec and dec.isprintable() and not dec.startswith("__utf-8"):
                        name = dec
                        break
                except Exception:
                    continue
    name = re.sub(r"[^\w.\-\u4e00-\u9fff]", "_", pathlib.Path(name).name).strip("_")
    if not name:
        name = f"clip-{int(time.time())}"
    if pathlib.Path(name).suffix.lower() not in _AUDIO_EXTS:
        name += ".wav"           # 扩展名丢了就补; ffmpeg 按 content 解码, 不看扩展名
    return name


@router.post("/api/tts/upload")
async def tts_upload(files: list[UploadFile] = File(...)):
    """批量上传: 浏览器 <input multiple>/webkitdirectory 全部塞进 files 字段。"""
    results = []
    for uf in files:
        name = _clean_upload_name(uf.filename or "")
        data = await uf.read()
        if len(data) > 200 * 1024 * 1024:
            results.append({"file_name": name, "ok": False, "error": "文件过大(>200MB)"})
            continue
        (_files_dir() / name).write_bytes(data)
        results.append({"file_name": name, "ok": True, "size": len(data)})
    return {"ok": True, "count": sum(1 for r in results if r["ok"]), "results": results}


class ImportFolderBody(BaseModel):
    path: str


@router.post("/api/tts/import-folder")
async def tts_import_folder(body: ImportFolderBody):
    """把本机一个文件夹里的歌批量拷进点播目录(递归找音频, 平铺进来, 重名自动加序号)。"""
    src = pathlib.Path(body.path.strip().strip('"')).expanduser()
    if not src.is_dir():
        raise err(400, f"文件夹不存在: {src}")
    dest_dir = _files_dir()
    found: list[pathlib.Path] = []
    for f in src.rglob("*"):
        if f.is_file() and f.suffix.lower() in _AUDIO_EXTS and not f.name.startswith("."):
            found.append(f)
    if not found:
        raise err(400, "该文件夹(含子文件夹)里没有音频文件")

    def do_copy() -> dict:
        imported = skipped = failed = 0
        errs: list[str] = []
        for f in found:
            try:
                dest = dest_dir / f.name
                n = 2
                stem, ext = f.stem, f.suffix.lower()
                while dest.exists() and dest.stat().st_size != f.stat().st_size:
                    dest = dest_dir / f"{stem} ({n}){ext}"   # 同名不同文件 → 加序号, 同名同大小 → 视为重复跳过
                    n += 1
                    if n > 99:
                        break
                if dest.exists() and dest.stat().st_size == f.stat().st_size:
                    skipped += 1
                    continue
                shutil.copy2(f, dest)
                imported += 1
            except Exception as e:  # noqa: BLE001
                failed += 1
                if len(errs) < 5:
                    errs.append(f"{f.name}: {str(e)[:80]}")
        return {"ok": True, "imported": imported, "skipped": skipped,
                "failed": failed, "errors": errs, "dir": str(dest_dir)}

    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, do_copy)


class DeleteFileBody(BaseModel):
    file_name: str


@router.post("/api/tts/delete")
async def tts_delete(body: DeleteFileBody):
    if not _FILE_RE.match(body.file_name or ""):
        raise err(400, "file_name 非法")
    p = _files_dir() / body.file_name
    if p.is_file():
        p.unlink()
        return {"ok": True, "deleted": body.file_name}
    raise err(404, f"不存在: {body.file_name}")


# ───────────────────────── 声音 ─────────────────────────

@router.get("/api/tts/voices")
async def tts_voices():
    c = appconf.load().get("tts") or {}
    voices = deps.ENGINE._voices()
    return {"current": c.get("voice", ""),
            "voices": [{"name": k, "label": v.get("label", k), "kind": v.get("kind")}
                       for k, v in sorted(voices.items())],
            "active_base": deps.ENGINE.tts.active_base()}


class VoiceBody(BaseModel):
    name: str


@router.post("/api/tts/voice")
async def tts_set_voice(body: VoiceBody):
    voices = deps.ENGINE._voices()
    if body.name not in voices:
        raise err(400, f"音色不存在: {body.name}")
    appconf.patch({"tts": {"voice": body.name}})
    return {"ok": True, "voice": body.name}


class PreviewBody(BaseModel):
    text: str
    voice: str = ""


@router.post("/api/tts/preview")
async def tts_preview(body: PreviewBody):
    voices = deps.ENGINE._voices()
    preset = voices.get(body.voice) or deps.ENGINE._voice_preset()
    try:
        pcm = await deps.ENGINE.tts.synth_pcm(body.text.strip() or "你好，这是音色试听。", preset)
    except RuntimeError as e:
        raise err(502, str(e)) from e
    return Response(content=audio.wav_bytes(pcm), media_type="audio/wav",
                    headers=NO_CACHE)