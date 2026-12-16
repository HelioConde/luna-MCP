"""Bounded foreground-window mouse and text input for locally approved apps.

No arbitrary keyboard shortcuts, background-window control, clipboard, shell or
screen scraping. All real input is Win32-only and guarded at each action.
"""
import ctypes
import os


class InputError(ValueError):
    pass


def supported():
    return os.name == "nt"


def clean_exe(path):
    if not isinstance(path, str) or not path.lower().endswith(".exe"):
        raise InputError("Executavel invalido.")
    return os.path.normcase(os.path.normpath(path))


def _api():
    if not supported():
        raise InputError("Controle grafico requer Windows.")
    from ctypes import wintypes
    user = ctypes.WinDLL("user32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowThreadProcessId.restype = wintypes.DWORD
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.IsWindowVisible.restype = wintypes.BOOL
    user.IsIconic.argtypes = [wintypes.HWND]
    user.IsIconic.restype = wintypes.BOOL
    user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.GetClientRect.restype = wintypes.BOOL
    user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user.ClientToScreen.restype = wintypes.BOOL
    user.WindowFromPoint.argtypes = [wintypes.POINT]
    user.WindowFromPoint.restype = wintypes.HWND
    user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetAncestor.restype = wintypes.HWND
    user.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user.SetCursorPos.restype = wintypes.BOOL
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                  wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return user, kernel, wintypes


def foreground(expected):
    """Return foreground HWND + client rectangle for the exact approved executable."""
    user, kernel, wt = _api()
    hwnd = user.GetForegroundWindow()
    if not hwnd or not user.IsWindowVisible(hwnd) or user.IsIconic(hwnd):
        raise InputError("Janela de destino nao esta em primeiro plano.")
    pid = wt.DWORD()
    if not user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or not pid.value:
        raise InputError("Processo de destino indisponivel.")
    handle = kernel.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
    if not handle:
        raise InputError("Nao foi possivel validar o aplicativo.")
    try:
        n = wt.DWORD(32768)
        buf = ctypes.create_unicode_buffer(n.value)
        if not kernel.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(n)):
            raise InputError("Nao foi possivel identificar o aplicativo.")
        actual = buf.value
    finally:
        kernel.CloseHandle(handle)
    if clean_exe(actual) != clean_exe(expected):
        raise InputError("O aplicativo autorizado nao esta em primeiro plano.")
    rect = wt.RECT()
    if not user.GetClientRect(hwnd, ctypes.byref(rect)):
        raise InputError("Janela sem area de trabalho valida.")
    width = rect.right - rect.left
    height = rect.bottom - rect.top
    if width <= 0 or height <= 0:
        raise InputError("Janela sem area clicavel.")
    return user, wt, hwnd, width, height


def target_point(expected, x, y):
    user, wt, hwnd, width, height = foreground(expected)
    if type(x) is not int or type(y) is not int or not (0 <= x < width and 0 <= y < height):
        raise InputError("Coordenadas fora da area do aplicativo.")
    point = wt.POINT(x, y)
    if not user.ClientToScreen(hwnd, ctypes.byref(point)):
        raise InputError("Falha ao converter coordenadas.")
    # Reject covered windows and dialogs belonging to another top-level process.
    hit = user.WindowFromPoint(point)
    if not hit or user.GetAncestor(hit, 2) != hwnd:
        raise InputError("Clique bloqueado: outro aplicativo cobre o destino.")
    return user, point


def _send_input(kind, value):
    """Send exactly one pair of down/up events; no key combinations or repeats."""
    user, _, wt = _api()
    uptr = ctypes.c_size_t

    class Mouse(ctypes.Structure):
        _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                    ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", uptr)]

    class Key(ctypes.Structure):
        _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                    ("time", wt.DWORD), ("dwExtraInfo", uptr)]

    class Union(ctypes.Union):
        _fields_ = [("mi", Mouse), ("ki", Key)]

    class Input(ctypes.Structure):
        _fields_ = [("type", wt.DWORD), ("u", Union)]

    if kind == "click":
        events = (Input(0, Union(mi=Mouse(0, 0, 0, 0x0002, 0, 0))),
                  Input(0, Union(mi=Mouse(0, 0, 0, 0x0004, 0, 0))))
    elif kind == "char":
        ch = ord(value)
        events = (Input(1, Union(ki=Key(0, ch, 0x0004, 0, 0))),
                  Input(1, Union(ki=Key(0, ch, 0x0004 | 0x0002, 0, 0))))
    else:
        raise InputError("Comando de entrada invalido.")
    pair = (Input * 2)(*events)
    user.SendInput.argtypes = [wt.UINT, ctypes.POINTER(Input), ctypes.c_int]
    user.SendInput.restype = wt.UINT
    sent = user.SendInput(2, pair, ctypes.sizeof(Input))
    if sent != 2:
        # Best effort: do not leave a key or mouse button held after partial input.
        if sent == 1:
            release = (Input * 1)(events[1])
            user.SendInput(1, release, ctypes.sizeof(Input))
        raise InputError("O Windows recusou a entrada de controle.")


def execute(expected, action, *, x=None, y=None, text=None, guard=lambda: True):
    if not guard():
        raise InputError("Autorizacao grafica revogada.")
    if action in ("graphics_move", "graphics_click"):
        user, point = target_point(expected, x, y)
        if not guard():
            raise InputError("Autorizacao grafica revogada.")
        if not user.SetCursorPos(point.x, point.y):
            raise InputError("O Windows recusou o movimento.")
        if action == "graphics_click":
            target_point(expected, x, y)
            if not guard():
                raise InputError("Autorizacao grafica revogada.")
            _send_input("click", None)
        return {"ok": True, "action": action}
    if action == "graphics_type":
        if (not isinstance(text, str) or not 1 <= len(text) <= 80
                or not text.isprintable() or any(ord(ch) > 0xffff for ch in text)
                or text.isspace()):
            raise InputError("Texto invalido para digitacao simples.")
        for ch in text:
            if not guard():
                raise InputError("Autorizacao grafica revogada.")
            foreground(expected)
            _send_input("char", ch)
        return {"ok": True, "action": action, "characters": len(text)}
    raise InputError("Acao grafica nao permitida.")
