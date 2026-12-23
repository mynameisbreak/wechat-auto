"""不抢前台：show_window/release 的摆放与恢复。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from wechat_auto.models import Session
from wechat_auto.ui import client as client_mod
from wechat_auto.ui.client import WeChatUI


def _ui(*, no_activate: bool = True, offscreen: bool = True) -> WeChatUI:
    cfg = SimpleNamespace(
        behavior=SimpleNamespace(no_activate=no_activate, offscreen=offscreen, guard_foreground=True)
    )
    ui = WeChatUI.__new__(WeChatUI)  # 绕过 Config 依赖，只测摆放逻辑
    ui.cfg = cfg
    ui.log = SimpleNamespace(debug=lambda *a, **k: None, info=lambda *a, **k: None)
    ui._hwnd = 7
    ui._ctrl = None
    ui._evidence = {}
    ui._parked = None
    ui._was_hidden = False
    ui._frida = None
    return ui


@pytest.fixture
def calls(monkeypatch):
    rec: list[tuple] = []
    monkeypatch.setattr(client_mod.win32, "is_window", lambda h: True)
    monkeypatch.setattr(client_mod.win32, "is_visible", lambda h: False)
    monkeypatch.setattr(client_mod.win32, "window_rect", lambda h: (-13, 64, 2893, 1717))
    monkeypatch.setattr(client_mod.win32, "show_no_activate", lambda h: rec.append(("show", h)) or True)
    monkeypatch.setattr(client_mod.win32, "move_offscreen", lambda h: rec.append(("offscreen", h)) or True)
    monkeypatch.setattr(client_mod.win32, "send_to_bottom", lambda h: rec.append(("bottom", h)) or True)
    monkeypatch.setattr(client_mod.win32, "move_to", lambda h, x, y: rec.append(("move_to", h, x, y)) or True)
    monkeypatch.setattr(client_mod.win32, "hide_window", lambda h: rec.append(("hide", h)) or True)
    monkeypatch.setattr(client_mod.win32, "maximize_window", lambda h: rec.append(("max", h)) or True)
    return rec


def test_show_window_hidden_parks_offscreen(calls):
    ui = _ui()
    ui.show_window()
    assert calls == [("show", 7), ("offscreen", 7)]
    assert ui._parked == (-13, 64)
    assert ui._was_hidden is True


def test_show_window_visible_still_parks(calls, monkeypatch):
    monkeypatch.setattr(client_mod.win32, "is_visible", lambda h: True)
    ui = _ui()
    ui.show_window()
    assert calls == [("offscreen", 7)]
    assert ui._parked == (-13, 64)
    assert ui._was_hidden is False


def test_show_window_offscreen_off_uses_bottom(calls, monkeypatch):
    monkeypatch.setattr(client_mod.win32, "is_visible", lambda h: True)
    ui = _ui(offscreen=False)
    ui.show_window()
    assert calls == [("bottom", 7)]


def test_show_window_no_activate_off_maximizes(calls):
    ui = _ui(no_activate=False)
    ui.show_window()
    assert calls == [("max", 7)]
    assert ui._parked is None


def test_release_restores_position_and_hides(calls):
    ui = _ui()
    ui._parked = (-13, 64)
    ui._was_hidden = True
    ui.release()
    assert calls == [("move_to", 7, -13, 64), ("hide", 7)]
    assert ui._parked is None
    assert ui._was_hidden is False


def test_release_is_noop_when_window_gone(calls, monkeypatch):
    monkeypatch.setattr(client_mod.win32, "is_window", lambda h: False)
    ui = _ui()
    ui._parked = (-13, 64)
    ui.release()
    assert calls == []
    assert ui._parked is None


def test_release_stops_guard(calls):
    ui = _ui()
    stopped: list[bool] = []
    ui._frida = SimpleNamespace(close=lambda: stopped.append(True))
    ui.release()
    assert stopped == [True]
    assert ui._frida is None


def test_service_close_releases_ui(calls):
    from wechat_auto import services

    released: list[bool] = []
    svc = services.Service.__new__(services.Service)
    svc.cfg = SimpleNamespace()
    svc.log = SimpleNamespace(debug=lambda *a, **k: None)
    svc.dry_run = True
    svc._ui = SimpleNamespace(release=lambda: released.append(True))
    svc._store = None
    svc._sender = None
    svc._recaller = None
    svc._roster = None
    svc.close()
    assert released == [True]
    assert svc._ui is None

def test_cli_flags_override_behavior() -> None:
    from wechat_auto.cli import build_parser

    off = build_parser().parse_args(["doctor"])
    assert off.no_activate is None and off.offscreen is None

    on = build_parser().parse_args(["--no-activate", "--offscreen", "doctor"])
    assert on.no_activate is True and on.offscreen is True

    legacy = build_parser().parse_args(["--activate", "--no-offscreen", "doctor"])
    assert legacy.no_activate is False and legacy.offscreen is False


def test_ensure_ready_refuses_when_wechat_foreground(calls, monkeypatch) -> None:
    """用户在微信里时，ensure_ready 不做任何摆放/点击。"""
    from wechat_auto.errors import GuardBlockedError

    ui = _ui()
    monkeypatch.setattr(ui, "attach", lambda *a, **k: None)
    monkeypatch.setattr(client_mod.win32, "foreground_hwnd", lambda: ui._hwnd)

    with pytest.raises(GuardBlockedError):
        ui.ensure_ready()

    assert calls == []  # 没有 show/offscreen/bottom 任何动作

    # 让出前台后放行
    monkeypatch.setattr(client_mod.win32, "foreground_hwnd", lambda: 99)
    monkeypatch.setattr(ui, "show_window", lambda *a, **k: calls.append(("show", ui._hwnd)))
    monkeypatch.setattr(client_mod.win32, "is_minimized", lambda h: False)
    monkeypatch.setattr(client_mod.win32, "is_visible", lambda h: True)
    monkeypatch.setattr(client_mod.C, "wait_for", lambda *a, **k: False)
    with pytest.raises(Exception) as exc:  # 走到「会话列表没渲染」才停
        ui.ensure_ready()
    assert not isinstance(exc.value, GuardBlockedError)
    assert ("show", ui._hwnd) in calls


def test_scroll_sessions_uses_keyboard(monkeypatch) -> None:
    """移屏后滚轮不可靠：回顶用 Home、向下用 PageDown，列表没动再退回滚轮。"""
    ui = _ui()
    keys: list[int] = []
    scrolled: list[int] = []
    focused: list[bool] = []

    class _List:
        def SetFocus(self) -> None:
            focused.append(True)

    monkeypatch.setattr(ui, "attach", lambda *a, **k: None)
    monkeypatch.setattr(ui, "session_list_ctrl", lambda: _List())
    monkeypatch.setattr(
        ui, "list_sessions", lambda: [Session(name="列表没动", aid="a", rect=(0, 0, 1, 1))]
    )
    monkeypatch.setattr(client_mod.win32, "foreground_hwnd", lambda: 99)
    monkeypatch.setattr(client_mod.C, "center", lambda r: (10, 10))
    monkeypatch.setattr(client_mod.win32, "bg_scroll", lambda h, x, y, c: scrolled.append(c))
    monkeypatch.setattr(
        client_mod.win32,
        "send_message",
        lambda h, m, w, l: keys.append(w) if m == client_mod.win32.WM_KEYDOWN else 0,
    )

    ui._scroll_sessions(30)
    assert focused[0] is True
    assert client_mod.win32.VK_HOME in keys          # 回顶 → Home
    assert scrolled  # 键盘没把列表翻动（mock 列表固定）→ 仍退回滚轮试一次

    keys.clear()
    scrolled.clear()
    ui._scroll_sessions(-3)
    assert keys.count(client_mod.win32.VK_PAGEDOWN) == 1   # 向下 → 每页一次 PageDown
    assert scrolled


def test_key_sessions_restores_foreground_if_activated(monkeypatch) -> None:
    """SetFocus 若把微信顶到前台，结束后用 Alt 兜底还原原前台。"""
    ui = _ui()
    restored: list[int] = []
    fg = {"v": 55}

    def _send(h, m, w, l):
        if m == client_mod.win32.WM_KEYDOWN:
            fg["v"] = ui._hwnd  # 模拟 SetFocus/按键把微信带到前台
        return 0

    monkeypatch.setattr(ui, "attach", lambda *a, **k: None)
    monkeypatch.setattr(ui, "session_list_ctrl", lambda: SimpleNamespace(SetFocus=lambda: None))
    monkeypatch.setattr(client_mod.win32, "send_message", _send)
    monkeypatch.setattr(client_mod.win32, "foreground_hwnd", lambda: fg["v"])
    monkeypatch.setattr(client_mod.win32, "restore_foreground", lambda h: restored.append(h))

    ui._key_sessions(client_mod.win32.VK_HOME)

    assert restored == [55]


def test_reclaim_restores_when_wechat_takes_foreground(monkeypatch) -> None:
    ui = _ui()
    state = {"fg": 7, "restored": []}

    def _restore(h):
        state["restored"].append(h)
        state["fg"] = h
        return True

    monkeypatch.setattr(ui, "attach", lambda *a, **k: None)
    monkeypatch.setattr(client_mod.win32, "foreground_hwnd", lambda: state["fg"])
    monkeypatch.setattr(client_mod.win32, "restore_foreground", _restore)
    monkeypatch.setattr(client_mod.time, "sleep", lambda s: None)

    assert ui._reclaim(99, ms=50) is True
    assert state["restored"] == [99]
    assert state["fg"] == 99