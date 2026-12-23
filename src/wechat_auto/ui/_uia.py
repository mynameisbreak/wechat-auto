"""uiautomation 的惰性导入。

只有 UI 层需要它；业务层与单测在未安装 uiautomation 的环境下也能跑。
"""
from __future__ import annotations

from typing import Any

_module: Any = None
_ERROR: str | None = None


def auto():
    global _module, _ERROR
    if _module is not None:
        return _module
    try:
        import uiautomation as m  # type: ignore
    except Exception as exc:  # noqa: BLE001
        _ERROR = (
            "缺少 uiautomation，或运行在不支持 COM 的环境。\n"
            "建议用已装依赖的解释器：\n"
            "  C:\\Users\\yx\\.workbuddy\\binaries\\python\\versions\\3.13.12\\python.exe\n"
            f"原始错误：{exc}"
        )
        raise RuntimeError(_ERROR) from exc
    _module = m
    return _module
