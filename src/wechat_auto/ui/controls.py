"""控件读取工具：容错读取属性、遍历、查找、等待。

微信 Qt 控件树在点击后会重建，旧句柄再访问会抛 COMError(-2147220991)。
因此这里所有属性读取都包在 try 中，且上层遵守「先快照坐标/属性，再操作」。
"""
from __future__ import annotations

import time
from typing import Any, Callable, Iterator

from ._uia import auto

# 判断用谓词：接收控件对象，返回 bool
Predicate = Callable[[Any], bool]


def ctrl_class(ctrl: Any) -> str:
    try:
        return ctrl.ClassName or ""
    except Exception:
        return ""


def ctrl_aid(ctrl: Any) -> str:
    try:
        return ctrl.AutomationId or ""
    except Exception:
        return ""


def ctrl_name(ctrl: Any) -> str:
    try:
        return ctrl.Name or ""
    except Exception:
        return ""


def ctrl_type(ctrl: Any) -> str:
    try:
        return ctrl.ControlTypeName or ""
    except Exception:
        return ""


def ctrl_rect(ctrl: Any) -> tuple[int, int, int, int] | None:
    try:
        r = ctrl.BoundingRectangle
        if r.right <= r.left or r.bottom <= r.top:
            return None
        return int(r.left), int(r.top), int(r.right), int(r.bottom)
    except Exception:
        return None


def center(rect: tuple[int, int, int, int] | None) -> tuple[int, int] | None:
    if not rect:
        return None
    return (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2


def children(ctrl: Any, attempts: int = 3) -> list[Any]:
    for i in range(attempts):
        try:
            return list(ctrl.GetChildren() or [])
        except Exception:
            if i == attempts - 1:
                return []
            time.sleep(0.08)
    return []


def descendants(ctrl: Any, max_depth: int = 20, cap: int = 4000) -> Iterator[Any]:
    stack = [(ctrl, 0)]
    n = 0
    while stack:
        c, d = stack.pop()
        if d > max_depth or n >= cap:
            continue
        for k in children(c):
            n += 1
            if n > cap:
                return
            yield k, d + 1
            stack.append((k, d + 1))


def find(root: Any, pred: Predicate, max_depth: int = 20, cap: int = 4000) -> Any | None:
    for c, _d in descendants(root, max_depth, cap):
        try:
            if pred(c):
                return c
        except Exception:
            continue
    return None


def find_aid(root: Any, aid: str, *, suffix: bool = False, max_depth: int = 20) -> Any | None:
    return find(
        root,
        (lambda c: ctrl_aid(c).endswith(aid)) if suffix else (lambda c: ctrl_aid(c) == aid),
        max_depth=max_depth,
    )


def find_name(root: Any, name: str, *, cls: str | None = None, max_depth: int = 20) -> Any | None:
    def _pred(c: Any) -> bool:
        if ctrl_name(c) != name:
            return False
        return cls is None or ctrl_class(c) == cls

    return find(root, _pred, max_depth=max_depth)


def find_class(root: Any, cls: str, max_depth: int = 20) -> Any | None:
    return find(root, lambda c: ctrl_class(c) == cls, max_depth=max_depth)


def wait_for(pred: Callable[[], bool], timeout_ms: int, poll_ms: int = 120) -> bool:
    deadline = time.perf_counter() + timeout_ms / 1000.0
    while time.perf_counter() < deadline:
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(poll_ms / 1000.0)
    try:
        return bool(pred())
    except Exception:
        return False


def describe(ctrl: Any) -> str:
    rect = ctrl_rect(ctrl)
    return f"{ctrl_class(ctrl)}|aid={ctrl_aid(ctrl)}|{ctrl_type(ctrl)}|{ctrl_name(ctrl)[:40]!r}|{rect}"


__all__ = [
    "auto",
    "ctrl_class",
    "ctrl_aid",
    "ctrl_name",
    "ctrl_type",
    "ctrl_rect",
    "center",
    "children",
    "descendants",
    "find",
    "find_aid",
    "find_name",
    "find_class",
    "wait_for",
    "describe",
]
