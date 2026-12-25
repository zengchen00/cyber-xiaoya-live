"""参考图操作(type11 prompt_operation): 换装/手持物/换背景。

Engine 的领域组成部分(mixin): 共享状态在 core.Engine.__init__,
方法体自原 src/engine.py 原样搬移, 行为不变。
"""
from __future__ import annotations

import time





class PromptImageMixin:

    async def prompt_op(self, images: list[dict] | None = None, op_type: str = "switch") -> dict:
        """会话内切换/清除参考图(type11) —— 换装 / 拿起指定商品 / 换背景。

        ⚠️ 三条实测铁律(交接笔记 2026-10-17):
          ① 成功**没有回执**(数秒内画面自己变), 失败才回 type=14; 服务端**不去重** → 别重发;
          ② 上一张还挂着时新的 garment/background **经常静默不生效** → 调用方应先 remove 再等 15~20s;
          ③ 参考图必须能被平台取到(ssupload 短链 / data:base64 / 公网 http), 127.0.0.1 会 500。
        失败只记日志 + 抛 RuntimeError 给端点(端点转 502), 不阻断直播主流程。"""
        if not self._ws_ok():
            raise RuntimeError("没有进行中的会话")
        op = (op_type or "switch").strip().lower()
        if op not in ("switch", "remove"):
            raise RuntimeError(f"op_type 只支持 switch / remove, 收到 {op_type!r}")
        imgs = [dict(x) for x in (images or [])] if op == "switch" else []
        if op == "switch" and not imgs:
            raise RuntimeError("switch 至少需要 1 张参考图")
        if op == "switch" and len(imgs) > 3:
            raise RuntimeError("单次最多 3 张参考图")
        try:
            await self.signaling.prompt_operation(imgs, op)
        except Exception as e:  # noqa: BLE001
            self._log_exc("参考图操作", e)
            raise RuntimeError(f"参考图信令发送失败: {type(e).__name__}: {str(e)[:120]}") from e
        self.last_activity = time.time()      # 免得闲置看门狗把你刚挂的参考图一起掐掉
        if op == "switch":
            self._prompt_mounted = [str(x.get("image_id") or "") for x in imgs]
        else:
            self._prompt_mounted = []
        self._prompt_last = {"op": op, "images": imgs, "at": time.time()}
        desc = " / ".join(f"{x.get('image_id')}({x.get('kind') or 'auto'})" for x in imgs) or "清除"
        print(f"[prompt] 参考图 {op}: {desc}", flush=True)
        self.transcript_add("sys", f"🖼 参考图 {op}: {desc}")
        return {"ok": True, "op_type": op, "images": imgs}

    def prompt_state(self) -> dict:
        """给页面/巡检看当前参考图状态(switch 后记住 image_id, remove 后清空)。"""
        return {"mounted": list(self._prompt_mounted), "last": self._prompt_last or None,
                "ack": self._prompt_ack or None}
