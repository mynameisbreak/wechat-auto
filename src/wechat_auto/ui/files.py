"""发文件：后台点「发送文件」→ 操作原生文件对话框 → 校验文件气泡。

交接文档判定「发文件无法后台化」，因为它试的都是「往聊天输入框塞路径」
（CF_HDROP+WM_PASTE / Ctrl+V / WM_DROPFILES）。本模块走另一条路：
真点工具栏按钮让微信自己弹文件对话框，再用 **窗口消息** 填路径并点「打开」。

关键区别（实机验证得出）：
  微信主界面是 Qt 单渲染面，所以鼠标消息发给顶层 hwnd 就能命中子控件；
  但文件对话框是原生 Win32 #32770，鼠标消息不会被转发给子按钮。
  因此对话框一律用 WM_SETTEXT / BM_CLICK / WM_COMMAND(IDOK) 直达目标控件。

副作用：原生公共对话框弹出时一定会抢前台。本模块记录原前台窗口，
完成后立刻还回去（SetForegroundWindow → SwitchToThisWindow 兜底）。
"""
from __future__ import annotations

from collections import Counter
import os
import time
from dataclasses import dataclass, field
from typing import Any

from .. import selectors as S
from .. import win32
from ..config import Config
from ..errors import DialogError, NotAttachedError, VerifyError
from ..logutil import get as get_logger
from . import controls as C
from ._uia import auto
from .client import WeChatUI


@dataclass
class FileReport:
    ok: bool
    chat: str
    files: list[str] = field(default_factory=list)
    method: str = ""
    detail: str = ""
    elapsed_ms: int = 0
    dialog_hwnd: int = 0
    missing: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "chat": self.chat,
            "files": self.files,
            "missing": self.missing,
            "method": self.method,
            "detail": self.detail,
            "elapsed_ms": self.elapsed_ms,
            "dialog_hwnd": self.dialog_hwnd,
        }


