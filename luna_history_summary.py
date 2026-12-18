"""Pure presentation of existing audit rows; no database or task execution.

The queue records milestones, not action success. This view must never infer
current execution, final result, authorization or task cancellation from them.
"""
from dataclasses import dataclass


MAX_RECENT_ROWS = 200  # Existing upper bound in luna_history.recent().
_LABELS = {
    "claimed": "Reservada pela ponte",
    "handled": "Tratada (resultado não verificado)",
    "reported": "Resposta reportada (êxito não verificado)",
}


def stage_label(stage):
    """Translate only known milestones, never echo arbitrary stage text."""
    if type(stage) is not str:
        return "Etapa desconhecida"
    return _LABELS.get(stage, "Etapa desconhecida")


@dataclass(frozen=True)
class RecentSummary:
    claimed: int
    handled: int
    reported: int
    unknown: int

    @property
    def total(self):
        return self.claimed + self.handled + self.reported + self.unknown

    def format_pt_br(self):
        return (f"{self.total} registros recentes | Reservadas: {self.claimed} | "
                f"Tratadas: {self.handled} | Reportadas: {self.reported} | "
                f"Indefinidas: {self.unknown}")


def summarize_recent(rows):
    """Count milestones in one bounded snapshot returned by recent().

    Each row has (updated, number, action, stage). Only the stage is read.
    No inferred success rate or running-task count, and no deduplication by
    issue number: different repositories may have the same number. The
    upstream database already stores one row per repository/issue identity.
    Invalid rows contribute to unknown rather than disappearing or becoming
    successful tasks. Do not retain any supplied row in the summary.
    """
    if type(rows) not in (list, tuple) or len(rows) > MAX_RECENT_ROWS:
        raise ValueError("invalid recent audit snapshot")
    counts = {"claimed": 0, "handled": 0, "reported": 0}
    unknown = 0
    for row in rows:
        stage = row[3] if type(row) in (tuple, list) and len(row) == 4 else None
        if type(stage) is str and stage in counts:
            counts[stage] += 1
        else:
            unknown += 1
    return RecentSummary(counts["claimed"], counts["handled"], counts["reported"], unknown)
