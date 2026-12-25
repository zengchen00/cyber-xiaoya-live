"""字幕/转写流服务: 独立的环形缓冲, 从 Engine 抽出。

Engine 通过 self.transcript 持有; engine.transcripts / engine.transcript_total 属性
保留兼容旧测试与旧代码的直接读写。
"""
from __future__ import annotations

import collections
import time


class TranscriptLog:
    """本机字幕流: role ∈ user/dh/sys/srv, i 为单调递增序号(前端增量游标)。"""

    def __init__(self, maxlen: int = 400):
        self.entries: collections.deque = collections.deque(maxlen=maxlen)
        self.total = 0

    def add(self, role: str, text: str) -> None:
        self.total += 1
        self.entries.append({"i": self.total, "role": role,
                             "text": text, "ts": time.time()})
