"""微信 4.x（mmui/Qt）控件标识集中表。

所有类名、自动化 ID、按钮名都只在这里出现一次；微信升级导致漂移时只改本文件，
并用 `wechat_auto doctor` 打印实机快照做比对。
"""

# --- 窗口层 ---
MAIN_WINDOW_CLASS = "mmui::MainWindow"          # UIA provider 报的类名
TOP_LEVEL_HWND_CLASS = "Qt51514QWindowIcon"     # Win32 真实顶层类名（SendMessage 目标）
MAIN_WINDOW_TOP_CLASSES = ("Qt51514QWindowIcon", "mmui::MainWindow")
DIALOG_HWND_CLASSES = ("Qt51514QWindowIcon", "#32770", "mmui::XDialog")

# --- 会话列表 ---
SESSION_LIST_AID = "session_list"
SESSION_CELL_CLASS = "mmui::ChatSessionCell"
SESSION_CELL_AID_PREFIX = "session_item_"
STICKY_FOLD_BUTTON_CLASS = "mmui::ChatStickyFoldButton"   # 「折叠的置顶聊天」
SEARCH_FIELD_CLASS = "mmui::XSearchField"        # 会话列表上方的搜索框容器
SEARCH_EDIT_CLASS = "mmui::XValidatorTextEdit"   # 搜索输入框本体（ValuePattern 可写，不需要焦点）
SESSION_TAB_NAME = "微信"
CONTACTS_TAB_NAME = "通讯录"
MAIN_TAB_ITEM_CLASS = "mmui::XTabBarItem"       # 左侧导航按钮（微信/通讯录/收藏/发现）

# --- 聊天页 ---
CHAT_PAGE_AID = "chat_message_page"
TITLE_AID_SUFFIX = "current_chat_name_label"
TITLE_BAR_GROUP_CLASS = "mmui::ChatTitleBarChatRoomView"
TITLE_BAR_PRIVATE_CLASS = "mmui::ChatTitleBarChatSingleView"
MESSAGE_LIST_AID = "chat_message_list"
ITEM_TEXT_CLASS = "mmui::ChatTextItemView"
ITEM_BUBBLE_CLASS = "mmui::ChatBubbleItemView"   # 文件/图片/链接气泡
ITEM_TIME_CLASS = "mmui::ChatItemView"           # 时间戳、系统提示

# --- 输入区 ---
INPUT_CLASS = "mmui::ChatInputField"
INPUT_AID = "chat_input_field"
SEND_BUTTON_NAME = "发送"
FILE_BUTTON_NAME = "发送文件"

# --- 撤回 ---
RECALL_MENU_LABELS = ("撤回", "撤销")
RECALL_CONFIRM_LABELS = ("撤回", "确定", "确认")
TEXT_RECALLED_MARK = "你撤回了一条消息"
# 实测：右键菜单不是新顶层窗口，而是主窗口子树里的这些类
MENU_CLASSES = ("mmui::XMenu", "mmui::XMenuView", "mmui::XMenuCell")

# --- 通讯录 / 群成员 ---
CONTACT_LIST_CLASSES = ("mmui::ContactList", "mmui::XTableView")
CONTACT_ITEM_AIDS = ("contact_list", "friend_list")
GROUP_TITLE_CLASSES = ("mmui::ChatTitleBarChatRoomView",)
MEMBER_PANEL_HINTS = ("群成员", "聊天成员")

# --- 通讯录 / 群成员（Roster 用；猜错时由 `roster --raw` 兜底）---
CONTACT_LIST_AID = "contact_list"
CONTACT_LIST_CLASS = "mmui::ContactList"
CONTACT_CELL_CLASSES = (
    "mmui::ContactsCellItemView",
    "mmui::ContactListCell",
    "mmui::ContactCell",
    "mmui::XTableCell",
    "mmui::ContactRowView",
)
CONTACT_PINNED_NAMES = ("服务通知", "服务号", "订阅号消息", "折叠的群聊")
GROUP_INFO_BUTTON_NAMES = ("聊天信息", "群聊信息", "···", "...")
GROUP_MEMBER_PANEL_AID = "chat_member_page"
GROUP_MEMBER_CELL_CLASSES = ("mmui::ChatMemberCell", "mmui::MemberCell", "mmui::ContactRowView")

# --- 文件对话框（微信 4.x 弹的是原生 Win32 公共对话框 #32770）---
DIALOG_TITLE_HINTS = ("选择文件", "打开", "发送文件")
DIALOG_EDIT_AID = "1148"                 # 文件名 ComboBox/Edit 的控件 ID
DIALOG_EDIT_NAME_PREFIX = "文件名"
DIALOG_BUTTON_AID_OPEN = "1"             # 打开(&O)
DIALOG_BUTTON_AID_CANCEL = "2"           # 取消
IDOK = 1
IDCANCEL = 2
FILENAME_EDIT_NAMES = ("文件名", "File name", "名称")
OPEN_BUTTON_NAMES = ("打开", "Open", "发送", "确定")
CANCEL_BUTTON_NAMES = ("取消", "Cancel")
