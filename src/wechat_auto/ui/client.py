"""微信 4.x 主窗口 UI 层：会话、输入、发送、读取，全部后台完成。

设计约束（来自交接文档与实机探针）：
* 点击一律 `SendMessageW` 同步投递到顶层 Qt 窗口；`PostMessage` 会被 Qt 丢弃。
* 文本只用 `ValuePattern.SetValue`，不产生任何键盘消息。
* 控件句柄在界面重绘后失效，因此「读属性 → 快照坐标 → 再操作」的顺序不可颠倒。
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Callable, Iterator

from .. import selectors as S
from .. import win32, background
from .. import guard as frida_guard
from ..config import Config
from ..diff import classify_item, fingerprint, sha256_bytes
from ..errors import (
    AmbiguousChatError,
    ChatNotFoundError,
    GuardBlockedError,
    NotAttachedError,
    SendError,
    VerifyError,
)
from ..logutil import get as get_logger
from ..models import Message, SendResult, Session
from . import controls as C
from ._uia import auto


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class WeChatUI:
    def __init__(self, cfg: Config, logger: Any | None = None, dry_run: bool = False) -> None:
        self.cfg = cfg
        self.log = logger or get_logger("ui")
        self.dry_run = bool(dry_run)
        self._ctrl: Any | None = None
        self._hwnd: int = 0
        self._evidence: dict[str, Any] = {}
        self._parked: tuple[int, int] | None = None   # 挪出屏幕前的原位置
        self._was_hidden: bool = False
        self._frida: Any | None = None   # Frida 前台拦截（装了 frida 才有）

    # ------------------------------------------------------------------ 附着

    def attach(self, force: bool = False) -> Any:
        """定位主窗口；hwnd 失效时自动重找。"""
        if self._ctrl is not None and not force and win32.is_window(self._hwnd):
            if background.active:
                background.check()
            return self._ctrl
        preferred = 0 if background.active else int(self.cfg.wechat.hwnd or 0)
        hwnd = preferred if preferred and win32.is_window(preferred) else self._discover_hwnd()
        if not hwnd:
            if win32.has_process("wechat") or win32.has_process("weixin"):
                raise NotAttachedError(
                    "没找到微信主窗口：微信在运行，但主界面窗口没出来（可能未登录或还在启动）。"
                    "请先在微信里登录/打开主窗口后重试。"
                )
            raise NotAttachedError(
                "没找到微信主窗口：微信进程没在运行。请先启动并登录微信"
                "（本工具不会替你启动微信），或在 config.toml 里固定 hwnd。"
            )
        if background.active:
            background.check(hwnd)
        ctrl = auto().ControlFromHandle(hwnd)
        if background.active and C.ctrl_class(ctrl) != S.MAIN_WINDOW_CLASS:
            raise NotAttachedError('独立桌面未找到已登录的微信主界面。')
        if not ctrl:
            raise NotAttachedError(f"ControlFromHandle({hwnd}) 返回空，可能权限不足。")
        self._ctrl = ctrl
        self._hwnd = hwnd
        if self._frida is None and getattr(self.cfg.behavior, "frida_guard", False):
            self._frida = frida_guard.start(win32.window_pid(hwnd), logger=self.log)
        self.log.debug("attach hwnd=%s class=%s title=%r", hwnd, win32.class_name(hwnd), win32.window_title(hwnd))
        return ctrl

    def _discover_hwnd(self) -> int:
        # 注意：微信最小化/隐藏时 visible=False，但窗口句柄仍然有效（还原后即可用），
        # 所以这里不能按 visible 过滤，否则最小化状态下 attach 会失败。
        wins = [
            w
            for w in win32.top_windows()
            if w["title"] and (w["cls"] in S.MAIN_WINDOW_TOP_CLASSES)
        ]
        if not wins:
            if background.active:
                raise NotAttachedError('独立桌面没有微信窗口，不回退到当前桌面。')
            # 兜底：按 UIA 类名找（少数版本顶层类名不同）
            root = auto().GetRootControl()
            for child in C.children(root):
                try:
                    if C.ctrl_class(child) == S.MAIN_WINDOW_CLASS:
                        hwnd = int(child.NativeWindowHandle or 0)
                        if hwnd:
                            return hwnd
                except Exception:
                    continue
            return 0
        wins.sort(key=lambda w: (w["rect"][2] - w["rect"][0]) * (w["rect"][3] - w["rect"][1]), reverse=True)
        return int(wins[0]["hwnd"])

    @property
    def hwnd(self) -> int:
        self.attach()
        return self._hwnd

    @property
    def main(self) -> Any:
        return self.attach()

    @property
    def pid(self) -> int:
        return win32.window_pid(self.hwnd)

    def ctrl_from_handle(self, hwnd: int) -> Any:
        if not win32.is_window(hwnd):
            return None
        return auto().ControlFromHandle(hwnd)

    def top_windows(self) -> list[dict[str, Any]]:
        return win32.windows_of_pid(self.pid, visible_only=True)

    # ------------------------------------------------------------------ 取证

    def snapshot_focus(self) -> dict[str, Any]:
        self._evidence = {
            "cursor": win32.cursor_pos(),
            "foreground": win32.foreground_hwnd(),
        }
        return dict(self._evidence)

    def focus_unchanged(self) -> bool:
        if not self._evidence:
            return True
        return (
            win32.cursor_pos() == self._evidence.get("cursor")
            and win32.foreground_hwnd() == self._evidence.get("foreground")
        )

    def _reclaim(self, prev: int, ms: int = 900) -> bool:
        """把前台还给 prev；微信可能在动作后延迟再抢，短窗口内反复纠正。"""
        deadline = time.monotonic() + ms / 1000.0
        ok = False
        quiet = 0
        while time.monotonic() < deadline:
            if win32.foreground_hwnd() == self.hwnd:
                ok = win32.restore_foreground(prev) or ok
                quiet = 0
            else:
                quiet += 1
                if quiet >= 3 and ok:
                    break
            time.sleep(0.1)
        return ok

    @contextmanager
    def keep_focus(self) -> Iterator[None]:
        """Qt 收到鼠标消息会把窗口激活到前台（Qt 自己调 SetForegroundWindow），
        这里在动作结束后把前台还给原窗口，保证对用户零打扰。

        no_activate 打开时再加一步：把微信压到 z 序最底部，让它即便可见也不挡用户；
        窗口仍是可见的，UIA 子树不会掉。
        """
        if background.active:
            background.check(self.hwnd)
            yield
            return
        prev = win32.foreground_hwnd()
        try:
            yield
        finally:
            cur = win32.foreground_hwnd()
            if prev and prev != self.hwnd and cur == self.hwnd:
                restored = self._reclaim(prev)
                self.log.debug("前台已归还 %s (restored=%s)", prev, restored)
            if self.cfg.behavior.no_activate and win32.is_visible(self._hwnd):
                win32.send_to_bottom(self._hwnd)

    def _guard(self, action: str, force: bool = False) -> None:
        if force or not self.cfg.behavior.guard_foreground:
            return
        if win32.foreground_hwnd() == self.hwnd:
            raise GuardBlockedError(
                f"微信窗口在前台，为避免干扰你操作，跳过：{action}。"
                " 需要强制执行请加 --force。"
            )

    # ------------------------------------------------------------- 会话列表

    def _activate_wechat_tab(self) -> bool:
        """点左侧「微信」导航按钮，触发 Qt 重建会话列表子树。"""
        tab = C.find(
            self.main,
            lambda c: C.ctrl_class(c) == S.MAIN_TAB_ITEM_CLASS and C.ctrl_name(c) == S.SESSION_TAB_NAME,
            max_depth=10,
        )
        if tab is None:
            return False
        point = C.center(C.ctrl_rect(tab))
        if not point:
            return False
        self.log.debug("UIA 子树未就绪，点「微信」tab 触发重建 -> %s", point)
        with self.keep_focus():
            win32.bg_click(self._hwnd, *point)
        return C.wait_for(lambda: C.find_aid(self.main, S.SESSION_LIST_AID) is not None, timeout_ms=4000)

    def show_window(self) -> None:
        """把主窗口弄成「可见但不抢前台」。

        no_activate=False 的老行为是 SW_MAXIMIZE（会激活窗口），保留给需要真实激活的场景；
        默认走 SW_SHOWNOACTIVATE：Qt 会重新挂上 QWidget 子树，但前台不归微信。
        offscreen=True 时顺手把窗口挪到屏幕外——UIA 节点数不变（实测 2 个），用户完全看不到。
        """
        if not self.cfg.behavior.no_activate:
            win32.maximize_window(self._hwnd)
            return
        rect = None
        if not win32.is_visible(self._hwnd):
            self._was_hidden = True
            rect = win32.window_rect(self._hwnd)
            win32.show_no_activate(self._hwnd)
        if self.cfg.behavior.offscreen:
            # 不管本来可见与否都要记原位：挪走了就得能挪回来
            if self._parked is None:
                rect = rect or win32.window_rect(self._hwnd)
                if rect:
                    self._parked = (rect[0], rect[1])
            win32.move_offscreen(self._hwnd)
        elif win32.is_visible(self._hwnd):
            win32.send_to_bottom(self._hwnd)

    def release(self) -> None:
        """退出前恢复现场：挪回原位；本来藏在托盘的再藏回去。"""
        if not self._hwnd or not win32.is_window(self._hwnd):
            self._parked = None
            self._was_hidden = False
            self._stop_guard()
            return
        if self._parked is not None:
            win32.move_to(self._hwnd, *self._parked)
            self._parked = None
        if self._was_hidden:
            win32.hide_window(self._hwnd)
            self._was_hidden = False
        self._stop_guard()

    def _stop_guard(self) -> None:
        guard = getattr(self, "_frida", None)
        if guard is None:
            return
        try:
            guard.close()
        except Exception as exc:  # pragma: no cover - 取决于 frida 状态
            self.log.debug("关闭 Frida guard 失败：%s", exc)
        self._frida = None

    def ensure_ready(self, *, attempts: int = 4, force: bool = False) -> None:
        """保证微信停在「微信」tab、窗口可见、会话列表已渲染。

        Qt 的 UIA 子树在窗口隐藏/最小化后整体消失（MainWindow 只剩
        MMUIRenderSubWindowHW），重新 ShowWindow 后要等 1~2s 才重新挂上
        QWidget 子树，所以这里「显示 → 轮询查 → 点 tab → 最大化」多轮兜。

        微信此刻在前台 = 用户正在用它。任何摆放（挪出屏幕/压底）都会把
        用户眼前的东西抽走，所以直接拒绝；确认要打断再 force。
        """
        self.attach()
        if not force and self.cfg.behavior.guard_foreground and win32.foreground_hwnd() == self._hwnd:
            raise GuardBlockedError(
                "微信正在前台（你正在用它），不挪窗口也不点击；让出前台后重试，或加 --force。"
            )
        was_hidden = not win32.is_visible(self._hwnd)
        if win32.is_minimized(self._hwnd):
            self.log.info("微信处于最小化状态，先还原窗口")
            with self.keep_focus():
                if self.cfg.behavior.no_activate:
                    self.show_window()  # SW_SHOWNOACTIVATE 同样能取消最小化
                else:
                    win32.restore_window(self._hwnd)
            C.wait_for(lambda: not win32.is_minimized(self._hwnd), timeout_ms=4000)
        if not win32.is_visible(self._hwnd):
            self.log.info("微信窗口不可见（隐藏到托盘），先显示")
            with self.keep_focus():
                self.show_window()
        elif self.cfg.behavior.no_activate and self.cfg.behavior.offscreen:
            # 窗口就在用户眼前：先挪出屏幕再干活，命令结束由 release() 归位
            self.show_window()

        for i in range(max(1, attempts)):
            if C.wait_for(lambda: C.find_aid(self.main, S.SESSION_LIST_AID) is not None, timeout_ms=2500):
                return
            self.log.debug("第 %d 轮没拿到 session_list，尝试重建子树", i + 1)
            if not self._activate_wechat_tab():
                with self.keep_focus():
                    self.show_window()
                C.wait_for(lambda: C.find_aid(self.main, S.SESSION_LIST_AID) is not None, timeout_ms=2500)
                if C.find_aid(self.main, S.SESSION_LIST_AID) is not None:
                    return
        if was_hidden:
            raise NotAttachedError(
                "微信主界面未就绪：窗口原本藏在托盘（刚被显示出来），微信隐藏后再由程序显示时"
                "UIA 树不会重建。请手动点一次微信主窗口或任务栏图标，等会话列表出来后重试。"
            )
        raise NotAttachedError(
            "微信主界面未就绪：会话列表没渲染出来（可能停在「发现/通讯录」页、被遮挡或已退出登录）。"
        )

    def session_list_ctrl(self) -> Any:
        lst = C.find_aid(self.main, S.SESSION_LIST_AID)
        if lst is None:
            self.ensure_ready()
            lst = C.find_aid(self.main, S.SESSION_LIST_AID)
        if lst is None:
            raise NotAttachedError(
                "没找到左侧会话列表（session_list）。微信版本可能变化，请跑 `wechat-auto doctor`。"
            )
        return lst

    def list_sessions(self) -> list[Session]:
        self.attach()
        lst = self.session_list_ctrl()
        sessions: list[Session] = []
        for cell in C.children(lst):
            cls = C.ctrl_class(cell)
            aid = C.ctrl_aid(cell)
            if cls != S.SESSION_CELL_CLASS or not aid.startswith(S.SESSION_CELL_AID_PREFIX):
                continue
            raw = C.ctrl_name(cell) or ""
            lines = [x.strip() for x in raw.splitlines() if x.strip()]
            name = lines[0] if lines else aid[len(S.SESSION_CELL_AID_PREFIX):]
            pinned = "已置顶" in lines
            unread = 0
            for line in lines[1:]:
                token = line.strip("[]")
                if token.isdigit() or (token.endswith("条") and token[:-1].isdigit()):
                    unread = int(token.rstrip("条"))
                    break
            preview = ""
            for line in reversed(lines[1:]):
                if line in ("已置顶", "消息免打扰") or line.startswith("["):
                    continue
                if any(ch.isdigit() for ch in line) and (":" in line or line in ("昨天", "今天")):
                    continue
                preview = line
                break
            sessions.append(
                Session(name=name, aid=aid, rect=C.ctrl_rect(cell), preview=preview, pinned=pinned, unread=unread)
            )
        return sessions

    def session_names(self) -> list[str]:
        return [s.name for s in self.list_sessions()]

    def folded_sessions_ctrl(self) -> Any | None:
        return C.find_class(self.main, S.STICKY_FOLD_BUTTON_CLASS)

    def expand_folded(self, settle_ms: int | None = None) -> bool:
        """展开「折叠的置顶聊天」——否则置顶会话在列表里根本取不到。"""
        btn = self.folded_sessions_ctrl()
        if btn is None:
            return False
        rect = C.ctrl_rect(btn)
        point = C.center(rect)
        if not point:
            return False
        win32.bg_click(self.hwnd, *point)
        time.sleep((settle_ms or self.cfg.behavior.switch_settle_ms) / 1000.0)
        return True

    def _key_sessions(self, vk: int, times: int = 1) -> None:
        """键盘驱动会话列表：UIA SetFocus 后投 HOME/PAGEDOWN。

        SetFocus 可能把微信激活到前台（实测在用户用别的窗口时发生过），
        所以这里记下原前台，结束后若被抢走就用 Alt 兜底还原。
        """
        prev = win32.foreground_hwnd()
        lst = self.session_list_ctrl()
        try:
            lst.SetFocus()
        except Exception:
            pass
        try:
            for _ in range(times):
                win32.send_message(self.hwnd, win32.WM_KEYDOWN, vk, 0)
                win32.send_message(self.hwnd, win32.WM_KEYUP, vk, 0)
                time.sleep(0.12)
        finally:
            if prev != self.hwnd and win32.foreground_hwnd() == self.hwnd:
                win32.restore_foreground(prev)

    def _scroll_sessions(self, clicks: int, settle_ms: int = 220) -> None:
        """滚动左侧会话列表：clicks>0 回顶，<0 向下翻页。

        移屏后滚轮消息不可靠（实测列表不动或只动一点），所以优先键盘翻页
        （Home / PageDown，实测不抢前台、不改当前会话），列表没动再退回滚轮。
        """
        lst = self.session_list_ctrl()
        before = [s.name for s in self.list_sessions()[:3]]
        if clicks > 0:
            self._key_sessions(win32.VK_HOME)
        else:
            self._key_sessions(win32.VK_PAGEDOWN, max(1, abs(clicks) // 3))
        if [s.name for s in self.list_sessions()[:3]] == before:
            point = C.center(C.ctrl_rect(lst))
            if point:
                win32.bg_scroll(self.hwnd, point[0], point[1], clicks)
        time.sleep(settle_ms / 1000.0)

    def _match_sessions(self, name: str) -> list[Session]:
        return [s for s in self.list_sessions() if s.name == name]

    def find_session(self, name: str, *, expand: bool = True, max_pages: int = 14) -> Session:
        matches = self._match_sessions(name)
        if not matches and expand and self.expand_folded():
            matches = self._match_sessions(name)
        if not matches:
            # 列表是虚拟滚动的：先回顶部，再逐页向下扫（移屏后滚轮失灵，_scroll_sessions 会改用键盘）。
            self._scroll_sessions(30)
            for _ in range(max_pages):
                matches = self._match_sessions(name)
                if matches:
                    break
                self._scroll_sessions(-3)
        sessions = self.list_sessions()
        if not matches:
            raise ChatNotFoundError(name, [s.name for s in sessions])
        if len(matches) > 1:
            raise AmbiguousChatError(name, len(matches))
        return matches[0]

    # ----------------------------------------------------------------- 标题栏

    def current_chat(self) -> str:
        self.attach()
        page = C.find_aid(self.main, S.CHAT_PAGE_AID)
        scope = page if page is not None else self.main
        title = C.find(scope, lambda c: C.ctrl_aid(c).endswith(S.TITLE_AID_SUFFIX), max_depth=20)
        if title is None:
            title = C.find(self.main, lambda c: C.ctrl_aid(c).endswith(S.TITLE_AID_SUFFIX), max_depth=24)
        return (C.ctrl_name(title) or "").strip() if title is not None else ""

    def chat_kind(self) -> str:
        """靠标题栏控件类型判断 private / group / unknown。"""
        self.attach()
        if C.find_class(self.main, S.TITLE_BAR_GROUP_CLASS) is not None:
            return "group"
        if C.find_class(self.main, S.TITLE_BAR_PRIVATE_CLASS) is not None:
            return "private"
        return "unknown"

    # --------------------------------------------------------------- 切会话

    def open_chat(
        self, name: str, *, force: bool = False, settle_ms: int | None = None, attempts: int = 2
    ) -> bool:
        cur = self.current_chat()
        if cur == name:
            return False
        if self.cfg.behavior.quiet_ui:
            raise GuardBlockedError('静默模式只读当前会话，不自动切换。')
        self._guard(f"切换到会话「{name}」", force)
        self.ensure_ready(force=force)  # 先确保树就绪并把窗口挪出用户眼前
        last = ""
        for attempt in range(1, max(1, attempts) + 1):
            # 每次重取坐标：虚拟列表滚动/重排会让上一轮的 rect 失效，
            # 拿旧坐标点下去会落到隔壁会话（曾把「文件传输助手」点成别的会话）。
            cell = self.find_session(name, expand=(attempt == 1))
            point = C.center(cell.rect)
            if not point:
                raise ChatNotFoundError(name, self.session_names())
            with self.keep_focus():
                win32.bg_click(self.hwnd, *point)
                ok = C.wait_for(
                    lambda: self.current_chat() == name,
                    timeout_ms=max(600, settle_ms or self.cfg.behavior.switch_settle_ms * 4),
                )
            if ok:
                return True
            last = self.current_chat()
        raise NotAttachedError(
            f"点开「{name}」后标题栏没有变成该会话（当前为「{last}」）。"
        )

    def ensure_chat(self, name: str, *, force: bool = False) -> bool:
        return self.open_chat(name, force=force)

    # ----------------------------------------------------------------- 输入框

    def input_ctrl(self) -> Any:
        self.attach()
        box = C.find_aid(self.main, S.INPUT_AID, max_depth=20)
        if box is None:
            box = C.find(self.main, lambda c: C.ctrl_class(c) == S.INPUT_CLASS, max_depth=20)
        if box is None:
            raise NotAttachedError("没找到输入框（chat_input_field）。")
        return box

    def input_value(self) -> str:
        box = self.input_ctrl()
        try:
            return str(box.GetValuePattern().Value or "")
        except Exception:
            return ""

    def set_input(self, text: str) -> None:
        box = self.input_ctrl()
        try:
            vp = box.GetValuePattern()
            vp.SetValue("")
            vp.SetValue(text)
        except Exception as exc:  # noqa: BLE001
            raise SendError(f"写入输入框失败：{exc}") from exc

    def clear_input(self) -> None:
        try:
            self.input_ctrl().GetValuePattern().SetValue("")
        except Exception:
            pass

    def send_button(self) -> Any:
        self.attach()
        page = C.find_aid(self.main, S.CHAT_PAGE_AID) or self.main
        return C.find(page, lambda c: C.ctrl_name(c) == S.SEND_BUTTON_NAME, max_depth=20) or C.find(
            self.main, lambda c: C.ctrl_name(c) == S.SEND_BUTTON_NAME, max_depth=20
        )

    def click_send(self) -> None:
        btn = self.send_button()
        if btn is None:
            raise SendError("没找到「发送」按钮。")
        point = C.center(C.ctrl_rect(btn))
        if not point:
            raise SendError("「发送」按钮没有可用坐标。")
        win32.bg_click(self.hwnd, *point)

    # ------------------------------------------------------------- 发送文字

    def send_text(
        self,
        chat: str,
        text: str,
        *,
        verify: bool = True,
        force: bool = False,
        batch_id: str = "",
    ) -> SendResult:
        t0 = time.perf_counter()
        text = text if text is not None else ""
        if not text.strip():
            raise SendError("空消息不发送。")
        self.cfg.require_allowed(chat)
        digest = sha256_bytes(text.encode("utf-8"))
        if self.dry_run:
            return SendResult(
                ok=True, chat=chat, kind="text", payload=text, sha256=digest,
                detail="dry-run 未真正发送", method="dry-run", batch_id=batch_id,
            )

        if self.cfg.behavior.quiet_ui:
            from . import quiet
            quiet.send(self, chat, text, self.cfg.behavior.verify_timeout_ms)
            return SendResult(ok=True, chat=chat, kind='text', payload=text, sha256=digest,
                              method='quiet-invoke', elapsed_ms=(time.perf_counter()-t0)*1000, batch_id=batch_id)
        self._guard('发送文字', force)
        self.snapshot_focus()
        self.ensure_chat(chat, force=force)
        with self.keep_focus():
            self.set_input(text)
            readback = self.input_value()
            if readback.strip() != text.strip():
                self.clear_input()
                raise VerifyError(f"输入框回读不一致（写入 {len(text)} 字，回读 {len(readback)} 字），已清空。")
            self.click_send()

        ok_empty = C.wait_for(lambda: self.input_value() == "", timeout_ms=3000)
        if not ok_empty and verify:
            self.clear_input()
            raise VerifyError("点击「发送」后输入框未清空，判定发送失败。")

        if verify:
            ok_seen = C.wait_for(
                lambda: any(m.text.strip() == text.strip() for m in self.read_items() if m.kind == "text"),
                timeout_ms=self.cfg.behavior.verify_timeout_ms,
                poll_ms=self.cfg.behavior.verify_poll_ms,
            )
            if not ok_seen:
                self.log.warning("已点发送，但消息窗口里没看到文本（可能被折叠/虚拟列表未渲染）")

        elapsed = (time.perf_counter() - t0) * 1000
        return SendResult(
            ok=True, chat=chat, kind="text", payload=text, sha256=digest,
            detail=f"后台 SendMessageW；focus_unchanged={self.focus_unchanged()}",
            method="background", elapsed_ms=elapsed, batch_id=batch_id,
        )

    # --------------------------------------------------------------- 读消息

    def messages_ctrl(self) -> Any:
        self.attach()
        lst = C.find_aid(self.main, S.MESSAGE_LIST_AID, max_depth=20)
        if lst is None:
            raise NotAttachedError("没找到消息列表（chat_message_list）。")
        return lst

    def read_items(self, *, chat: str | None = None) -> list[Message]:
        lst = self.messages_ctrl()
        chat_name = chat if chat is not None else self.current_chat()
        out: list[Message] = []
        for item in C.children(lst):
            cls = C.ctrl_class(item)
            raw = C.ctrl_name(item) or ""
            kind = classify_item(cls, raw)
            text = raw
            meta: dict[str, Any] = {}
            if kind == "file":
                lines = [x for x in raw.splitlines() if x.strip()]
                meta["filename"] = lines[1] if len(lines) > 1 else ""
                meta["pending"] = any("上传" in x or "%" in x for x in lines)
                text = meta["filename"]
            if kind == "time":
                meta["marker"] = raw.strip()
            fp = fingerprint(kind, text if kind != "time" else f"{raw}|{len(out)}")
            ts = _now_iso()
            out.append(
                Message(
                    chat=chat_name,
                    kind=kind,
                    text=text,
                    raw=raw,
                    fp=fp,
                    rect=C.ctrl_rect(item),
                    ts=ts,
                    meta=meta,
                )
            )
        return out

    def tail_text(self, n: int = 30) -> list[str]:
        items = [m for m in self.read_items() if m.kind not in ("time", "system")]
        return [m.text for m in items[-n:]]

    def read_messages(
        self,
        chat: str | None = None,
        *,
        limit: int | None = None,
        force: bool = False,
        restore: bool | None = None,
    ) -> list[Message]:
        """读一个会话的消息窗口。默认读完回到原会话，避免干扰用户视线。"""
        original = self.current_chat()
        target = chat or original
        if not target:
            raise NotAttachedError("当前没有打开的会话。")
        switched = False
        items: list[Message] = []
        try:
            if target != original:
                self._guard(f"读取会话「{target}」", force)
                switched = self.open_chat(target, force=force) or True
            items = self.read_items(chat=target)
        finally:
            want_restore = self.cfg.behavior.restore_after_read if restore is None else restore
            if switched and want_restore and original:
                try:
                    self.open_chat(original, force=True)
                except Exception as exc:  # noqa: BLE001
                    self.log.warning("读完回切「%s」失败：%s", original, exc)
        limit = limit if limit is not None else self.cfg.behavior.read_limit
        return items[-limit:] if limit and limit > 0 else items

    def message_count(self) -> int:
        return len(C.children(self.messages_ctrl()))

    # ------------------------------------------------------------- 诊断快照

    def doctor_report(self) -> dict[str, Any]:
        self.attach(force=True)
        report: dict[str, Any] = {
            "hwnd": self._hwnd,
            "class": win32.class_name(self._hwnd),
            "title": win32.window_title(self._hwnd),
            "rect": win32.window_rect(self._hwnd),
            "uia_main": C.ctrl_class(self.main),
        }
        checks: dict[str, str] = {}

        def _probe(label: str, fn: Callable[[], Any]) -> None:
            try:
                found = fn()
                checks[label] = C.describe(found) if found is not None else "未找到"
            except Exception as exc:  # noqa: BLE001
                checks[label] = f"异常：{exc}"

        _probe("session_list", lambda: C.find_aid(self.main, S.SESSION_LIST_AID))
        _probe("chat_page", lambda: C.find_aid(self.main, S.CHAT_PAGE_AID))
        _probe("title", lambda: C.find(self.main, lambda c: C.ctrl_aid(c).endswith(S.TITLE_AID_SUFFIX), max_depth=24))
        _probe("message_list", lambda: C.find_aid(self.main, S.MESSAGE_LIST_AID))
        _probe("input", lambda: C.find_aid(self.main, S.INPUT_AID))
        _probe("send_button", lambda: self.send_button())
        _probe("file_button", lambda: C.find_name(self.main, S.FILE_BUTTON_NAME))
        report["controls"] = checks
        try:
            report["current_chat"] = self.current_chat()
            report["chat_kind"] = self.chat_kind()
            report["message_count"] = self.message_count()
            report["sessions_preview"] = [s.name for s in self.list_sessions()[:15]]
        except Exception as exc:  # noqa: BLE001
            report["runtime_error"] = str(exc)
        return report
