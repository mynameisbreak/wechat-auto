"""配置：TOML 读取 + 数据类默认值。

相对路径（数据库、日志）都相对项目根目录解析，避免受工作目录影响。
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import ConfigError


@dataclass
class WeChatCfg:
    hwnd: int = 0                  # 0 = 自动发现
    py_exe: str = ""               # 建议指向装了 uiautomation 的解释器


@dataclass
class BehaviorCfg:
    guard_foreground: bool = True      # 微信在前台时暂停"会干扰"的动作
    no_activate: bool = True           # 显示/点击时不抢前台：SW_SHOWNOACTIVATE
    offscreen: bool = True             # no_activate 时把窗口挪到屏幕外（UIA 仍可读，用户完全看不到）
    frida_guard: bool = True           # 装了 frida 时在微信进程内拦掉它自己的 SetForegroundWindow
    switch_settle_ms: int = 320        # 切会话后等待渲染
    restore_after_read: bool = True    # 读完切回原会话
    read_limit: int = 60
    verify_timeout_ms: int = 4000
    verify_poll_ms: int = 120
    force_unlock_after_s: float = 30.0
    quiet_ui: bool = False


@dataclass
class AllowCfg:
    chats: list[str] = field(default_factory=lambda: ["文件传输助手"])


@dataclass
class FilesCfg:
    mode: str = "background"           # background | auto | foreground
    dialog_timeout_ms: int = 2500
    verify_timeout_ms: int = 20000
    max_files: int = 9
    max_total_mb: int = 200


@dataclass
class ReplyRule:
    id: str = ""
    match: str = "keyword"             # keyword | regex | prefix | always
    keywords: list[str] = field(default_factory=list)
    regex: str = ""
    reply: str = ""
    priority: int = 0
    cooldown_s: int | None = None


@dataclass
class ReplyCfg:
    enabled: bool = True
    interval_s: float = 5.0
    cooldown_s: int = 60
    max_per_chat_per_day: int = 200
    quiet_hours: list[int] = field(default_factory=list)   # [start, end) 本地小时
    rules: list[ReplyRule] = field(default_factory=list)


@dataclass
class StoreCfg:
    path: str = "data/wechat_auto.db"
    keep_days: int = 30


@dataclass
class LogCfg:
    level: str = "INFO"
    file: str = "logs/wechat_auto.log"


@dataclass
class Config:
    project_dir: Path
    wechat: WeChatCfg = field(default_factory=WeChatCfg)
    behavior: BehaviorCfg = field(default_factory=BehaviorCfg)
    allow: AllowCfg = field(default_factory=AllowCfg)
    files: FilesCfg = field(default_factory=FilesCfg)
    reply: ReplyCfg = field(default_factory=ReplyCfg)
    store: StoreCfg = field(default_factory=StoreCfg)
    log: LogCfg = field(default_factory=LogCfg)

    # --- 路径解析 ---
    def resolve(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else (self.project_dir / p)

    @property
    def db_path(self) -> Path:
        return self.resolve(self.store.path)

    @property
    def log_path(self) -> Path:
        return self.resolve(self.log.file)

    # --- 权限判定 ---
    def allowed(self, chat: str) -> bool:
        return "*" in self.allow.chats or chat in self.allow.chats

    def require_allowed(self, chat: str) -> None:
        if not self.allowed(chat):
            raise ConfigError(
                f"会话 {chat!r} 不在 allow.chats 白名单内；如确需操作请显式加入配置。"
            )

    # --- 载入 ---
    @classmethod
    def load(cls, path: str | Path | None = None, project_dir: str | Path | None = None) -> "Config":
        root = Path(project_dir) if project_dir else Path.cwd()
        cfg = cls(project_dir=root)
        if path is None:
            candidate = root / "config.toml"
            path = candidate if candidate.exists() else None
        if path is None:
            return cfg
        p = Path(path)
        if not p.is_absolute():
            p = root / p
        if not p.exists():
            raise ConfigError(f"配置文件不存在：{p}")
        try:
            with p.open("rb") as fh:
                raw = tomllib.load(fh)
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"配置文件语法错误：{p} -> {exc}") from exc
        return cls.from_dict(raw, root)

    @classmethod
    def from_dict(cls, raw: dict[str, Any], root: Path) -> "Config":
        cfg = cls(project_dir=root)

        def _apply(obj: Any, data: dict[str, Any], where: str) -> None:
            for key, val in (data or {}).items():
                if not hasattr(obj, key):
                    raise ConfigError(f"{where} 存在未知配置项：{key}")
                setattr(obj, key, val)

        _apply(cfg.wechat, raw.get("wechat", {}), "[wechat]")
        _apply(cfg.behavior, raw.get("behavior", {}), "[behavior]")
        _apply(cfg.allow, raw.get("allow", {}), "[allow]")
        _apply(cfg.files, raw.get("files", {}), "[files]")
        _apply(cfg.store, raw.get("store", {}), "[store]")
        _apply(cfg.log, raw.get("log", {}), "[log]")

        rep = raw.get("reply", {})
        for key, val in rep.items():
            if key == "rules":
                continue
            if not hasattr(cfg.reply, key):
                raise ConfigError(f"[reply] 存在未知配置项：{key}")
            setattr(cfg.reply, key, val)
        cfg.reply.rules = []
        for i, item in enumerate(rep.get("rules", [])):
            rule = ReplyRule()
            _apply(rule, item, f"[[reply.rules]]#{i + 1}")
            if not rule.id:
                rule.id = f"r{i + 1}"
            if rule.match == "keyword" and not rule.keywords:
                raise ConfigError(f"规则 {rule.id}：match=keyword 但 keywords 为空")
            if rule.match == "regex" and not rule.regex:
                raise ConfigError(f"规则 {rule.id}：match=regex 但 regex 为空")
            if not rule.reply:
                raise ConfigError(f"规则 {rule.id}：reply 不能为空")
            cfg.reply.rules.append(rule)

        return cfg

    def validate(self) -> list[str]:
        problems: list[str] = []
        if self.files.mode not in ("background", "auto", "foreground"):
            problems.append(f"files.mode 非法：{self.files.mode}")
        if not self.allow.chats:
            problems.append("allow.chats 为空，任何会话都会被拒绝")
        if self.reply.quiet_hours and len(self.reply.quiet_hours) != 2:
            problems.append("reply.quiet_hours 需为 [开始小时, 结束小时]")
        if not os.access(self.project_dir, os.W_OK):
            problems.append(f"项目目录不可写：{self.project_dir}")
        return problems
