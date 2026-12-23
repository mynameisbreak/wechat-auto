"""撤回：右键气泡 → 主窗口子树里的 mmui::XMenu → 点「撤回」→ 必要时确认 → 校验。

关键事实（实测得出，勿改）：
- 右键菜单**不是新顶层窗口**，而是主窗口 UIA 树里的 `mmui::XMenu`（容器）+
  `mmui::XMenuView`（条目），所以不能用 top_windows 的差集去找。
- `win32.bg_click(hwnd, x, y, button="right")` 对会话列表项有效；对消息气泡必须
  打在**气泡实际像素**上：UIA 只给出行级 `ChatTextItemView`（整行 rect），自己的
  气泡右对齐、头像靠右，行中心是空白，因此按「右侧内缩 → 左侧内缩 → 中心」依次试。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .. import selectors as S
from .. import win32, background
from ..config import Config
from ..errors import RecallError
from ..logutil import get as get_logger
from . import controls as C
from .client import WeChatUI

# 微信不为这些会话提供「撤回」入口（实测「文件传输助手」右键菜单只有
# 复制/多选/转发/收藏/删除等，没有撤回），直接提前报错，省去逐点右键。
NO_RECALL_CHATS = ("文件传输助手",)


@dataclass
class RecallResult:
    ok: bool
    chat: str
    text: str = ""
    method: str = "background"
    detail: str = ""
    elapsed_ms: int = 0
    steps: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "chat": self.chat,
            "text": self.text,
            "method": self.method,
            "detail": self.detail,
            "elapsed_ms": self.elapsed_ms,
            "steps": self.steps,
        }


class Recaller:
    def __init__(self, ui: WeChatUI, cfg: Config, logger: Any | None = None) -> None:
        self.ui = ui
        self.cfg = cfg
        self.log = logger or get_logger("recall")

    # ---------------------------------------------------------------- 选消息
    def _pick(self, items: list[Any], text: str | None, index: int | None) -> Any:
        pool = [m for m in items if m.kind not in ('time', 'system')]
        if index is not None:
            if not -len(pool) <= index < len(pool):
                raise RecallError(f'消息索引越界：{index}')
            pool = [pool[index]]
        if text is not None:
            if not text.strip():
                raise RecallError('请指定非空消息文本。')
            pool = [m for m in pool if text in m.text]
        pool = [m for m in pool if m.direction is not False]
        if not pool:
            raise RecallError('没有匹配的可撤回消息。')
        return next((m for m in reversed(pool) if m.direction is True), pool[-1])

    def _menu_items(self) -> list[Any]:
        out = []
        # descendants 先产生所有兄弟节点，不能据其深度推断父子关系。
        for node, _ in C.descendants(self.ui.main, max_depth=28, cap=9000):
            if C.ctrl_class(node) not in S.MENU_CLASSES:
                continue
            for ctrl in [node, *(c for c, _ in C.descendants(node, max_depth=5))]:
                if C.ctrl_name(ctrl).strip() and C.ctrl_rect(ctrl):
                    out.append(ctrl)
        return out

    def _wait_menu(self, timeout_ms: int = 1200) -> list[Any]:
        deadline = time.monotonic() + timeout_ms / 1000
        menu = []
        while time.monotonic() < deadline:
            menu = self._menu_items()
            if any(C.ctrl_name(c).strip() == '撤回' for c in menu):
                break
            time.sleep(0.08)
        return menu

    def _menu_windows(self) -> list[dict]:
        """当前可见的 Qt 下拉菜单窗口（右键菜单本体，不在主树里收键）。"""
        return [w for w in self.ui.top_windows() if w['visible']
                and w['cls'].endswith('QWindowToolSaveBits')]

    def _escape(self, hwnd: int | None = None) -> None:
        target = hwnd or self.ui.hwnd
        for msg in (win32.WM_KEYDOWN, win32.WM_KEYUP):
            win32.send_message(target, msg, win32.VK_ESCAPE)

    def _right_click_candidates(self, rect: tuple[int, int, int, int]) -> list[tuple[int, int]]:
        left, top, right, bottom = rect
        y = (top + bottom) // 2
        return list(dict.fromkeys((x, y) for x in (right-90, right-115, right-145,
                                  right-72, (left+right)//2) if left <= x < right))

    @staticmethod
    def _verified(before, after, target) -> bool:
        def counts(items):
            marks = sum(m.kind == 'system' and S.TEXT_RECALLED_MARK in (m.raw or m.text) for m in items)
            hits = sum((m.kind, m.text) == (target.kind, target.text) for m in items)
            return marks, hits
        old, hits = counts(before)
        new, remaining = counts(after)
        return new > old and remaining < hits

    # ---------------------------------------------------------------- 主流程
    def recall(
        self,
        chat: str,
        *,
        text: str | None = None,
        index: int | None = None,
        verify: bool = True,
        force: bool = False,
    ) -> RecallResult:
        t0 = time.perf_counter()
        steps: list[str] = []
        self.cfg.require_allowed(chat)
        if self.ui.dry_run:
            return RecallResult(True, chat, text or '', method='dry-run', detail='仅检查白名单，未定位或撤回消息。')
        if chat in NO_RECALL_CHATS:
            raise RecallError(f'会话「{chat}」没有撤回功能（微信未提供「撤回」入口），请换普通聊天。')
        if self.cfg.behavior.quiet_ui:
            from . import quiet
            if index is not None:
                raise RecallError('静默撤回仅接受完整文本或文件名。')
            method = quiet.recall(self.ui, chat, text, self._verified)
            return RecallResult(True, chat, text or '', method='quiet-' + method,
                                elapsed_ms=int((time.perf_counter()-t0)*1000))
        self.ui._guard('撤回消息', force)
        with self.ui.keep_focus():
            self.ui.ensure_ready(force=force)
            self.ui.ensure_chat(chat, force=force)
            items = self.ui.read_items()
            target = self._pick(items, text, index)
            if not target.rect:
                raise RecallError('目标消息没有可用坐标。')
            if self._menu_items():
                raise RecallError('已有菜单打开，请关闭后重试。')
            points = self._right_click_candidates(target.rect)
            left, top, right, bottom = target.rect
            if target.kind == 'file' and right - left > 210:
                points.insert(0, (right - 210, (top + bottom) // 2))
            for point in points:
                if self.ui.current_chat() != chat or not any(
                    (m.kind, m.text, m.rect) == (target.kind, target.text, target.rect)
                    for m in self.ui.read_items()
                ):
                    raise RecallError('会话或消息位置已变化，停止撤回。')
                win32.bg_click(self.ui.hwnd, *point, button='right')
                menu = self._wait_menu(900)
                entry = next((c for c in menu if C.ctrl_name(c).strip() == '撤回'), None)
                pos = C.center(C.ctrl_rect(entry))
                if pos:
                    steps.append(f'右键点：{point}，点击撤回')
                    # UIA 挂在主树，实际收鼠标事件的却是同进程 Qt 菜单窗口。
                    menus = [w for w in self.ui.top_windows() if w['visible']
                             and w['cls'].endswith('QWindowToolSaveBits')]
                    hits = [w['hwnd'] for w in menus if w['rect'][0] <= pos[0] < w['rect'][2]
                            and w['rect'][1] <= pos[1] < w['rect'][3]]
                    if (menus or background.active) and len(hits) != 1:
                        raise RecallError('撤回菜单窗口定位不唯一。')
                    if background.active:
                        background.check(hits[0])
                    win32.bg_click(hits[0] if hits else self.ui.hwnd, *pos)
                    break
                if menu:
                    names = list(dict.fromkeys(C.ctrl_name(c).strip() for c in menu if C.ctrl_name(c).strip()))
                    menus = self._menu_windows()
                    for w in menus:
                        self._escape(w['hwnd'])
                    if not C.wait_for(lambda: not self._menu_items(), timeout_ms=600):
                        self._escape()
                        C.wait_for(lambda: not self._menu_items(), timeout_ms=300)
                    if '撤回' not in names:
                        if any(n in ('复制', '多选', '转发', '收藏', '删除') for n in names):
                            raise RecallError(
                                '菜单里没有「撤回」项（消息可能已超过 2 分钟撤回时限）。菜单项：'
                                + '、'.join(names)[:120])
                        continue
                    raise RecallError('菜单已打开但未点中撤回项，停止撤回。')
            else:
                raise RecallError('未找到可见的撤回菜单项，请核对消息归属、时间和气泡位置。')

            deadline = time.monotonic() + 3
            confirmed = verified = False
            while time.monotonic() < deadline:
                if self.ui.current_chat() != chat:
                    raise RecallError('会话已切换，停止撤回校验。')
                if self._verified(items, self.ui.read_items(), target):
                    verified = True
                    break
                if not confirmed:
                    dialog = C.find(self.ui.main, lambda c: C.ctrl_class(c) == 'mmui::XDialog'
                                    and ('撤回' in C.ctrl_name(c) or C.find(c, lambda n: '撤回' in C.ctrl_name(n))))
                    if dialog is not None:
                        btn = C.find(dialog, lambda c: 'Button' in C.ctrl_type(c)
                                     and C.ctrl_name(c).strip() in S.RECALL_CONFIRM_LABELS)
                        pos = C.center(C.ctrl_rect(btn))
                        if pos:
                            win32.bg_click(self.ui.hwnd, *pos)
                            confirmed = True
                            steps.append('已点击撤回确认按钮')
                time.sleep(0.15)
        return RecallResult(verified or not verify, chat, target.text,
                            detail='目标已减少且新增撤回提示。' if verified else '已点击，撤回结果未确认。',
                            elapsed_ms=int((time.perf_counter()-t0)*1000), steps=steps)
