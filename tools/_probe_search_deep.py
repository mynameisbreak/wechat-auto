"""诊断：parked 状态下 (a) 搜索框 SetValue 是否真的生效 (b) 滚轮翻列表是否可用。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.config import Config  # noqa: E402
from wechat_auto.ui import controls as C  # noqa: E402
from wechat_auto.ui.client import WeChatUI  # noqa: E402


def main() -> int:
    cfg = Config.load(ROOT / "config.example.toml")
    ui = WeChatUI(cfg)
    ui.attach()
    fg0 = win32.foreground_hwnd()
    print("fg0", fg0)
    if fg0 == ui.hwnd:
        print("SKIP: 微信在前台")
        return 2

    ui.show_window()
    try:
        edit = ui.search_edit()
        print("search_edit", bool(edit))
        if edit is not None:
            vp = edit.GetValuePattern()
            print("value before", repr(vp.Value if vp else None))
            print("set_search ->", ui.set_search("文件传输助手"))
            time.sleep(0.8)
            vp = edit.GetValuePattern()
            print("value after", repr(vp.Value if vp else None))
            print("rows after search", len(ui.list_sessions()))
            print("names", [s.name for s in ui.list_sessions()][:6])
            ui.clear_search()
            time.sleep(0.4)
            print("value cleared", repr(edit.GetValuePattern().Value if edit.GetValuePattern() else None))

        print("--- scroll test ---")
        print("page0", [s.name for s in ui.list_sessions()][:5])
        for i in range(3):
            ui._scroll_sessions(-3)
            time.sleep(0.25)
        names = [s.name for s in ui.list_sessions()]
        print("after scroll down", len(names), names[:6])
        hit = [s for s in names if s == "文件传输助手"]
        print("found by scroll", bool(hit))
        ui._scroll_sessions(30)
        time.sleep(0.3)
        print("back to top", [s.name for s in ui.list_sessions()][:3])
        return 0
    finally:
        ui.release()
        print("released rect", win32.window_rect(ui.hwnd), "fg", win32.foreground_hwnd())


if __name__ == "__main__":
    raise SystemExit(main())
