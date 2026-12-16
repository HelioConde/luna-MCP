"""Bounded Win32 desktop input, enabled only by a separate temporary local grant.

Mouse coordinates are physical pixels in the virtual desktop (multi-monitor).
Keyboard supports printable Unicode and a small allowlist of individual keys.
No shell commands, hotkey chords, clipboard, screenshots or privilege escalation.
"""
import ctypes
import os


class InputError(ValueError):
    pass


KEYS = {
    "enter": 0x0D, "tab": 0x09, "escape": 0x1B, "backspace": 0x08,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "page_up": 0x21, "page_down": 0x22,
}


def supported():
    return os.name == "nt"


def _api():
    if not supported():
        raise InputError("Controle da tela requer Windows.")
    from ctypes import wintypes
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetSystemMetrics.argtypes = [ctypes.c_int]
    user.GetSystemMetrics.restype = ctypes.c_int
    user.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user.SetCursorPos.restype = wintypes.BOOL
    user.GetForegroundWindow.restype = wintypes.HWND
    return user, wintypes


def bounds():
    user, _ = _api()
    x = user.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
    y = user.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
    width = user.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
    height = user.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN
    if width <= 0 or height <= 0:
        raise InputError("Area de trabalho indisponivel.")
    return {"x": x, "y": y, "width": width, "height": height}


def target_point(x, y):
    desktop = bounds()
    if (type(x) is not int or type(y) is not int
            or not desktop["x"] <= x < desktop["x"] + desktop["width"]
            or not desktop["y"] <= y < desktop["y"] + desktop["height"]):
        raise InputError("Coordenadas fora da area de trabalho.")
    return (x, y)


def _send_input(kind, value):
    """Send one down/up pair and try to release on a partial send."""
    user, wt = _api()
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
    elif kind == "key":
        if value not in KEYS:
            raise InputError("Tecla nao permitida.")
        key = KEYS[value]
        events = (Input(1, Union(ki=Key(key, 0, 0, 0, 0))),
                  Input(1, Union(ki=Key(key, 0, 0x0002, 0, 0))))
    else:
        raise InputError("Comando de entrada invalido.")
    pair = (Input * 2)(*events)
    user.SendInput.argtypes = [wt.UINT, ctypes.POINTER(Input), ctypes.c_int]
    user.SendInput.restype = wt.UINT
    sent = user.SendInput(2, pair, ctypes.sizeof(Input))
    if sent != 2:
        if sent == 1:
            release = (Input * 1)(events[1])
            user.SendInput(1, release, ctypes.sizeof(Input))
        raise InputError("O Windows recusou a entrada de controle.")


def execute(action, *, x=None, y=None, text=None, key=None, guard=lambda: True):
    """Revalidate permission immediately before each individual input."""
    if not guard():
        raise InputError("Autorizacao grafica revogada.")
    if action in ("graphics_move", "graphics_click"):
        px, py = target_point(x, y)
        if not guard():
            raise InputError("Autorizacao grafica revogada.")
        user, _ = _api()
        if not user.SetCursorPos(px, py):
            raise InputError("O Windows recusou o movimento.")
        if action == "graphics_click":
            target_point(x, y)
            if not guard():
                raise InputError("Autorizacao grafica revogada.")
            _send_input("click", None)
        return {"ok": True, "action": action}
    if action == "graphics_type":
        if (not isinstance(text, str) or not 1 <= len(text) <= 80
                or not text.isprintable() or not all(ord(ch) <= 0xFFFF for ch in text)
                or text.isspace()):
            raise InputError("Texto invalido para digitacao simples.")
        for ch in text:
            if not guard():
                raise InputError("Autorizacao grafica revogada.")
            user, _ = _api()
            if not user.GetForegroundWindow():
                raise InputError("Nenhuma janela em primeiro plano para digitacao.")
            _send_input("char", ch)
        return {"ok": True, "action": action, "characters": len(text)}
    if action == "graphics_key":
        if key not in KEYS:
            raise InputError("Tecla nao permitida.")
        user, _ = _api()
        if not user.GetForegroundWindow() or not guard():
            raise InputError("Autorizacao revogada ou janela indisponivel.")
        _send_input("key", key)
        return {"ok": True, "action": action, "key": key}
    raise InputError("Acao grafica nao permitida.")
