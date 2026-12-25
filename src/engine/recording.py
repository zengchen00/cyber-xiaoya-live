"""服务端录播: 播完轮询 recording 并下载到本地。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import pathlib
import time

import httpx

from .. import config
from ..vidu import client as vidu_client
from .helpers import PROJECT_ROOT



class RecordingMixin:

    # ============ 服务端录播: 等封盘 → 下载 ============

    async def fetch_recording(self, live_id: str = "") -> dict:
        """手动触发一次录播拉取(播完没自动拿到时用)。"""
        lid = (live_id or self.record.get("live_id") or self.live_id or "").strip()
        if not lid:
            return {"ok": False, "error": "没有可拉取的场次(需要传 live_id)"}
        if self._recording_task is not None and not self._recording_task.done():
            return {"ok": False, "error": "已经在拉取中", "live_id": self.record.get("live_id")}
        self.record.update({"enabled": True, "state": "waiting", "live_id": lid,
                            "files": [], "error": "", "updated": time.time()})
        self._recording_task = asyncio.create_task(self._fetch_recording(lid))
        return {"ok": True, "live_id": lid, "note": "开始轮询服务端录播(最长 30 分钟)"}

    async def _fetch_recording(self, live_id: str) -> None:
        """会话结束后轮询 `GET /live/v1/lives/{id}/recording`, 拿到 video_urls 就下载到本地。

        实测(2026-10-23): 没开 enable_recording 的场次永远 enabled=false / video_urls=[],
        所以这里只在 `rtc.managed_recording` 为真的场次才会跑。
        封盘耗时不定(通常几十秒), 这里最多等 10 分钟, 每 15 秒问一次。
        """
        conf = config.load().get("rtc") or {}
        dest = pathlib.Path(conf.get("record_dir")
                            or (PROJECT_ROOT / "recordings"))
        try:
            dest.mkdir(parents=True, exist_ok=True)
        except Exception as e:                            # noqa: BLE001
            self.record.update({"state": "error", "error": f"记录目录不可用: {e}"[:160],
                                "updated": time.time()})
            self.transcript_add("sys", f"⏺ 录播下载失败(目录): {e}")
            return
        deadline = time.time() + 1800     # 30 分钟: 7 分钟的片子封盘/转码可能要十几分钟
        started = time.time()
        urls: list[str] = []
        err = ""
        while time.time() < deadline:
            try:
                rec = (await vidu_client.get_recording(live_id)).get("recording") or {}
                err = str(rec.get("error_message") or "")[:160]
                code = str(rec.get("error_code") or "")
                if rec.get("video_urls"):
                    urls = [u for u in rec["video_urls"] if u]
                elif rec.get("video_url"):
                    urls = [rec["video_url"]]
                if urls:
                    break
                if code and code != "unspecified":        # 明确的错误码, 别一直等
                    err = err or f"{code}"
                    break
            except Exception as e:                        # noqa: BLE001
                err = f"{type(e).__name__}: {e}"[:160]
            # 前 3 分钟 15s 一问(通常很快), 之后放慢到 30s / 60s, 别把接口打成风控
            waited = time.time() - started
            await asyncio.sleep(15 if waited < 180 else (30 if waited < 300 else 60))
        if not urls:
            self.record.update({"state": "empty" if not err else "error", "error": err,
                                "updated": time.time()})
            self.transcript_add("sys", f"⏺ 没有拿到录播地址({err or '服务端未产出'}): live={live_id}")
            return
        self.record.update({"state": "downloading", "updated": time.time()})
        self.transcript_add("sys", f"⏺ 录播就绪 {len(urls)} 个文件, 开始下载…")
        got: list[dict] = []
        for i, u in enumerate(urls):
            name = f"{live_id}.mp4" if len(urls) == 1 else f"{live_id}-{i + 1}.mp4"
            path = dest / name
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as cli:
                    async with cli.stream("GET", u) as r:
                        r.raise_for_status()
                        with open(path, "wb") as f:
                            async for chunk in r.aiter_bytes(1 << 20):
                                f.write(chunk)
                size = path.stat().st_size
                got.append({"name": name, "path": str(path), "size": size})
                self.transcript_add("sys", f"⏺ 已保存 {name} ({size / 1048576:.0f}MB)")
            except Exception as e:                        # noqa: BLE001
                err = f"{type(e).__name__}: {e}"[:160]
                self.transcript_add("sys", f"⏺ 下载失败 {name}: {e}")
        self.record.update({"files": got, "state": "done" if got else "error",
                            "error": "" if got else err, "updated": time.time()})
