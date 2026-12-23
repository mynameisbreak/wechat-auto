"""日志：文件 + 控制台，避免重复 handler。

注意交接文档的坑：stdout 只允许在入口包装一次，模块内绝不再包，否则旧的
TextIOWrapper 被回收时会关闭 buffer，抛 `ValueError: I/O operation on closed file`。
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_FMT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"
_DATEFMT = "%H:%M:%S"
_ROOT = "wechat_auto"


def setup(level: str = "INFO", file: str | Path | None = None) -> logging.Logger:
    logger = logging.getLogger(_ROOT)
    logger.setLevel(getattr(logging, str(level).upper(), logging.INFO))
    logger.propagate = False

    # 去重：同进程内重复调用不叠加 handler
    for h in list(logger.handlers):
        logger.removeHandler(h)
        try:
            h.close()
        except Exception:
            pass

    fmt = logging.Formatter(_FMT, _DATEFMT)
    if file:
        p = Path(file)
        p.parent.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(p, maxBytes=4 * 1024 * 1024, backupCount=5, encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)

    sh = logging.StreamHandler(stream=sys.stderr)
    sh.setFormatter(fmt)
    logger.addHandler(sh)
    return logger


def get(name: str = "") -> logging.Logger:
    return logging.getLogger(f"{_ROOT}.{name}" if name else _ROOT)
