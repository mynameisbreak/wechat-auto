"""Roster：会话列表 / 通讯录 / 群成员 / 用户信息。

V1 口径：能读到就读，读不到就返回 None 并记 unknown，绝不伪造。
通讯录结构在不同微信小版本里差异较大，因此这里用「类名 + aid 双匹配」的宽松策略，
并提供 raw_dump() 供 `wechat-auto roster --raw` 排障。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .. import selectors as S
from .. import win32
from ..config import Config
from ..errors import NotAttachedError
from ..logutil import get as get_logger
from ..models import Session
from . import controls as C
from .client import WeChatUI


@dataclass
class Contact:
    name: str = ""
    aid: str = ""
    rect: tuple[int, int, int, int] | None = None
    kind: str = "unknown"          # contact | group | service | unknown
    alias: str | None = None
    remark: str | None = None
    raw: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "aid": self.aid,
            "rect": list(self.rect) if self.rect else None,
            "kind": self.kind,
            "alias": self.alias,
            "remark": self.remark,
            "raw": self.raw,
        }


@dataclass
class RosterReport:
    ok: bool = True
    sessions: list[Session] = field(default_factory=list)
    contacts: list[Contact] = field(default_factory=list)
    members: list[Contact] = field(default_factory=list)
    profile: dict[str, Any] = field(default_factory=dict)
    unknown: list[str] = field(default_factory=list)
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "sessions": [s.as_dict() if hasattr(s, "as_dict") else s.name for s in self.sessions],
            "contacts": [c.as_dict() for c in self.contacts],
            "members": [c.as_dict() for c in self.members],
            "profile": self.profile,
            "unknown": self.unknown,
            "detail": self.detail,
        }


class Roster:
    def __init__(self, ui: WeChatUI, cfg: Config, logger: Any | None = None) -> None:
        self.ui = ui
        self.cfg = cfg
        self.log = logger or get_logger("roster")

    # ------------------------------------------------------------ 会话列表
    def sessions(self, *, refresh: bool = True) -> list[Session]:
        self.ui.ensure_ready()
        out = self.ui.list_sessions()
        if refresh:
            self.log.debug("会话列表 %d 条", len(out))
        return out

    # -------------------------------------------------------------- 通讯录
    def open_contacts(self) -> bool:
        self.ui.ensure_ready()
        tab = C.find(
            self.ui.main,
            lambda c: C.ctrl_class(c) == S.MAIN_TAB_ITEM_CLASS and C.ctrl_name(c) == S.CONTACTS_TAB_NAME,
            max_depth=10,
        )
        if tab is None:
            return False
        point = C.center(C.ctrl_rect(tab))
        if not point:
            return False
        with self.ui.keep_focus():
            win32.bg_click(self.ui.hwnd, *point)
        return C.wait_for(
            lambda: self._contact_list() is not None,
            timeout_ms=4000,
        )

    def _contact_list(self) -> Any:
        ctrl = C.find(self.ui.main, lambda c: C.ctrl_aid(c).split('.')[-1] == S.CONTACT_LIST_AID, max_depth=24)
        if ctrl is None:
            ctrl = C.find_class(self.ui.main, S.CONTACT_LIST_CLASS, max_depth=24)
        return ctrl

    def contacts(self, *, max_items: int = 2000) -> RosterReport:
        rep = RosterReport()
        if not self.open_contacts():
            rep.ok = False
            rep.unknown.append("contacts: 通讯录页未打开或列表控件未渲染")
            rep.detail = "没打开通讯录（可能被遮挡或版本控件名变化）。"
            return rep
        lst = self._contact_list()
        if lst is None:
            rep.ok = False
            rep.unknown.append(f"contacts: 没找到列表控件（aid={S.CONTACT_LIST_AID} / class={S.CONTACT_LIST_CLASS}）")
            return rep
        cells = [
            c
            for c, _d in C.descendants(lst, max_depth=6)
            if C.ctrl_class(c) in S.CONTACT_CELL_CLASSES
        ][:max_items]
        for cell in cells:
            name = C.ctrl_name(cell).partition('\n')[0].strip()
            if not name:
                continue
            aid = C.ctrl_aid(cell) or ""
            rep.contacts.append(
                Contact(
                    name=name,
                    aid=aid,
                    rect=C.ctrl_rect(cell),
                    kind=self._guess_kind(name, aid),
                    raw=C.ctrl_name(cell) or "",
                )
            )
        if not rep.contacts:
            rep.unknown.append("contacts: 列表控件存在但没匹配到任何联系人单元格")
        return rep

    @staticmethod
    def _guess_kind(name: str, aid: str) -> str:
        if aid.startswith("group") or "@chatroom" in aid:
            return "group"
        if name in S.CONTACT_PINNED_NAMES:
            return "service"
        return "contact"

    def members(self, group: str, *, max_items: int = 500) -> RosterReport:
        """群成员：靠群聊「聊天信息」面板读取。读不到返回 unknown。"""
        rep = RosterReport()
        self.ui.ensure_chat(group)
        info_btn = C.find(
            self.ui.main,
            lambda c: (C.ctrl_name(c) or "").strip() in S.GROUP_INFO_BUTTON_NAMES,
            max_depth=24,
        )
        if info_btn is None:
            rep.ok = False
            rep.unknown.append("members: 没找到群聊「聊天信息」入口")
            return rep
        point = C.center(C.ctrl_rect(info_btn))
        if not point:
            rep.ok = False
            rep.unknown.append("members: 入口无有效坐标")
            return rep
        with self.ui.keep_focus():
            win32.bg_click(self.ui.hwnd, *point)
        time.sleep(0.5)
        panel = C.find_aid(self.ui.main, S.GROUP_MEMBER_PANEL_AID, max_depth=24)
        if panel is None:
            rep.ok = False
            rep.unknown.append("members: 群成员面板未渲染")
            return rep
        cells = [
            c
            for c, _d in C.descendants(panel, max_depth=5)
            if C.ctrl_class(c) in S.GROUP_MEMBER_CELL_CLASSES
        ][:max_items]
        for cell in cells:
            name = C.ctrl_name(cell).partition('\n')[0].strip()
            if name:
                rep.members.append(
                    Contact(name=name, aid=C.ctrl_aid(cell) or "", rect=C.ctrl_rect(cell), kind="member")
                )
        if not rep.members:
            rep.unknown.append("members: 面板存在但没匹配到成员单元格")
        return rep

    # -------------------------------------------------------------- 用户信息
    def profile(self, name: str) -> RosterReport:
        """点开与某人的聊天，再从标题栏/头像菜单尽力取昵称。"""
        rep = RosterReport()
        self.ui.ensure_chat(name)
        rep.profile = {"name": name, "chat_kind": self.ui.chat_kind()}
        title = self.ui.current_chat()
        if title != name:
            rep.unknown.append(f"profile: 标题栏回读为 {title!r}，与目标不一致")
        return rep

    # ---------------------------------------------------------------- 排障
    def raw_dump(self, *, max_depth: int = 6) -> list[str]:
        self.ui.ensure_ready()
        self.open_contacts()
        out: list[str] = []
        for node, _d in C.descendants(self.ui.main, max_depth=max_depth):
            out.append(C.describe(node))
        return out
