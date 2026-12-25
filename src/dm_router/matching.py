"""词表热读 + 归一化 + T0/复合/道具匹配 + 红线/黑名单。

DanmakuRouter 的领域组成部分(mixin): 共享状态在 core.DanmakuRouter.__init__,
方法体自原 src/dm_router.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import asyncio
import json
import re


from .constants import (ALIAS_PATH, CALL_RE, FILTER_PATH,
                        MANUAL_SOURCES, PREFILTER_WORDS, PREFIXES, REDLINE_RES,
                        SEQ_RE, SHELL_RE, STATIC_NAMES, TAIL_WORDS)


class MatchingMixin:

    # ──────────── 词典 / 归一化 / T0 ────────────

    def _load_aliases(self) -> None:
        try:
            self._aliases = json.loads(ALIAS_PATH.read_text(encoding="utf-8"))
        except Exception:
            self._aliases = {}
        self._rebuild_dict()

    def _rebuild_dict(self) -> None:
        d: dict[str, str] = {}
        for n in list(self._names) + self._statics():
            d[n] = n
        for target, arr in (self._aliases or {}).items():
            for a in (arr or []):
                d.setdefault(a, target)
        self._dict = d

    async def _name_refresh_loop(self) -> None:
        while True:
            try:
                if self._fetch_names:
                    names = await self._fetch_names()
                    if names and set(names) != self._names:
                        self._names = set(names)
                        self._rebuild_dict()
                        print(f"[dmcmd] 动作词表已刷新: {len(names)} 条", flush=True)
            except Exception as e:                   # noqa: BLE001
                print(f"[dmcmd] 动作词表刷新失败(下轮重试): {e}", flush=True)
            await asyncio.sleep(600)

    # ──────────── 过滤词表(外置 tools/dm-filter.json, 按 mtime 热读) ────────────

    def _filter_data(self) -> dict:
        """读 tools/dm-filter.json。任何失败都回落空 dict → 各 getter 用内置默认值,
        词表坏了绝不影响直播主链路。改文件即热生效(下一次取值), 不用重启桥。"""
        try:
            m = FILTER_PATH.stat().st_mtime
        except OSError:
            m = 0.0
        if m != self._filter_cache_mtime:
            data: dict = {}
            try:
                if m:
                    data = json.loads(FILTER_PATH.read_text(encoding="utf-8")) or {}
            except Exception as e:                       # noqa: BLE001
                print(f"[dmcmd] 过滤词表读取失败(回落内置默认): {e}", flush=True)
                data = {}
            self._filter_cache = data
            self._filter_cache_mtime = m
            self._rebuild_dict()                          # 静态外观集可能变了
        return self._filter_cache

    def _prefilter_words(self) -> list[str]:
        raw = self._filter_data().get("prefilter_words") or PREFILTER_WORDS
        return [str(x) for x in raw if str(x).strip()]

    def _prefixes(self) -> list[str]:
        raw = self._filter_data().get("prefixes") or PREFIXES
        return [str(x) for x in raw if str(x).strip()]

    def _tails(self) -> list[str]:
        raw = self._filter_data().get("tail_words") or TAIL_WORDS
        return [str(x) for x in raw if str(x).strip()]

    def _statics(self) -> list[str]:
        raw = self._filter_data().get("static_names") or STATIC_NAMES
        return [str(x) for x in raw if str(x).strip()]

    def _redlines(self) -> list[re.Pattern]:
        raw = self._filter_data().get("redline") or REDLINE_RES
        out: list[re.Pattern] = []
        for p in raw:
            try:
                out.append(re.compile(str(p)))
            except Exception:                            # noqa: BLE001
                continue
        return out or [re.compile(p) for p in REDLINE_RES]

    def _match_config(self) -> dict:
        m = self._filter_data().get("match") or {}
        try:
            return {"min_key": int(m.get("substring_min_key_len", 3)),
                    "max_chars": int(m.get("substring_max_sentence_chars", 12)),
                    "min_ratio": float(m.get("substring_min_ratio", 0.5))}
        except Exception:                                # noqa: BLE001
            return {"min_key": 3, "max_chars": 12, "min_ratio": 0.5}

    def _composite_config(self) -> dict:
        c = self._filter_data().get("composite") or {}
        try:
            return {"enabled": bool(c.get("enabled", True)),
                    "min_actions": max(2, int(c.get("min_actions", 2))),
                    "max_actions": max(2, int(c.get("max_actions", 3))),
                    "max_chars": max(8, int(c.get("max_chars", 48)))}
        except Exception:                                # noqa: BLE001
            return {"enabled": True, "min_actions": 2, "max_actions": 3, "max_chars": 48}

    def _prop_config(self) -> dict:
        return self._filter_data().get("prop_wrap") or {}

    # ──────────── 归一化 / T0 ────────────

    def _normalize(self, text: str) -> str:
        t = (text or "").strip()
        for _ in range(3):
            t2 = CALL_RE.sub("", t).strip()
            if t2 == t:
                break
            t = t2
        t = re.sub(r"[。，,、!！?？~～.。\s]", "", t)
        prefixes, tails = self._prefixes(), self._tails()
        for _ in range(len(prefixes)):            # 前缀壳: 剥到剥不动
            for p in prefixes:
                if t.startswith(p) and len(t) > len(p):
                    t = t[len(p):]
                    break
            else:
                break
        for _ in range(6):                        # 尾部量词/语气/疑问尾: 剥到剥不动
            for w in tails:
                if t.endswith(w) and len(t) > len(w):
                    t = t[: -len(w)]
                    break
            else:
                break
        return t.strip()

    def match(self, content: str) -> str | None:
        """T0: 返回应发送的指令文本, 未命中返回 None。
        2026-10-13 收紧: ≤2 字短词(唱歌/关注/加油/猫)只整句精确命中 —— 观众
        「你唱歌真好听」这类评价句曾因子串包含被误触发开唱; ≥3 字才做子串匹配。
        2026-10-19 再加约束: 子串命中还要满足「整句够短」或「命中片段占整句够大」,
        否则「拿出手机看看我小蛋糕」这种长句会被"小蛋糕"骗走。"""
        try:
            cfg = self._match_config()
            n = self._normalize(content)
            if not n:
                return None
            if n in self._dict:
                return self._dict[n]
            if len(n) < 2:
                return None
            best, best_len, best_key = None, 0, ""
            for k, target in self._dict.items():
                if len(k) < cfg["min_key"] or k not in n:
                    continue
                if len(k) > best_len:
                    best, best_len, best_key = target, len(k), k
            if best is None:
                return None
            # 疑问/否定语境不直发(2026-10-20 回放发现「为什么不能站起来」「没站起来啊」
            #   「这次应该不会站起来了吧」都被当成了指令) —— 这类交给 T2 判。
            pos = n.find(best_key)
            if pos > 0 and re.search(r"(为什么|怎么|为啥|是不是|会不会|能不能|不能|不要|不会|别|没|不)$",
                                     n[max(0, pos - 3):pos]):
                return None
            if pos > 0 and re.search(r"[吗呢？?]$", n):
                return None
            # 归一化会把句尾「吗/呢」剥掉, 所以疑问句要用**原文**再判一次
            if pos > 0 and re.search(r"[吗呢？?]\s*$", (content or "").strip()):
                return None
            if len(n) <= cfg["max_chars"] or (best_len / max(1, len(n))) >= cfg["min_ratio"]:
                return best
            return None
        except Exception:                            # noqa: BLE001
            return None

    def match_all(self, text: str) -> list[tuple[int, str]]:
        """按出现顺序返回**所有**命中的 (位置, 动作目标)。用于复合指令判定。
        长键优先、区间不重叠 —— 「拿出墨镜戴上」不会在里面再算一遍「戴上」。"""
        try:
            n = self._normalize(text)
            if not n:
                return []
            keys = sorted(((k, t) for k, t in self._dict.items() if len(k) >= 2),
                          key=lambda kv: -len(kv[0]))
            used = [False] * (len(n) + 1)
            hits: list[tuple[int, str]] = []
            for k, target in keys:
                start = n.find(k)
                while start != -1:
                    end = start + len(k)
                    if not any(used[start:end]):
                        for i in range(start, end):
                            used[i] = True
                        hits.append((start, target))
                    start = n.find(k, start + 1)
            hits.sort()
            out: list[tuple[int, str]] = []
            seen: set[str] = set()
            for pos, target in hits:
                if target not in seen:
                    seen.add(target)
                    out.append((pos, target))
            return out
        except Exception:                            # noqa: BLE001
            return []

    def _strip_shell(self, content: str) -> str:
        """去开头称呼 + 去请求壳, 但**保留标点与顺序** —— 复合指令要原样交给 Vidu
        (用户实测: 直接把「先戴上墨镜，然后涂口红」发进输入框, Vidu 会连着做两个动作)。"""
        t = (content or "").strip()
        t = CALL_RE.sub("", t).strip()
        prefixes = self._prefixes()
        for _ in range(len(prefixes)):
            for p in prefixes:
                if t.startswith(p) and len(t) > len(p):
                    t = t[len(p):].lstrip(" ，,、!！~")
                    break
            else:
                break
        return t.strip()[:120]

    def _negated_at(self, n: str, pos: int) -> bool:
        """命中点前面是不是否定/劝阻(「不要再跳舞了」「先别哭」)。
        ⚠ 不能用"整句含别"判断: 「把头发**别**到耳朵后」的"别"是动词。"""
        pre = n[max(0, pos - 3):pos]
        if re.search(r"(别|不要|不用|甭|莫|不许|不准)$", pre):
            return True
        return bool(re.match(r"(别|不要|不用|甭|莫|不许|不准)", n))

    def _strip_symbols(self, t: str) -> str:
        """去掉 [捂脸]/[比心]/[看] 这类表情标签和 emoji —— 2026-10-20 回放发现
        它们会被别名表当成动作命中(「站起来[捂脸]」变成两个动作), 必须清掉再判。"""
        s = re.sub(r"\[[^\]]{1,10}\]", "", t or "")
        s = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]", "", s)
        return re.sub(r"\s{2,}", " ", s).strip()

    def composite(self, content: str) -> str | None:
        """① 复合指令直通(2026-10-19): 一句里要 ≥2 个不同动作 → 整句原样交给 Vidu。
        原来 T0 只会挑最长的一个命中、T2 又只许输出单条, 所以「先戴墨镜再涂口红」必丢一半。"""
        try:
            cfg = self._composite_config()
            if not cfg["enabled"]:
                return None
            clean = self._strip_shell(content)
            clean = self._strip_symbols(clean)
            if not clean:
                return None
            hits = self.match_all(clean)
            targets = [t for _, t in hits]
            enough = len(targets) >= cfg["min_actions"]
            seq = bool(SEQ_RE.search(clean))
            # 2026-10-20 回放实测修正(两轮): 光"≥2 个动作词"会把吐槽句当指令
            # (「咋突然唱歌还吃汉堡了」「感谢我关注吧」「唱歌做完了吗」「站起来[捂脸]」)。
            # 现在只有三种结构放行:
            #   ① 真连接词(然后/接着/随后/之后) + ≥1 个动作
            #   ② 以动作开场 + ≥2 个动作 + 整句 ≤16 字 + 动作之间没有废话词 + 不是疑问/否定
            #   ③ 请求壳(给我/能不能/看一下…) + ≥2 个动作 + 整句 ≤30 字 + 不是疑问
            start_hit = bool(hits) and hits[0][0] <= 1
            shell = bool(SHELL_RE.search(clean))
            ask = bool(re.search(r"(怎么|为什么|为啥|吗|呢|不|没|没有|是不是)", clean))
            adjacent = False
            if len(hits) >= 2:
                p0, t0 = hits[0]
                p1, t1 = hits[1]
                key0 = next((k for k, v in self._dict.items() if v == t0 and k in clean), "")
                end0 = p0 + len(key0) if key0 else p0 + 1
                gap = clean[end0:p1]
                adjacent = (p1 <= end0 + 1) or bool(re.search(r"[，,。;；\s]", gap))
            tier_a = seq and len(targets) >= 1
            tier_b = start_hit and enough and len(clean) <= 16 and not ask and adjacent
            tier_c = shell and enough and len(clean) <= 30 and not ask
            if not (tier_a or tier_b or tier_c):
                return None
            if len(targets) > cfg["max_actions"]:
                return None                       # 太复杂 → 交给 T2(none) / 不触发
            # 「不要再跳舞了」「先别哭」: 命中点前面有否定 → 不是指令
            norm = self._normalize(clean)
            if any(self._negated_at(norm, p) for p, _ in hits):
                return None
            if len(clean) > cfg["max_chars"]:
                return None
            return clean
        except Exception:                            # noqa: BLE001
            return None

    def _prop_rewrite(self, text: str) -> str | None:
        """② 道具安全包装(2026-10-19 用户拍板): 武器类道具一律改成「玩具X」再发 Vidu,
        观众看到的是表演感、Vidu 也能正常出画面; 真实暴力语境(打/杀/射/砍)不包装, 交给红线。"""
        cfg = self._prop_config()
        pat = cfg.get("pattern") or ""
        if not pat:
            return None
        try:
            prefix = cfg.get("prefix") or "一把迷你玩具"
            block = cfg.get("block_verbs") or ""
            verbs = cfg.get("verbs") or ""
            if block and re.search(block, text):
                return None
            m = re.search(pat, text, re.I)
            if not m:
                return None
            if "玩具" in text:
                return None                          # 已经是「玩具…」, 别重复加
            if verbs and not re.search(verbs, text):
                return None                          # 没说要拿出来 / 展示, 不猜
            return f"拿出{prefix}{m.group(0)}"
        except Exception:                            # noqa: BLE001
            return None

    def canonical(self, text: str) -> str:
        """编译结果归一化: 已知动作/别名 → 库内原名(比个心→对镜头比心), 否则去壳去尾。"""
        t = (text or "").strip()
        if not t:
            return ""
        if t in self._dict:
            return self._dict[t]
        n = self._normalize(t)
        if n in self._dict:
            return self._dict[n]
        return n or t

    # ──────────── 红线 / 冷却 / 触发 ────────────

    def looks_like_cmd(self, content: str) -> bool:
        """零成本判定: 这条弹幕是不是动作指令 —— 给播报通道用(2026-10-19 用户拍板:
        「动作类弹幕不念、其他照旧」)。只走 composite / 道具包装 / T0 三步, 不花 token,
        也不做任何记账 —— 真正的触发仍由 _process_one 那一拍决定。"""
        try:
            if self.composite(content):
                return True
            if self._prop_rewrite(content):
                return True
            return bool(self.match(content))
        except Exception:                            # noqa: BLE001
            return False

    def _redlined(self, text: str) -> str | None:
        for p in self._redlines():
            m = p.search(text)
            if m:
                return m.group(0)
        return None

    def _block_words(self, auto_only: bool = False) -> list[str]:
        """🚫 动作黑名单(tools/dm-filter.json block_commands, 改文件即时生效):
          · words            → **任何来源**都不做(站起来/腿: 安全与平台风险)
          · auto_only_words  → **只拦弹幕自动触发**; 手点面板/直发输入框照常执行
                                (舌头类: 别被观众带节奏, 自己想吐舌就吐)"""
        b = self._filter_data().get("block_commands") or {}
        if not b.get("enabled", True):
            return []
        out = [str(w) for w in (b.get("words") or []) if str(w).strip()]
        if auto_only:
            out += [str(w) for w in (b.get("auto_only_words") or []) if str(w).strip()]
        return out

    def blocked(self, text: str, source: str = "auto") -> str | None:
        """命中黑名单返回命中的词, 否则 None。
        手动来源(MANUAL_SOURCES: manual/confirm)只受 words 约束, 不受 auto_only_words 约束。"""
        t = (text or "").strip()
        if not t:
            return None
        _src = str(source or "").lower()
        # 2026-11-01 用户要求: 操作者自己发起的通道(手点/直发/贵宾/编排)不做词表过滤
        _exempt = [str(x).lower() for x in ((self._filter_data().get("block_commands") or {}).get("exempt_sources") or [])]
        if _src in _exempt:
            return None
        is_manual = _src in MANUAL_SOURCES
        for w in self._block_words(auto_only=not is_manual):
            if w in t:
                return w
        return None
