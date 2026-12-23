"""wechat_auto —— 微信 4.x 后台自动化（纯 UIA / SendMessage，零前台抢占）。

子包：
  ui/      UIA 控件定位与动作（会话、输入、发送、读消息、发文件、撤回）
  services/业务编排（发送、增量读取、自动回复、撤回策略）
  store.py SQLite 记录层
"""
__version__ = "0.1.0"
