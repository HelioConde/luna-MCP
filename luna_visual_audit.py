"""Layout-only diagnostics of an explicitly selected dashboard widget tree.

The report contains fixed identifiers, relative dimensions and finding codes.
No screenshot, window title, widget text, device data, file, or network access.
"""
from itertools import combinations

CONTROL_LABELS = {
    "core": "Núcleo", "connection": "Conexão", "start": "Iniciar ponte",
    "stop": "Emergência", "config": "Configuração", "log": "Log",
    "capture": "Capturar PNG", "auto": "Atualização", "check": "Verificar agora",
    "review": "Melhorias", "workspace": "Acesso", "graphics": "Controle da tela",
    "offer": "Oferecer", "receive": "Receber", "cancel": "Cancelar",
    "audit_toggle": "Auditoria", "audit_view": "Relatório", "history": "Histórico",
}
FINDING_LABELS = {
    "not_visible": "controle não visível",
    "outside_viewport": "fora dos limites da janela",
    "smaller_than_requested": "menor que o tamanho solicitado",
    "possible_overlap": "possível sobreposição",
}
MAX_DIMENSION = 32768
# Treeview height/width requests are intentionally flexible.
CHECK_REQUEST = frozenset(CONTROL_LABELS) - {"history"}


def _ints(value, length):
    if (type(value) not in (tuple, list) or len(value) != length
            or any(type(v) is not int or abs(v) > MAX_DIMENSION for v in value)):
        raise ValueError("invalid geometry")
    return tuple(value)


def layout_report(viewport, measurements):
    """Analyze synthetic or measured geometry; reject arbitrary payloads."""
    width, height = _ints(viewport, 2)
    if width <= 1 or height <= 1 or type(measurements) is not dict:
        raise ValueError("viewport unavailable")
    if any(type(key) is not str or key not in CONTROL_LABELS for key in measurements):
        raise ValueError("unexpected control")
    controls, findings, visible = [], [], []
    for key in CONTROL_LABELS:
        sample = measurements.get(key)
        if sample is None:
            controls.append({"id": key, "bounds": None, "requested": None})
            findings.append({"code": "not_visible", "controls": [key]})
            continue
        if type(sample) is not dict or set(sample) != {"bounds", "requested"}:
            raise ValueError("unexpected measurement")
        x, y, w, h = _ints(sample["bounds"], 4)
        rw, rh = _ints(sample["requested"], 2)
        if min(w, h, rw, rh) < 1:
            raise ValueError("invalid size")
        controls.append({"id": key, "bounds": [x, y, w, h], "requested": [rw, rh]})
        visible.append((key, x, y, w, h))
        if x < 0 or y < 0 or x + w > width or y + h > height:
            findings.append({"code": "outside_viewport", "controls": [key]})
        if key in CHECK_REQUEST and (w < rw or h < rh):
            findings.append({"code": "smaller_than_requested", "controls": [key]})
    for (a, ax, ay, aw, ah), (b, bx, by, bw, bh) in combinations(visible, 2):
        if min(ax + aw, bx + bw) > max(ax, bx) and min(ay + ah, by + bh) > max(ay, by):
            findings.append({"code": "possible_overlap", "controls": [a, b]})
    return {
        "schema": "luna-layout-v1",
        "kind": "layout_geometry_only",
        "viewport": [width, height],
        "controls": controls,
        "findings": findings,
    }


def format_layout_findings(findings):
    """Readable, prioritized summary of existing geometry; no new measurements."""
    if type(findings) is not list:
        raise ValueError("invalid findings")
    prioritized, remaining = [], []
    seen = set()
    for finding in findings:
        if type(finding) is not dict or set(finding) != {"code", "controls"}:
            raise ValueError("invalid finding")
        code, ids = finding["code"], finding["controls"]
        if (type(code) is not str or code not in FINDING_LABELS
                or type(ids) is not list
                or len(ids) != (2 if code == "possible_overlap" else 1)
                or any(type(key) is not str or key not in CONTROL_LABELS for key in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("invalid finding details")
        # Preserve the original report; suppress repeated alerts only in the summary.
        key = (code, tuple(sorted(ids)))
        if key in seen:
            continue
        seen.add(key)
        label = " / ".join(CONTROL_LABELS[control] for control in ids)
        line = f"{label}: {FINDING_LABELS[code]}."
        if "stop" in ids:
            prioritized.append("Prioridade — " + line)
        else:
            remaining.append("Revisar — " + line)
    heading = "Alertas geométricos (indícios; não comprovam falhas de funcionamento)."
    if not prioritized and not remaining:
        return heading + "\nNenhum alerta geométrico detectado."
    return "\n".join([heading, *prioritized, *remaining])


def _measure_child(root, widget):
    """Use child-relative Tk geometry; never call winfo_rootx/y or read text."""
    x, y, current = 0, 0, widget
    # Validate complete ancestry before reporting any measurement.
    chain = []
    for _ in range(16):
        if current is root:
            break
        if current is None:
            raise ValueError("not a dashboard child")
        chain.append(current)
        current = current.master
    else:
        raise ValueError("dashboard ancestry too deep")
    if not chain or not widget.winfo_ismapped():
        return None
    for child in chain:
        x += child.winfo_x()
        y += child.winfo_y()
    return {"bounds": (x, y, widget.winfo_width(), widget.winfo_height()),
            "requested": (widget.winfo_reqwidth(), widget.winfo_reqheight())}


def audit_dashboard(root, widgets):
    """Read only allowlisted app-owned child widgets and return an in-memory report."""
    if type(widgets) is not dict or any(type(key) is not str or key not in CONTROL_LABELS for key in widgets):
        raise ValueError("unexpected control")
    if not root.winfo_ismapped():
        raise ValueError("dashboard unavailable")
    viewport = (root.winfo_width(), root.winfo_height())
    samples = {key: _measure_child(root, widget) for key, widget in widgets.items()}
    return layout_report(viewport, samples)
