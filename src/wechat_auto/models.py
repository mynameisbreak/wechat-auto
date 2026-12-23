"""跨层数据模型。UI 拿不到的字段一律留 None 并标 unknown，不伪造。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class Session:
    """左侧会话列表快照项。"""
    name: str
    aid: str
    rect: tuple[int, int, int, int]
    preview: str = ""
    pinned: bool = False
    unread: Optional[int] = None
    kind: str = "unknown"          # private | group | unknown

    @property
    def is_group(self) -> bool:
        return self.kind == "group"


@dataclass
class Message:
    id: int = 0
    chat: str = ""
    kind: str = "other"            # text | file | image | link | system | time | other
    text: str = ""
    raw: str = ""
    fp: str = ""
    rect: tuple[int, int, int, int] | None = None
    ts: str = ""                   # 本地时间戳（采集时刻）
    direction: Optional[bool] = None   # True=自己发的；None=未知
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def filename(self) -> str:
        """文件气泡 Name 格式：文件\\n<文件名>\\n<大小>\\n微信电脑版。"""
        lines = (self.raw or "").splitlines()
        if self.kind == "file" and len(lines) >= 2:
            return lines[1].strip()
        return ""

    @property
    def upload_pending(self) -> bool:
        status = '\n'.join((self.raw or '').splitlines()[2:])
        return any(k in status for k in ('上传中', '发送中', '进度', '%', '失败', '已取消'))


@dataclass
class SendResult:
    ok: bool
    chat: str
    kind: str                 # text | file
    payload: str
    sha256: str = ""
    detail: str = ""
    method: str = ""          # background | foreground | dry-run
    elapsed_ms: int = 0
    batch_id: str = ""


@dataclass
class RecallResult:
    ok: bool
    chat: str
    target: str               # 文本或文件名
    method: str = ""
    detail: str = ""
    elapsed_ms: int = 0


@dataclass
class Diff:
    """窗口差量：overlap=历史尾部与当前窗口的公共前缀长度。"""
    overlap: int
    new: list[str]
    resynced: bool = False


@dataclass
class Contact:
    name: str
    kind: str = "unknown"     # friend | group | member | official
    remark: str = ""
    meta: dict[str, Any] = field(default_factory=dict)