class FileSender:
    def __init__(self, ui: WeChatUI, cfg: Config, logger: Any | None = None) -> None:
        self.ui = ui
        self.cfg = cfg
        self.log = logger or get_logger("files")

    # --------------------------------------------------------------- 前置校验

    def _validate(self, paths: list[str]) -> list[str]:
        if not paths:
            raise DialogError("没有给出文件路径。")
        if len(paths) > self.cfg.files.max_files:
            raise DialogError(f"一次最多 {self.cfg.files.max_files} 个文件。")
        out: list[str] = []
        total = 0
        for p in paths:
            ap = os.path.abspath(os.path.expanduser(p))
            if not os.path.exists(ap):
                raise DialogError(f"文件不存在：{ap}")
            if os.path.isdir(ap):
                raise DialogError(f"暂不支持整个目录：{ap}")
            total += os.path.getsize(ap)
            out.append(ap)
        if total > self.cfg.files.max_total_mb * 1024 * 1024:
            raise DialogError(f"总大小超过 {self.cfg.files.max_total_mb}MB 上限。")
        return out

    # ------------------------------------------------------------- 对话框定位

    def _snapshot_windows(self) -> set[int]:
        pid = win32.window_pid(self.ui.hwnd)
        return {w["hwnd"] for w in win32.windows_of_pid(pid) if w["visible"]}

    def _file_button(self) -> Any:
        btn = C.find_name(self.ui.main, S.FILE_BUTTON_NAME)
        if btn is None:
            raise NotAttachedError("没找到「发送文件」按钮。")
        return btn

    def open_dialog(self) -> int:
        before = self._snapshot_windows()
        btn = self._file_button()
        point = C.center(C.ctrl_rect(btn))
        if not point:
            raise DialogError("「发送文件」按钮没有可用坐标。")
        win32.bg_click(self.ui.hwnd, *point)
        pid = win32.window_pid(self.ui.hwnd)
        deadline = time.perf_counter() + self.cfg.files.dialog_timeout_ms / 1000.0
        while time.perf_counter() < deadline:
            for w in win32.windows_of_pid(pid):
                if not w["visible"] or w["hwnd"] in before or w["hwnd"] == self.ui.hwnd:
                    continue
                if w["cls"] == "#32770" and any(
                    k in (w["title"] or "") for k in S.DIALOG_TITLE_HINTS
                ):
                    self.log.debug(
                        "文件对话框 hwnd=%s cls=%s title=%r rect=%s",
                        w["hwnd"], w["cls"], w["title"], w["rect"],
                    )
                    time.sleep(0.2)
                    return int(w["hwnd"])
            time.sleep(0.08)
        raise DialogError(
            f"点击「{S.FILE_BUTTON_NAME}」后 {self.cfg.files.dialog_timeout_ms}ms 内没等到文件对话框。"
        )

    def _dialog_ctrl(self, hwnd: int) -> Any:
        return auto().ControlFromHandle(hwnd)

    # --------------------------------------------------------------- 对话框内操作

    def _filename_edit(self, dlg: Any) -> Any | None:
        for ctrl, _ in C.descendants(dlg, max_depth=14):
            kind = C.ctrl_type(ctrl)
            if kind not in ('EditControl', 'ComboBoxControl'):
                continue
            name = C.ctrl_name(ctrl).replace('&', '').strip().casefold()
            if C.ctrl_aid(ctrl) != S.DIALOG_EDIT_AID and not name.startswith(('文件名', 'file name')):
                continue
            if kind == 'EditControl':
                return ctrl
            edit = C.find(ctrl, lambda c: C.ctrl_type(c) == 'EditControl', max_depth=4)
            if edit is not None:
                return edit
        return None

    def _fill_path(self, dlg_hwnd: int, text: str) -> str:
        dlg = self._dialog_ctrl(dlg_hwnd)
        edit = self._filename_edit(dlg)
        if edit is None:
            raise DialogError("文件对话框里没找到「文件名」输入框。")
        hwnd_edit = int(getattr(edit, "NativeWindowHandle", 0) or 0)
        if hwnd_edit:
            win32.set_window_text(hwnd_edit, text)
            time.sleep(0.05)
            got = win32.get_window_text(hwnd_edit)
            if got == text:
                return "wm-settext"
        try:
            pattern = edit.GetValuePattern()
            pattern.SetValue(text)
            time.sleep(0.05)
            if pattern.Value == text:
                return "uia-setvalue"
        except Exception as exc:  # noqa: BLE001
            raise DialogError(f"写入文件路径失败：{exc}") from exc
        raise DialogError("写入文件路径后回读不一致。")

    def _dialog_button(self, dlg: Any, names: tuple[str, ...], aid: str) -> Any | None:
        for ctrl, _depth in C.descendants(dlg, max_depth=12):
            if C.ctrl_type(ctrl) != "ButtonControl":
                continue
            label = C.ctrl_name(ctrl).replace("&", "").split("(")[0].strip()
            if C.ctrl_aid(ctrl) == aid or label in names:
                return ctrl
        return None

    def _confirm_open(self, dlg_hwnd: int, timeout_ms: int = 1800) -> bool:
        # 让模态对话框自己的消息循环处理 IDOK，超时也不重复提交。
        if not win32.user32.PostMessageW(dlg_hwnd, win32.WM_COMMAND, S.IDOK, 0):
            raise DialogError('投递打开命令失败。')
        return self._wait_dialog_gone(dlg_hwnd, timeout_ms)

    def dismiss_dialog(self, dlg_hwnd: int) -> bool:
        try:
            dlg = self._dialog_ctrl(dlg_hwnd)
            btn = self._dialog_button(dlg, S.CANCEL_BUTTON_NAMES, S.DIALOG_BUTTON_AID_CANCEL)
            hwnd_btn = int(getattr(btn, "NativeWindowHandle", 0) or 0) if btn is not None else 0
            if hwnd_btn:
                win32.send_message(hwnd_btn, win32.BM_CLICK)
                if self._wait_dialog_gone(dlg_hwnd, 900):
                    return True
            win32.send_message(dlg_hwnd, win32.WM_COMMAND, S.IDCANCEL, 0)
            if self._wait_dialog_gone(dlg_hwnd, 900):
                return True
        except Exception:
            pass
        win32.close_window(dlg_hwnd)
        return self._wait_dialog_gone(dlg_hwnd, 1500)

    def _wait_dialog_gone(self, dlg_hwnd: int, timeout_ms: int = 4000) -> bool:
        return C.wait_for(lambda: not win32.is_window(dlg_hwnd), timeout_ms=timeout_ms, poll_ms=120)

    # ------------------------------------------------------------------ 主流程

    def _upload(self, paths: list[str], methods: list[str]) -> int:
        dlg = self.open_dialog()
        got = False
        try:
            text = " ".join(f'"{p}"' for p in paths) if len(paths) > 1 else paths[0]
            methods.append(f"fill={self._fill_path(dlg, text)}")
            got = self._confirm_open(dlg)
            if not got:
                raise DialogError("点了「打开」但对话框没消失。")
            return dlg
        finally:
            if not got:
                self.dismiss_dialog(dlg)

    def _file_counts(self, chat: str, *, completed: bool) -> Counter[str]:
        if self.ui.current_chat() != chat:
            raise VerifyError('会话已切换，停止文件操作。')
        return Counter(m.filename for m in self.ui.read_items(chat=chat)
                       if m.kind == 'file' and m.direction is not False
                       and (not completed or not m.upload_pending))

    def send(self, chat: str, paths: list[str], *, force: bool = False, verify: bool = True) -> FileReport:
        t0 = time.perf_counter()
        files = self._validate(paths)
        self.cfg.require_allowed(chat)
        if self.ui.dry_run:
            return FileReport(
                ok=True, chat=chat, files=files, method="dry-run",
                detail="dry-run 未真正上传",
            )

        if self.cfg.behavior.quiet_ui:
            raise DialogError('静默模式未发现免弹窗上传路径，未打开文件框。')
        self.ui._guard('发送文件', force)
        prev_fg = win32.foreground_hwnd()
        prev_cursor = win32.cursor_pos()
        methods: list[str] = []
        wanted = Counter(os.path.basename(p) for p in files)
        missing = []
        with self.ui.keep_focus():
            self.ui.ensure_chat(chat, force=force)
            if self.ui.input_value():
                raise DialogError('输入框已有草稿，停止发送附件。')
            before = self._file_counts(chat, completed=False) if verify else Counter()
            dialog_hwnd = self._upload(files, methods)
            # 实机：选文件只会在编辑器插入对象占位符，不代表已发出。
            if C.wait_for(lambda: self.ui.input_value() == '\ufffc' * len(files), timeout_ms=2500):
                if self.ui.current_chat() != chat or self.ui.input_value() != '\ufffc' * len(files):
                    raise DialogError('会话或附件草稿发生变化，停止发送。')
                self.ui.click_send()
                methods.append('draft=sent')
            if verify:
                deadline = time.monotonic() + self.cfg.files.verify_timeout_ms / 1000
                while True:
                    added = self._file_counts(chat, completed=True) - before
                    missing = list((wanted - added).elements())
                    remaining = deadline - time.monotonic()
                    if not missing or remaining <= 0:
                        break
                    time.sleep(min(0.3, remaining))
        restored = win32.foreground_hwnd() == prev_fg
        elapsed = (time.perf_counter() - t0) * 1000
        if missing:
            raise VerifyError("未确认新增文件气泡，请先核对聊天记录，未自动重发：" + "、".join(missing))
        return FileReport(
            ok=True, chat=chat, files=files, method="background",
            detail="；".join(methods)
            + f"；focus_restored={restored}；cursor_unchanged={win32.cursor_pos() == prev_cursor}",
            elapsed_ms=elapsed, dialog_hwnd=dialog_hwnd, missing=missing,
        )

    # ------------------------------------------------------- 前台降级（默认关）

    def send_foreground(self, chat: str, paths: list[str]) -> FileReport:
        """降级路线：先把微信拉到前台，其余逻辑相同。默认不启用。"""
        t0 = time.perf_counter()
        win32.set_foreground(self.ui.hwnd)
        time.sleep(0.4)
        report = self.send(chat, paths, force=True, verify=True)
        report.method = "foreground"
        report.elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return report
