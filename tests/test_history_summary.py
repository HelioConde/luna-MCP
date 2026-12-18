"""Synthetic audit presentation, with no access to a database or real tasks."""
import unittest

from luna_history_summary import (
    MAX_RECENT_ROWS, RecentSummary, stage_label, summarize_recent,
)


def row(stage, number=1):
    return ("2026-01-01T00:00:00+00:00", number, "status", stage)


class RecentSummaryTests(unittest.TestCase):
    def test_empty_snapshot_is_distinct_from_unavailable_snapshot(self):
        summary = summarize_recent([])
        self.assertEqual(summary, RecentSummary(0, 0, 0, 0))
        self.assertEqual(summary.total, 0)
        for invalid in (None, "[]", {}, iter(())):
            with self.subTest(value=type(invalid)), self.assertRaises(ValueError):
                summarize_recent(invalid)

    def test_counts_each_stage_without_success_or_running_inference(self):
        summary = summarize_recent([row("claimed"), row("handled"), row("reported"),
                                    row("reported", 2), row("unexpected")])
        self.assertEqual(summary, RecentSummary(1, 1, 2, 1))
        self.assertEqual(summary.total, 5)
        self.assertEqual(summary.format_pt_br(),
                         "5 registros recentes | Reservadas: 1 | Tratadas: 1 | "
                         "Reportadas: 2 | Indefinidas: 1")
        self.assertIn("êxito não verificado", stage_label("reported"))
        self.assertIn("resultado não verificado", stage_label("handled"))

    def test_does_not_deduplicate_by_issue_number(self):
        # recent() does not expose repository identity; identical numbers can
        # legitimately occur in separate repositories.
        self.assertEqual(summarize_recent([row("claimed"), row("reported")]).total, 2)

    def test_malformed_rows_and_unknown_stages_are_counted(self):
        rows = [None, (), (1, 2, 3), (1, 2, 3, "reported", 5),
                row(["reported"]), row(True), row("Reported"), row("failed")]
        self.assertEqual(summarize_recent(rows), RecentSummary(0, 0, 0, len(rows)))
        for stage in ("Reported", None, ["reported"], True):
            self.assertEqual(stage_label(stage), "Etapa desconhecida")

    def test_does_not_retain_or_echo_input_details(self):
        marker = "FICTICIO_NAO_EXIBIR"
        summary = summarize_recent([(marker, 123456789, marker, marker),
                                    (marker, 123456789, marker, "reported")])
        for output in (repr(summary), summary.format_pt_br(), stage_label(marker)):
            self.assertNotIn(marker, output)
            self.assertNotIn("123456789", output)
        self.assertEqual(summary, RecentSummary(0, 0, 1, 1))

    def test_existing_snapshot_limit_without_silent_truncation(self):
        rows = [row("reported")] * MAX_RECENT_ROWS
        self.assertEqual(summarize_recent(rows).reported, MAX_RECENT_ROWS)
        with self.assertRaises(ValueError):
            summarize_recent(rows + [row("claimed")])

    def test_known_stage_labels(self):
        self.assertEqual(stage_label("claimed"), "Reservada pela ponte")
        self.assertEqual(stage_label("handled"), "Tratada (resultado não verificado)")
        self.assertEqual(stage_label("reported"), "Resposta reportada (êxito não verificado)")


if __name__ == "__main__":
    unittest.main()
