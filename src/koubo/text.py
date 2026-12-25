"""口播文本切分(纯函数, 无全局状态): 标点优先, URL/英文/数字原子不切断。"""
from __future__ import annotations

import re

# URL / 邮箱 / 版本号 / 时间 / 小数 / 百分数 / 英文单词 —— 这些原子不能被切断
_PROTECT = re.compile(
    r"(https?://[^\s，。；！？、）】」』\"']+"
    r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    r"|\d{1,2}:\d{2}(?::\d{2})?"
    r"|v?\d+\.\d+(?:\.\d+)*%?"
    r"|\d+(?:,\d{3})*(?:\.\d+)?%?"
    r"|[A-Za-z][A-Za-z0-9'._+\-/]*"
    r")"
)

# ── 切分 ─────────────────────────────────────────────────────────────────────
def _safe_spans(s: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _PROTECT.finditer(s)]


def _inside(spans, pos: int) -> bool:
    return any(a < pos < b for a, b in spans)


_CLAUSE_PUNCT = "。！？!?；;，,、：:"


def _clauses(text: str) -> list[str]:
    """按标点切成最小语义单元（保留标点）；URL/英文/数字内部不切。"""
    spans = _safe_spans(text)
    out, start = [], 0
    for i, ch in enumerate(text):
        if ch in _CLAUSE_PUNCT and not _inside(spans, i + 1):
            piece = text[start:i + 1].strip()
            if piece:
                out.append(piece)
            start = i + 1
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def _split_long(sent: str, max_chars: int) -> list[str]:
    """只处理“单句本身超过软上限”的极端情况：仍优先标点，最后才按 token 边界硬切。"""
    spans = _safe_spans(sent)
    out = []
    while len(sent) > max_chars:
        window = sent[: max_chars + 1]
        cut = -1
        for i in range(len(window) - 1, max(0, int(max_chars * 0.5)), -1):
            if window[i] in _CLAUSE_PUNCT and not _inside(spans, i + 1):
                cut = i + 1
                break
        if cut < 0:
            cut = max_chars
            while cut > max_chars * 0.6 and _inside(spans, cut):
                cut -= 1
            if cut <= max_chars * 0.6:
                for a, b in spans:
                    if a < max_chars < b:
                        cut = b
                        break
        out.append(sent[:cut].strip())
        sent = sent[cut:].strip()
        spans = _safe_spans(sent)
    if sent:
        out.append(sent)
    return out


def split_text(text: str, max_chars: int) -> list[str]:
    """标点优先的切分：字数只是“软目标”，默认允许超 25%，绝不为了凑字数把句子拦腰切断。"""
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    max_chars = max(20, int(max_chars))
    soft = int(max_chars * 1.35)

    segs, buf = [], ""
    for c in _clauses(text):
        if not buf:
            buf = c
            continue
        if len(buf) + len(c) <= soft:
            buf += c
        else:
            segs.append(buf)
            buf = c
    if buf:
        segs.append(buf)

    out = []
    for s in segs:
        s = s.strip()
        if not s:
            continue
        if len(s) <= max(int(max_chars * 1.5), max_chars):
            out.append(s)
        else:
            out.extend(x for x in _split_long(s, max_chars) if x)
    # 尾段过短就并入上一段（宁可略超，也不要留一个语气不完整的尾巴）
    if len(out) >= 2 and len(out[-1]) < max(10, max_chars // 4):
        out[-2] += out[-1]
        out.pop()
    return out


def _renumber(st: dict) -> None:
    for i, seg in enumerate(st["segments"], 1):
        old = seg["id"]
        seg["id"] = f"s{i:02d}"
        if old != seg["id"]:
            for t in seg.get("takes") or []:
                t["file"] = t.get("file", "")

