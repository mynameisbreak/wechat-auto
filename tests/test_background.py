import pytest
from wechat_auto import background as bg
from wechat_auto.errors import GuardBlockedError


def test_desktop_guard(monkeypatch):
    for pair in [('Default','Default'), (bg.NAME,bg.NAME), (bg.NAME,None)]:
        monkeypatch.setattr(bg, 'desktops', lambda: pair)
        with pytest.raises(GuardBlockedError):
            bg.check()
    monkeypatch.setattr(bg, 'desktops', lambda: (bg.NAME,'Default'))
    bg.check()


def test_window_guard(monkeypatch):
    monkeypatch.setattr(bg, 'desktops', lambda: (bg.NAME,'Default'))
    monkeypatch.setattr(bg, 'local_windows', lambda: {123})
    bg.check(123)
    with pytest.raises(GuardBlockedError):
        bg.check(456)
