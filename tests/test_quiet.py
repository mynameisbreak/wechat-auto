from types import SimpleNamespace as N
from unittest.mock import Mock
import pytest
from wechat_auto.ui import quiet as q
from wechat_auto.ui.recall import Recaller
from wechat_auto.models import Message
from wechat_auto.config import Config
from wechat_auto.errors import WeChatError
from wechat_auto import win32 as w

CHAT='文件传输助手'

def node(name='', typ='ListItemControl', children=()):
    return N(Name=name, ControlTypeName=typ, ClassName='mmui::ChatTextItemView',
             GetChildren=lambda: children, GetInvokePattern=Mock(return_value=None),
             GetLegacyIAccessiblePattern=Mock(return_value=None))

@pytest.fixture
def ui(monkeypatch):
    u=Mock(hwnd=11,pid=12,dry_run=False)
    u.current_chat.return_value=CHAT
    u.top_windows.return_value=[]
    for key,val in [('foreground_hwnd',22),('window_pid',33),('is_minimized',False),('is_visible',True)]:
        monkeypatch.setattr(w,key,lambda *a,v=val:v)
    monkeypatch.setattr(w,'bg_click',lambda *a,**k:pytest.fail('click'))
    return u

@pytest.mark.parametrize('mode',['invoke','legacy','generic','duplicate','changed'])
def test_direct(ui,tmp_path,mode):
    cfg=Config(tmp_path);cfg.behavior.quiet_ui=True
    chat='普通聊天'; cfg.allow.chats.append(chat); ui.current_chat.return_value=chat
    btn=node('撤回','ButtonControl'); row=node('demo',children=[btn]); action=Mock()
    if mode=='legacy': row.GetLegacyIAccessiblePattern.return_value=N(DefaultAction='撤回',DoDefaultAction=action)
    elif mode=='generic': row.GetInvokePattern.return_value=N(Invoke=action)
    else: btn.GetInvokePattern.return_value=N(Invoke=action)
    ui.messages_ctrl.return_value=node(children=[row])
    items=[Message(kind='text',text='demo',raw='demo')]*(2 if mode=='duplicate' else 1)
    ui.read_items.side_effect=[items,items,[Message(kind='system',text='你撤回了一条消息')]]
    if mode=='changed': ui.current_chat.side_effect=[chat,'other']
    rec=Recaller(ui,cfg)
    if mode in ('generic','duplicate','changed'):
        with pytest.raises(WeChatError):rec.recall(chat,text='demo',force=True)
        action.assert_not_called()
    else:
        assert rec.recall(chat,text='demo').ok
        action.assert_called_once()
    ui.ensure_ready.assert_not_called();ui.keep_focus.assert_not_called()


@pytest.mark.parametrize('mode', ['ok','changed','duplicate','wrong','menu'])
def test_ia2(mode):
    row=node('demo'); obj=Mock(); obj.names=['双击','撤回']; obj.count.side_effect=lambda:len(obj.names)
    obj.localized.side_effect=lambda i:obj.names[i];obj.label.side_effect=lambda i:['open','recall'][i]
    if mode=='duplicate':obj.names[0]='撤回';obj.label.side_effect=lambda i:'recall'
    if mode=='menu':obj.names[1]='显示菜单';obj.label.side_effect=lambda i:'showMenu'
    if mode=='wrong':obj.names[1]='删除'
    options=list(q.ia2_actions(row,obj))
    obj.execute.assert_not_called()
    if mode in ('wrong','menu'):
        assert not options
    elif mode=='duplicate':assert len(options)==2
    elif mode=='changed':
        obj.names.reverse()
        with pytest.raises(WeChatError):options[0][1]()
        obj.execute.assert_not_called()
    else:
        options[0][1]();obj.execute.assert_called_once_with(1)


def test_draft(ui):
    vp=ui.input_ctrl.return_value.GetValuePattern.return_value;vp.Value='draft'
    with pytest.raises(WeChatError):q.send(ui,CHAT,'demo',100)
    vp.SetValue.assert_not_called()


def test_send(ui):
    vp=ui.input_ctrl.return_value.GetValuePattern.return_value
    vp.Value=''
    vp.SetValue.side_effect=lambda text:setattr(vp,'Value',text)
    btn=ui.send_button.return_value
    btn.ControlTypeName='ButtonControl'
    inv=btn.GetInvokePattern.return_value
    inv.Invoke.side_effect=lambda:setattr(vp,'Value','')
    ui.read_items.side_effect=[[],[Message(kind='text',text='demo')]]
    q.send(ui,CHAT,'demo',100)
    inv.Invoke.assert_called_once()


def test_foreground(ui,monkeypatch):
    monkeypatch.setattr(w,'window_pid',lambda h:ui.pid)
    with pytest.raises(WeChatError):q.send(ui,CHAT,'demo',100)
    ui.input_ctrl.assert_not_called()


def test_no_dialog(ui,tmp_path):
    from wechat_auto.ui.files import FileSender
    cfg=Config(tmp_path);cfg.behavior.quiet_ui=True
    with pytest.raises(WeChatError,match='静默模式'):
        FileSender(ui,cfg).send(CHAT,[__file__],force=True)
    ui.ensure_chat.assert_not_called()


def _fake_win32(monkeypatch,visible=False):
    calls=[]
    for name in ('show_no_activate','send_to_bottom','maximize_window','restore_window','move_offscreen','hide_window'):
        monkeypatch.setattr(w,name,lambda h,n=name:calls.append((n,h)) or True)
    monkeypatch.setattr(w,'move_to',lambda h,x,y:calls.append(('move_to',h,x,y)) or True)
    monkeypatch.setattr(w,'is_visible',lambda h:visible)
    monkeypatch.setattr(w,'window_rect',lambda h:(-13,64,2893,1717))
    return calls


def test_show_window_no_activate(monkeypatch,tmp_path):
    from wechat_auto.ui.client import WeChatUI
    cfg=Config(tmp_path);cfg.behavior.no_activate=True;cfg.behavior.offscreen=True
    calls=_fake_win32(monkeypatch)
    ui=N(cfg=cfg,_hwnd=7,_parked=None,_was_hidden=False)
    WeChatUI.show_window(ui)
    assert calls==[('show_no_activate',7),('move_offscreen',7)]
    assert ui._parked==(-13,64) and ui._was_hidden is True


def test_show_window_legacy_maximize(monkeypatch,tmp_path):
    from wechat_auto.ui.client import WeChatUI
    cfg=Config(tmp_path);cfg.behavior.no_activate=False
    calls=_fake_win32(monkeypatch)
    WeChatUI.show_window(N(cfg=cfg,_hwnd=7))
    assert calls==[('maximize_window',7)]


def test_keep_focus_pushes_down(monkeypatch,tmp_path):
    from wechat_auto.ui.client import WeChatUI
    cfg=Config(tmp_path);cfg.behavior.no_activate=True
    calls=[]
    monkeypatch.setattr(w,'foreground_hwnd',lambda:99)
    monkeypatch.setattr(w,'is_visible',lambda h:True)
    monkeypatch.setattr(w,'send_to_bottom',lambda h:calls.append(('bottom',h)) or True)
    monkeypatch.setattr(w,'restore_foreground',lambda h:True)
    ui=N(cfg=cfg,hwnd=7,_hwnd=7,log=Mock(),pid=12,main=Mock())
    with WeChatUI.keep_focus(ui):
        pass
    assert calls==[('bottom',7)]
