"""消息窗口差量与指纹：纯函数，便于单测且不依赖 uiautomation。"""
from __future__ import annotations

import hashlib
from typing import Iterable

from .models import Diff

TIME_LIKE_MARKS = ("昨天", "前天", "星期", "上午", "下午", ":", "月", "日")


def fingerprint(kind: str, text: str) -> str:
    payload = f"{kind}\x00{text}".encode("utf-8", "replace")
    return hashlib.sha256(payload).hexdigest()[:16]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def classify_item(cls: str, name: str) -> str:
    """把消息项的类名 + 显示名归到 text/file/image/link/system/time/other。"""
    cls = cls or ""
    raw = (name or "").strip()
    first = raw.splitlines()[0].strip() if raw else ""

    if cls.endswith("ChatBubbleItemView"):
        if first.startswith("文件"):
            return "file"
        if first.startswith("图片") or first.startswith("照片"):
            return "image"
        if first.startswith("链接") or first.startswith("网页"):
            return "link"
        if first.startswith("视频"):
            return "video"
        if first.startswith("语音"):
            return "voice"
        if first.startswith("小程序"):
            return "miniapp"
        return "bubble"

    if cls.endswith('ChatSystemInfoItemView'):
        return 'system'

    if cls.endswith("ChatItemView"):
        if _looks_like_time(raw):
            return "time"
        return "system"

    if cls.endswith("ChatTextItemView"):
        return "text"

    # 4.x 还常见 Image/Video/Voice/File/Sticker 独立 ItemView，按类名兜底
    for cls_key, kind in (
        ("Image", "image"),
        ("Video", "video"),
        ("Voice", "voice"),
        ("File", "file"),
        ("Sticker", "image"),
        ("Emoji", "image"),
        ("Link", "link"),
        ("Card", "link"),
    ):
        if cls_key in cls:
            return kind

    if _looks_like_time(raw):
        return "time"
    return "other"


def _looks_like_time(raw: str) -> bool:
    raw = (raw or "").strip()
    if not raw:
        return False
    if len(raw) <= 6 and ":" in raw:
        return True
    return any(mark in raw for mark in ("昨天", "前天", "星期", "上午", "下午"))


def diff_window(stored_tail: Iterable[str], current: Iterable[str]) -> Diff:
    """求历史尾部与当前窗口的最大重叠，返回需要入库的新项。

    stored_tail: 库里该会话最近 N 条的指纹（旧 → 新）
    current:     本次从 UI 读到的窗口（旧 → 新）
    """
    tail = list(stored_tail)
    cur = list(current)
    n, m = len(tail), len(cur)
    if m == 0:
        return Diff(overlap=0, new=[], resynced=False)
    if n == 0:
        # 首次采集：整窗入库，视为基线，不算"新消息"
        return Diff(overlap=0, new=[], resynced=True)

    best = 0
    for k in range(min(n, m), 0, -1):
        if tail[n - k:] == cur[:k]:
            best = k
            break

    if best == 0:
        # 完全无重叠：窗口整体位移（切会话/滚动/整屏刷新），不做增量判断
        return Diff(overlap=0, new=[], resynced=True)

    new = cur[best:]
    resynced = False
    if best == m and n > m:
        # 当前窗口全被历史覆盖（没有新消息）
        new = []
    return Diff(overlap=best, new=new, resynced=resynced)


def looks_like_own_reply(text: str) -> bool:
    """极简自激检测：空白或已知的自动回复口吻。"""
    t = (text or "").strip()
    return not t or t in ("[OK]", "收到", "好的")
