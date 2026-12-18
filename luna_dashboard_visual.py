"""Pure presentation of the existing bridge status; no new inputs or timers."""
from math import cos, sin, tau

CORE_BACKGROUND = "#0c1c29"
_ORBIT = "#2a455a"
_MUTED = "#94afc3"
_CYAN = "#63e3f3"
_AMBER = "#f3bc73"
_RED = "#ff8390"
_SEGMENTS = 12


def core_appearance(status, phase=0):
    """Return the accent, orbit highlight and next phase from visible status.

    The sole moving highlight represents a freshly reported GitHub connection,
    not a microphone, remote MCP session, task, or response. Unknown states
    stay neutral and still.
    """
    prefix = status.partition(" | ")[0] if isinstance(status, str) else ""
    if prefix == "ONLINE (GitHub)":
        index = phase % _SEGMENTS
        return _CYAN, index, (index + 1) % _SEGMENTS
    if prefix in ("PARADA ATIVA", "FALHA NA FILA GITHUB"):
        return _RED, None, 0
    if prefix in ("INICIANDO", "AGUARDANDO GITHUB", "PONTE FINALIZANDO"):
        return _AMBER, None, 0
    return _MUTED, None, 0


def draw_connection_core(canvas, status, phase=0):
    """Draw a compact geometric nucleus on an existing 112 px canvas."""
    accent, highlight, next_phase = core_appearance(status, phase)
    canvas.delete("core")
    canvas.create_oval(5, 5, 107, 107, outline=_ORBIT, width=1, tags="core")
    canvas.create_oval(16, 16, 96, 96, outline=accent, width=2, tags="core")
    canvas.create_oval(23, 23, 89, 89, outline=_ORBIT, width=1, tags="core")
    for index in range(_SEGMENTS):
        angle = tau * index / _SEGMENTS
        x = 56 + 46 * cos(angle)
        y = 56 + 46 * sin(angle)
        radius = 3 if index == highlight else 1.5
        canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                           fill=accent if index == highlight else _ORBIT,
                           outline="", tags="core")
    # Original hexagonal emblem, not a progress or audio meter.
    canvas.create_polygon(56, 31, 78, 43, 78, 69, 56, 81, 34, 69, 34, 43,
                          fill="#132d3d", outline=accent, width=2, tags="core")
    canvas.create_oval(49, 49, 63, 63, fill=accent, outline="", tags="core")
    return accent, next_phase
