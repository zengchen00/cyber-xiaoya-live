"""形象资产域: 账号形象清单/上传/启用/删除 + 参考图(type11 prompt_operation)与 refs/ 目录。"""
from __future__ import annotations

import base64
import pathlib
import re
import time

from fastapi import APIRouter, UploadFile
from pydantic import BaseModel

from .. import config
from ..vidu import client as vidu_client
from . import deps
from .deps import ROOT, _configure_vu, err
from .tts import _clean_upload_name

router = APIRouter()


# ───────────────────────── 形象资产库(实时版同款) ─────────────────────────

def _avatar_item(it: dict) -> dict:
    return {"id": str(it.get("id") or ""),
            "name": it.get("name") or ("形象" + str(it.get("id"))[-4:]),
            "image": it.get("image_uri") or "", "status": it.get("status") or "",
            "created_at": it.get("created_at") or ""}


# ───────────────────────── 参考图(type11 prompt_operation) ─────────────────────────
# 2026-10-17 接入(交接笔记): 会话内发 type=11 就能换装 / 拿起指定商品 / 换背景,
# **同一条会话、1 积分/秒不变、信令不额外计费**。三条实测铁律:
#   ① 成功**没有回执**(数秒内画面自己变), 失败才回 type=14; 服务端**不去重** → 别重发
#   ② 换装**不要传 kind**、图里**不能有人脸**; 商品 kind=object; 背景 kind=background
#   ③ 上一张还挂着时新切换常静默不生效 → 先 remove 再等 15~20s(页面已自动这么做)

REFS_DIR = ROOT / "refs"


def _ctype_of(p: pathlib.Path) -> str:
    import mimetypes
    return mimetypes.guess_type(str(p))[0] or "image/jpeg"


def _decode_data_url(uri: str) -> tuple[bytes, str] | None:
    """data:image/png;base64,xxx → (bytes, ctype); 不是 data URL 返回 None。"""
    m = re.match(r"^data:(image/[\w.+-]+)?;base64,(.*)$", uri, re.S | re.I)
    if not m:
        return None
    ctype = (m.group(1) or "image/jpeg").lower()
    try:
        return base64.b64decode(m.group(2), validate=False), ctype
    except Exception:  # noqa: BLE001
        return None


class PromptImage(BaseModel):
    image_uri: str = ""      # ssupload:?id=… 短链 / data:image/*;base64,… / https 公网地址
    ref_name: str = ""       # 或 refs/ 里的文件名(端点内上传拿短链)
    image_id: str = ""       # 留空自动生成; 单次内不可重复
    kind: str = ""           # object / background；**换装请留空**(实测更稳)
    user_text: str = ""      # 自然语言描述, 很关键: 「给数字人换上这件毛衣」


class PromptBody(BaseModel):
    op_type: str = "switch"
    images: list[PromptImage] = []


async def _upload_local(p: pathlib.Path) -> str:
    """本机图片 → 三步上传拿 ssupload 短链(平台才取得到)。"""
    _configure_vu()
    try:
        return await vidu_client.upload_bytes(p.read_bytes(), _ctype_of(p))
    except RuntimeError as e:
        raise err(502, f"参考图上传失败: {str(e)[:160]}") from e


async def _prepare_uri(it: PromptImage, idx: int) -> str:
    """把一张参考图变成**服务端取得到**的地址。

    ⚠️ 2026-10-17 事故: 用户把 Explorer「复制路径」的 `"C:\\...\\扇子.jpg"` 粘进了地址框,
        旧代码**不校验就放行** → Vidu 回 prompt_operation_ack success=false、画面不变。
        现在: 引号自动剥掉; **本机绝对路径直接读盘上传成短链**; 认不出的地址一律 400 说清支持哪些形式。"""
    raw = (it.image_uri or "").strip().strip('"').strip("'").strip()
    if not raw and (it.ref_name or "").strip():
        p = REFS_DIR / pathlib.Path(it.ref_name.strip()).name       # 防目录穿越
        if not p.is_file():
            raise err(404, f"refs/ 里没有 {it.ref_name}")
        return await _upload_local(p)
    if not raw:
        raise err(400, "每张参考图都要有 image_uri 或 ref_name")
    if raw.startswith("data:"):
        dec = _decode_data_url(raw)
        if not dec:
            raise err(400, f"第 {idx + 1} 张 data URL 解析失败")
        data, ctype = dec
        _configure_vu()
        try:
            return await vidu_client.upload_bytes(data, ctype)                # 转短链: 不受 WS 16MB 限制
        except RuntimeError as e:
            raise err(502, f"参考图上传失败: {str(e)[:160]}") from e
    # 本机文件路径(绝对路径 / UNC / file://) → 读盘上传
    if re.match(r"^[A-Za-z]:[\\/]", raw) or raw.startswith("\\\\") or raw.startswith("file://"):
        p = pathlib.Path(raw[len("file://"):] if raw.startswith("file://") else raw)
        if not p.is_absolute():
            p = REFS_DIR / p.name
        if not p.is_file():
            raise err(404, f"本机找不到这个文件: {p}")
        return await _upload_local(p)
    if raw.startswith(("http://127.0.0.1", "http://localhost")):
        raise err(400, "平台取不到本机回环地址, 请用 ssupload 短链 / data URL / 公网地址 / 本机文件路径")
    if raw.startswith("ssupload:") or raw.startswith(("http://", "https://")):
        return raw
    raise err(400, "参考图地址不支持（支持: 本机文件路径 / refs 文件名 / ssupload 短链 / data:base64 / 公网 http(s)）")


