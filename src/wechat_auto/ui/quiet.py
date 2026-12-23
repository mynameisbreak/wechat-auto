"""仅操作当前已渲染会话；不点击、不切窗口、不自动重试。"""
from .. import win32 as w
from ..diff import classify_item
from ..errors import GuardBlockedError, VerifyError
from . import controls as C


def guard(ui, chat):
    fg = w.foreground_hwnd()
    if not fg or w.window_pid(fg) == ui.pid or ui.current_chat() != chat:
        raise GuardBlockedError('微信正在使用或当前会话不匹配，未切换会话。')
    if any(x['cls'].endswith(('QWindowToolSaveBits', '#32770')) for x in ui.top_windows()):
        raise GuardBlockedError('微信已有菜单或对话框。')
    return fg


def pattern(node, method):
    try:
        getter = getattr(node, method, None)
        if getter:
            return getter()
        ids = {'GetInvokePattern': 10000, 'GetValuePattern': 10002, 'GetLegacyIAccessiblePattern': 10018}
        return node.GetPattern(ids[method])
    except Exception:
        return None


def ia2_actions(row, obj):
    def names():
        count = obj.count()
        if not 0 <= count <= 64:
            raise GuardBlockedError('辅助动作数量异常。')
        return [(obj.label(i), obj.localized(i)) for i in range(count)]

    original = names()
    raw, rect = C.ctrl_name(row), C.ctrl_rect(row)
    for i, (label, localized) in enumerate(original):
        if localized != '撤回' or label not in ('recall', '撤回', 'Recall'):
            continue
        def invoke(index=i):
            if names() != original or (row.Name, C.ctrl_rect(row)) != (raw, rect):
                raise GuardBlockedError('气泡或辅助动作已变化。')
            obj.execute(index)
        yield 'ia2', invoke


def actions(row, report=None):
    direct = list(primary_actions(row))
    if direct:
        yield from direct
        return
    legacy = pattern(row, 'GetLegacyIAccessiblePattern')
    if legacy is None or not hasattr(legacy, 'GetIAccessible'):
        return
    try:
        from .ia2 import query
        obj = query(legacy)
        if obj:
            options = list(ia2_actions(row, obj))
            if report is not None:
                report['ia2_rows'] += 1
            yield from options
    except Exception as exc:
        if report is not None:
            report['ia2_errors'] += 1
            report['ia2_last_error'] = type(exc).__name__


def primary_actions(row):
    for control, depth in [(row, 0), *C.descendants(row, 6, cap=128)]:
        button = C.ctrl_type(control) == 'ButtonControl' and C.ctrl_name(control).strip() == '撤回'
        if not button and depth:
            continue
        if button:
            inv = pattern(control, 'GetInvokePattern')
            if inv is not None:
                yield 'invoke', inv.Invoke
                continue
        legacy = pattern(control, 'GetLegacyIAccessiblePattern')
        if legacy is not None and legacy.DefaultAction == '撤回':
            yield 'legacy', legacy.DoDefaultAction


def probe(ui):
    fg = w.foreground_hwnd()
    report = dict(visible=w.is_visible(ui.hwnd), minimized=w.is_minimized(ui.hwnd),
                  message_list=False, rows=0, recall_invoke=0, recall_legacy=0, send_invoke=False,
                  ia2_rows=0, ia2_errors=0, recall_ia2=0)
    from ..errors import NotAttachedError
    try:
        rows = C.children(ui.messages_ctrl())
    except NotAttachedError:
        rows = []
        report['reason'] = ('窗口隐藏或最小化' if not report['visible'] or report['minimized'] else '当前页面未暴露消息列表')
    else:
        report.update(message_list=True, rows=len(rows))
    for row in rows:
        for kind, _ in actions(row, report):
            report['recall_' + kind] += 1
    btn = ui.send_button()
    report['send_invoke'] = C.ctrl_type(btn) == 'ButtonControl' and pattern(btn, 'GetInvokePattern') is not None
    report['same_foreground_at_end'] = fg == w.foreground_hwnd()
    return report


def perform(action):
    try:
        action()
    except Exception as exc:
        raise VerifyError('UIA 动作结果未知，请先核对记录；未重试。') from exc


def recall(ui, chat, text, verified):
    if not text or not text.strip():
        raise GuardBlockedError('静默撤回要求 --text 指定完整文字或文件名。')
    fg = guard(ui, chat)
    before = ui.read_items()
    targets = [m for m in before if m.kind in ('text', 'file') and m.text == text]
    if len(targets) != 1 or targets[0].direction is False:
        raise GuardBlockedError('没有唯一的可撤回消息。')
    target = targets[0]
    rows = [r for r in C.children(ui.messages_ctrl()) if C.ctrl_name(r) == target.raw
            and classify_item(C.ctrl_class(r), target.raw) == target.kind and C.ctrl_rect(r) == target.rect]
    options = list(actions(rows[0])) if len(rows) == 1 else []
    if len(options) != 1:
        raise GuardBlockedError('没有唯一的直接撤回动作，未打开右键菜单。')
    kind, action = options[0]
    latest = [m for m in ui.read_items() if m.kind in ('text', 'file') and m.text == text]
    if len(latest) != 1 or latest[0].raw != target.raw or latest[0].rect != target.rect or guard(ui, chat) != fg:
        raise GuardBlockedError('消息或前台已变化，停止撤回。')
    perform(action)
    if not C.wait_for(lambda: ui.current_chat() == chat and verified(before, ui.read_items(), target), timeout_ms=3000):
        raise VerifyError('未确认撤回；未点击确认框或重试。')
    return kind


def send(ui, chat, text, timeout):
    fg = guard(ui, chat)
    vp = pattern(ui.input_ctrl(), 'GetValuePattern')
    btn = ui.send_button()
    inv = pattern(btn, 'GetInvokePattern') if C.ctrl_type(btn) == 'ButtonControl' else None
    if inv is None or vp is None or vp.Value != '':
        raise GuardBlockedError('已有草稿或缺少直接发送接口。')
    def count():
        return sum(m.kind == 'text' and m.text == text for m in ui.read_items())
    old = count()
    if guard(ui, chat) != fg or vp.Value != '':
        raise GuardBlockedError('前台或草稿已变化。')
    perform(lambda: vp.SetValue(text))
    if guard(ui, chat) != fg or vp.Value != text:
        raise VerifyError('前台或输入已变化，保留草稿，未发送。')
    perform(inv.Invoke)
    if not C.wait_for(lambda: ui.current_chat() == chat and vp.Value == '' and count() > old, timeout_ms=timeout):
        raise VerifyError('未确认新增文字气泡，未重发。')
