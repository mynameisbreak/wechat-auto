"""异常定义：所有对外错误都带中文提示和可操作建议。"""
from __future__ import annotations


class WeChatError(RuntimeError):
    """本项目所有错误的基类。"""


class NotAttachedError(WeChatError):
    """未找到微信主窗口 / 未登录。"""


class ConfigError(WeChatError):
    """配置文件不合法。"""


class ChatNotFoundError(WeChatError):
    def __init__(self, name: str, candidates: list[str] | None = None):
        hint = ""
        if candidates:
            close = [c for c in candidates if name and name in c][:5]
            hint = f"；相近会话：{close}" if close else f"；共有 {len(candidates)} 个会话"
        super().__init__(f"会话未找到：{name!r}{hint}。会话名必须精确匹配，避免误发。")


class AmbiguousChatError(WeChatError):
    pass


class GuardBlockedError(WeChatError):
    """用户正在使用微信前台，按保护策略暂停自动化动作。"""


class SendError(WeChatError):
    pass


class VerifyError(WeChatError):
    pass


class DialogError(WeChatError):
    pass


class RecallError(WeChatError):
    pass


class RecallWindowExpired(RecallError):
    def __init__(self, age_s: float, limit_s: float):
        super().__init__(
            f"超出撤回窗口：消息已发出 {age_s:.0f}s，微信上限约 {limit_s:.0f}s。"
        )