@router.get("/api/prompt")
async def prompt_state():
    """当前参考图状态(给页面显示"已挂什么")。"""
    return {"ok": True, **deps.ENGINE.prompt_state()}


@router.post("/api/prompt")
async def prompt_op(body: PromptBody):
    """会话内切换/清除参考图(type=11): 换装 / 拿起指定商品 / 换背景。"""
    op = (body.op_type or "switch").strip().lower()
    if op == "remove":
        try:
            return await deps.ENGINE.prompt_op([], "remove")
        except RuntimeError as e:
            raise err(409, str(e)) from e
    if op != "switch":
        raise err(400, "op_type 只支持 switch / remove")
    if not body.images:
        raise err(400, "switch 至少需要 1 张参考图")
    if len(body.images) > 3:
        raise err(400, "单次最多 3 张参考图")
    used: set[str] = set()
    images: list[dict] = []
    now = int(time.time())
    for i, it in enumerate(body.images):
        uri = await _prepare_uri(it, i)
        iid = (it.image_id or "").strip() or f"ref-{now}-{i + 1}"
        if iid in used:
            raise err(400, f"image_id 单次内不可重复: {iid}")
        used.add(iid)
        item: dict = {"image_uri": uri, "image_id": iid[:128]}
        if (it.kind or "").strip():
            item["kind"] = it.kind.strip().lower()
        if (it.user_text or "").strip():
            item["user_text"] = it.user_text.strip()[:200]
        images.append(item)
    try:
        return await deps.ENGINE.prompt_op(images, "switch")
    except RuntimeError as e:
        raise err(502, str(e)) from e


@router.get("/api/refs")
async def refs_list():
    """refs/ 目录里可用的参考图(商品图/服装图/背景图放这儿, /api/prompt 用 ref_name 引用)。"""
    REFS_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for p in sorted(REFS_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            items.append({"name": p.name, "size": p.stat().st_size})
    return {"ok": True, "dir": str(REFS_DIR), "items": items}


@router.get("/api/avatars")
async def avatars_list():
    """账号资产清单 + 当前配置用的是哪个。"""
    _configure_vu()
    try:
        out, page = [], 0
        while page <= 4:
            d = await vidu_client.list_avatars(page, 100)
            items = d.get("items") or d.get("avatars") or []
            out += [_avatar_item(it) for it in items]
            if len(items) < 100:
                break
            page += 1
    except RuntimeError as e:
        raise err(502, f"拉取资产失败: {str(e)[:200]}") from e
    cur = config.load().get("avatar") or {}
    return {"items": out,
            "current_avatar_id": str(cur.get("avatar_id") or ""),
            "current_image_uri": cur.get("image_uri") or ""}


@router.post("/api/avatars/upload")
async def avatars_upload(file: UploadFile):
    """传图 → 三步上传拿 ssupload 短链 → 平台注册成形象资产。"""
    data = await file.read()
    if not data:
        raise err(400, "空文件")
    if len(data) > 20 * 1024 * 1024:
        raise err(400, "图片超过 20MB")
    ctype = file.content_type or "image/png"
    if not ctype.startswith("image/"):
        raise err(400, f"只收图片, 收到 {ctype}")
    _configure_vu()
    try:
        uri = await vidu_client.upload_bytes(data, ctype)
        name = _clean_upload_name(file.filename or "").rsplit(".", 1)[0][:20] or "我的形象"
        created = await vidu_client.create_avatar(uri, name)
    except RuntimeError as e:
        raise err(502, f"建形象失败: {str(e)[:200]}") from e
    item = created.get("avatar") or created.get("item") or created
    return {"ok": True, "id": str(item.get("id") or item.get("avatar_id") or ""),
            "name": item.get("name") or name, "uri": uri}


class AvatarUseBody(BaseModel):
    avatar_id: str = ""
    image_uri: str = ""


@router.post("/api/avatars/use")
async def avatars_use(body: AvatarUseBody):
    """启用某个资产(avatar_id)或临时图(image_uri); 两者互斥, 引擎 image_uri 优先所以必须清另一个。"""
    if not body.avatar_id and not body.image_uri:
        raise err(400, "avatar_id / image_uri 至少一项")
    patch: dict = {"avatar": {}}
    if body.avatar_id:
        patch["avatar"] = {"avatar_id": body.avatar_id.strip(), "image_uri": None}
    else:
        patch["avatar"] = {"avatar_id": None, "image_uri": body.image_uri.strip()}
    config.patch(patch)
    return {"ok": True, "avatar": config.load().get("avatar")}


class AvatarDeleteBody(BaseModel):
    avatar_id: str


@router.post("/api/avatars/delete")
async def avatars_delete(body: AvatarDeleteBody):
    _configure_vu()
    try:
        await vidu_client.delete_avatar(body.avatar_id.strip())
    except RuntimeError as e:
        raise err(502, f"删除失败: {str(e)[:200]}") from e
    return await avatars_list()