from types import SimpleNamespace as Node
from unittest.mock import Mock
from contextlib import nullcontext
import json
import pytest
from wechat_auto import win32
from wechat_auto.config import Config, ReplyRule
from wechat_auto.models import Message, SendResult
from wechat_auto.services import Service
from wechat_auto.errors import DialogError, VerifyError, RecallError
from wechat_auto.cli import main

CHAT = '文件传输助手'

@pytest.fixture
def svc(tmp_path, monkeypatch):
    s = Service(Config(tmp_path))
    s.cfg.files.verify_timeout_ms = 30
    s._ui = Mock(dry_run=False, hwnd=11)
    s.ui.current_chat.return_value = CHAT
    s.ui.input_value.return_value = ''
    s.ui.top_windows.return_value = []
    s.ui.keep_focus.side_effect = nullcontext
    monkeypatch.setattr(win32, 'foreground_hwnd', lambda: 22)
    monkeypatch.setattr(win32, 'cursor_pos', lambda: (1, 2))
    yield s
    s.close()

@pytest.mark.parametrize('cmd', ['send-text', 'send-file', 'recall'])
def test_preview_without_desktop(tmp_path, cmd, monkeypatch):
    s = Service(Config(tmp_path), dry_run=True)
    assert s.ui.dry_run
    monkeypatch.setattr(s.ui, 'attach', lambda *a, **kw: pytest.fail('desktop'))
    monkeypatch.setattr(s.ui, 'ensure_ready', lambda: pytest.fail('desktop'))
    if cmd == 'send-text': result = s.send_text(CHAT, 'preview')
    elif cmd == 'send-file': result = s.send_file(CHAT, [__file__])
    else: result = s.recall(CHAT, text='preview')
    assert result.method == 'dry-run' and not s.cfg.db_path.exists()


def test_no_blind_retry(svc, monkeypatch):
    uploads = []
    monkeypatch.setattr(svc.sender, '_upload', lambda files, methods: uploads.append(files) or 1)
    svc.ui.read_items.return_value = []
    with pytest.raises(VerifyError): svc.send_file(CHAT, [__file__])
    assert len(uploads) == 1


def test_old_bubble_is_not_success(svc, monkeypatch):
    monkeypatch.setattr(svc.sender, '_upload', lambda *a: 1)
    svc.ui.read_items.return_value = [Message(kind='file', raw='文件\ntest_actions.py\n10KB')]
    with pytest.raises(VerifyError): svc.send_file(CHAT, [__file__])


def test_new_bubble(svc, monkeypatch):
    monkeypatch.setattr(svc.sender, '_upload', lambda *a: 1)
    svc.ui.read_items.side_effect = [[], [Message(kind='file', raw='文件\ntest_actions.py\n10KB')]]
    assert svc.send_file(CHAT, [__file__]).ok


def test_filename_not_search(svc):
    search = Node(ControlTypeName='EditControl', Name='搜索', GetChildren=lambda: [])
    assert svc.sender._filename_edit(Node(GetChildren=lambda: [search])) is None


def test_truncated_multi_path(svc, monkeypatch):
    edit = Node(NativeWindowHandle=33, ControlTypeName='EditControl', Name='文件名', GetChildren=lambda: [])
    monkeypatch.setattr(svc.sender, '_dialog_ctrl', lambda h: Node(GetChildren=lambda: [edit]))
    monkeypatch.setattr(win32, 'set_window_text', lambda *a: True)
    monkeypatch.setattr(win32, 'get_window_text', lambda h: '"a.txt"')
    with pytest.raises(DialogError): svc.sender._fill_path(22, '"a.txt" "b.txt"')


def test_async_open_once(svc, monkeypatch):
    posted = []
    monkeypatch.setattr(win32, 'user32', Node(PostMessageW=lambda *args: posted.append(args) or True))
    monkeypatch.setattr(win32, 'send_message', lambda *a: pytest.fail('blocking'))
    monkeypatch.setattr(svc.sender, '_dialog_ctrl', lambda h: Node(GetChildren=lambda: []))
    monkeypatch.setattr(win32, 'is_window', lambda h: False)
    assert svc.sender._confirm_open(22)
    assert posted == [(22, win32.WM_COMMAND, 1, 0)]


def test_incoming_not_recalled(svc):
    with pytest.raises(RecallError): svc.recaller._pick([Message(kind='text', direction=False)], None, None)


def test_menu_and_verification(svc, monkeypatch):
    rect = Node(left=0, right=100, top=0, bottom=20)
    def node(name, cls, *kids):
        return Node(Name=name, ClassName=cls, BoundingRectangle=rect, GetChildren=lambda: kids)
    entry = node('撤回', 'Text')
    svc.ui.main = node('', 'root', node('', 'mmui::XMenu', entry), node('撤回', 'ChatTextItemView'))
    r = svc.recaller
    assert r._menu_items() == [entry]
    target = Message(kind='text', text='test', rect=(0, 0, 900, 50))
    mark = Message(kind='system', text='你撤回了一条消息')
    assert not r._verified([mark, target], [mark, target, Message()], target)
    assert not r._verified([target], [Message(kind='text', text=mark.text)], target)
    assert r._verified([mark, target], [mark, mark], target)
    assert any(790 <= x <= 825 for x, y in r._right_click_candidates(target.rect))


def test_reply_and_echo(svc):
    svc.cfg.reply.rules = [ReplyRule(id='test', match='always', reply='ok')]
    svc.ui.read_items.side_effect = [[Message(kind='text', text=t, direction=False)] for t in ('ping', 'ok')]
    svc.ui.send_text.return_value = SendResult(True, CHAT, 'text', 'ok')
    assert svc.reply_once(CHAT).as_dict()['send']['ok']
    assert svc.reply_once(CHAT).skipped and svc.store.replies_today(CHAT) == 1


