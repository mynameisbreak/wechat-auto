"""IAccessibleAction ABI: LinuxA11y/IAccessible2 api/AccessibleAction.idl."""
from ctypes import POINTER as P, c_long as LONG, HRESULT
from comtypes import BSTR, COMMETHOD, GUID, IUnknown, IServiceProvider, COMError

_INDEX = (['in'], LONG, 'index')
_TEXT = (['out','retval'], P(BSTR), 'text')


class IAccessibleAction(IUnknown):
    _iid_ = GUID('{B70D9F59-3B5A-4dba-AB9E-22012F607DF5}')
    _methods_ = [
        COMMETHOD([], HRESULT, 'count', (['out','retval'], P(LONG), 'n')),
        COMMETHOD([], HRESULT, 'execute', _INDEX),
        COMMETHOD([], HRESULT, 'description', _INDEX, _TEXT),
        COMMETHOD([], HRESULT, 'bindings', _INDEX, (['in'], LONG, 'limit'),
                  (['out'], P(P(BSTR)), 'keys'), (['out'], P(LONG), 'n')),
        COMMETHOD([], HRESULT, 'label', _INDEX, _TEXT),
        COMMETHOD([], HRESULT, 'localized', _INDEX, _TEXT),
    ]


def query(legacy):
    # A nonzero child ID represents a simple child. Never invoke its parent.
    if legacy.ChildId != 0:
        return None
    acc = legacy.GetIAccessible()
    if not acc:
        return None
    try:
        return acc.QueryInterface(IAccessibleAction)
    except COMError:
        provider = acc.QueryInterface(IServiceProvider)
        return provider.QueryService(GUID('{618736E0-3C3D-11CF-810C-00AA00389B71}'), IAccessibleAction)