def test_cli_export_stats(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    s = Service(Config(tmp_path))
    s.store.add_messages([Message(chat=CHAT, kind='text', text='demo', fp='demo')])
    s.close()
    assert main(['export', '--chat', CHAT]) == 0
    path = next(tmp_path.glob('data/export/*.json'))
    assert json.loads(path.read_text(encoding='utf8'))[0]['text'] == 'demo'
    capsys.readouterr()
    assert main(['stats']) == 0
    assert json.loads(capsys.readouterr().out)['messages'] == 1


def test_restore_hidden(monkeypatch):
    calls = []
    monkeypatch.setattr(win32, 'user32', Node(ShowWindow=lambda h, mode: calls.append(mode) or 0))
    win32.maximize_window(42)
    assert calls == [3]


def test_contacts_ignore_empty_rows(svc, monkeypatch):
    cells = [Node(Name=n, ClassName='mmui::ContactCell', GetChildren=lambda: []) for n in ('', 'demo')]
    monkeypatch.setattr(svc.roster, 'open_contacts', lambda: True)
    monkeypatch.setattr(svc.roster, '_contact_list', lambda: Node(GetChildren=lambda: cells))
    assert [c.name for c in svc.contacts().contacts] == ['demo']


@pytest.mark.parametrize('state, pending', [('10 KB', False), ('50%', True), ('发送失败', True)])
def test_file_state(state, pending):
    msg = Message(kind='file', raw=f'文件\n进度表.xlsx\n{state}')
    assert msg.upload_pending is pending


@pytest.mark.parametrize('mode', ['normal', 'isolated', 'missing', 'foreign'])
def test_recall_flow(svc, monkeypatch, mode):
    from wechat_auto import background as bg
    from wechat_auto.errors import GuardBlockedError, RecallError
    svc.cfg.allow.chats.append('普通聊天')
    monkeypatch.setattr(bg, 'active', mode != 'normal')
    monkeypatch.setattr(bg, 'desktops', lambda: (bg.NAME, 'Default'))
    monkeypatch.setattr(bg, 'local_windows', lambda: {11} if mode == 'foreign' else {11, 77})
    clicks = []
    target = Message(kind='text', text='demo', rect=(0, 0, 600, 50))
    entry = Node(Name='撤回', BoundingRectangle=Node(left=10, right=50, top=40, bottom=80))
    svc.ui.top_windows.return_value = [dict(hwnd=77, cls='Qt51514QWindowToolSaveBits', visible=True, rect=(0,0,100,100))]
    monkeypatch.setattr(win32, 'bg_click', lambda h, x, y, **kw: clicks.append((h, x, y)))
    monkeypatch.setattr(svc.recaller, '_menu_items', lambda: [entry] if clicks else [])
    svc.ui.read_items.side_effect = [[target], [target], [Message(kind='system', text='你撤回了一条消息')]]
    svc.ui.current_chat.return_value = '普通聊天'
    if mode in ('missing', 'foreign'):
        if mode == 'missing':
            svc.ui.top_windows.return_value = []
        with pytest.raises(RecallError if mode == 'missing' else GuardBlockedError):
            svc.recall('普通聊天', text='demo', force=True)
        assert len(clicks) == 1
        return
    assert svc.recall('普通聊天', text='demo').ok
    assert len(clicks) == 2 and clicks[-1] == (77, 30, 60)


def test_recall_rejects_file_transfer_assistant(svc):
    with pytest.raises(RecallError, match='没有撤回功能'):
        svc.recall(CHAT, text='demo')


def test_text_guard_before_edit(tmp_path, monkeypatch):
    from wechat_auto.errors import GuardBlockedError
    ui = Service(Config(tmp_path)).ui
    ui._hwnd = 42
    monkeypatch.setattr(ui, 'attach', lambda: None)
    monkeypatch.setattr(win32, 'foreground_hwnd', lambda: 42)
    monkeypatch.setattr(win32, 'cursor_pos', lambda: (0, 0))
    monkeypatch.setattr(ui, 'current_chat', lambda: CHAT)
    monkeypatch.setattr(ui, 'set_input', lambda text: pytest.fail('edited'))
    with pytest.raises(GuardBlockedError): ui.send_text(CHAT, 'test')


def test_wechat4_live_contact_structure(svc, monkeypatch):
    cell = Node(Name='demo', ClassName='mmui::ContactsCellItemView', GetChildren=lambda: [])
    table = Node(AutomationId='primary_table_.contact_list', GetChildren=lambda: [cell])
    svc.ui.main = Node(GetChildren=lambda: [table])
    monkeypatch.setattr(svc.roster, 'open_contacts', lambda: True)
    assert [c.name for c in svc.contacts().contacts] == ['demo']


def test_live_recall_marker():
    from wechat_auto.diff import classify_item
    assert classify_item('mmui::ChatSystemInfoItemView', '你撤回了一条消息  重新编辑') == 'system'


def test_attachment_draft(svc, monkeypatch):
    monkeypatch.setattr(svc.sender, '_upload', lambda *a: 1)
    svc.ui.input_value.side_effect = ['', '\ufffc', '\ufffc']
    svc.ui.read_items.side_effect = [[], [Message(kind='file', raw='文件\ntest_actions.py\n61B')]]
    svc.send_file(CHAT, [__file__])
    assert svc.ui.click_send.call_count == 1


def test_preserve_draft(svc, monkeypatch):
    svc.ui.input_value.return_value = 'draft'
    monkeypatch.setattr(svc.sender, '_upload', lambda *a: pytest.fail('overwrite'))
    with pytest.raises(DialogError): svc.send_file(CHAT, [__file__], verify=False)
