"""Mocked view tests; no Tk window, database or Windows task is opened."""
import sqlite3
import unittest
from unittest.mock import Mock, call, patch

import luna_dashboard


class DashboardHistoryTests(unittest.TestCase):
    def setUp(self):
        self.dashboard = luna_dashboard.Dashboard.__new__(luna_dashboard.Dashboard)
        self.dashboard.history_text = Mock()
        self.dashboard.tree = Mock()
        self.dashboard.tree.get_children.return_value = ("previous",)
        self.rows = [
            ("2026-01-01T00:00:00+00:00", 1, "status", "claimed"),
            ("2026-01-01T00:00:01+00:00", 2, "status", "reported"),
        ]

    def test_existing_snapshot_renders_translated_stages_and_counts(self):
        with patch.object(luna_dashboard, "recent", return_value=self.rows) as recent:
            self.dashboard.refresh_history()
        recent.assert_called_once_with(luna_dashboard.STATE)
        self.dashboard.tree.delete.assert_called_once_with("previous")
        self.assertEqual(self.dashboard.tree.insert.call_args_list, [
            call("", "end", values=(*self.rows[0][:3], "Reservada pela ponte")),
            call("", "end", values=(*self.rows[1][:3], "Resposta reportada (êxito não verificado)")),
        ])
        self.dashboard.history_text.set.assert_called_once_with(
            "Histórico local | 2 registros recentes | Reservadas: 1 | "
            "Tratadas: 0 | Reportadas: 1 | Indefinidas: 0")

    def test_unchanged_snapshot_does_not_rebuild_tree(self):
        with patch.object(luna_dashboard, "recent", return_value=self.rows):
            self.dashboard.refresh_history()
            self.dashboard.refresh_history()
        self.dashboard.tree.delete.assert_called_once()
        self.assertEqual(self.dashboard.tree.insert.call_count, 2)

    def test_read_failures_keep_previous_rows_with_explicit_stale_label(self):
        with patch.object(luna_dashboard, "recent", return_value=self.rows):
            self.dashboard.refresh_history()
        for exc in (OSError("synthetic"), sqlite3.Error("synthetic"), ValueError("synthetic")):
            with patch.object(luna_dashboard, "recent", side_effect=exc):
                self.dashboard.refresh_history()
            self.dashboard.history_text.set.assert_called_with(
                "Histórico indisponível | Últimos registros podem estar desatualizados")
            self.assertEqual(self.dashboard._last_rows, self.rows)
        self.dashboard.tree.delete.assert_called_once()
        self.assertEqual(self.dashboard.tree.insert.call_count, 2)
        # Recovery with the same rows restores the current summary without redraw.
        with patch.object(luna_dashboard, "recent", return_value=self.rows):
            self.dashboard.refresh_history()
        self.assertTrue(self.dashboard.history_text.set.call_args.args[0].startswith("Histórico local"))
        self.dashboard.tree.delete.assert_called_once()

    def test_empty_snapshot_clears_previous_view(self):
        with patch.object(luna_dashboard, "recent", return_value=self.rows):
            self.dashboard.refresh_history()
        self.dashboard.tree.reset_mock()
        with patch.object(luna_dashboard, "recent", return_value=[]):
            self.dashboard.refresh_history()
        self.dashboard.tree.delete.assert_called_once()
        self.dashboard.tree.insert.assert_not_called()
        self.assertIn("0 registros recentes", self.dashboard.history_text.set.call_args.args[0])

    def test_invalid_stage_or_row_has_fixed_unknown_label(self):
        rows = [("2026-01-01", 3, "status", "FICTICIO_NAO_EXIBIR"), None]
        with patch.object(luna_dashboard, "recent", return_value=rows):
            self.dashboard.refresh_history()
        self.assertEqual(self.dashboard.tree.insert.call_args_list, [
            call("", "end", values=("2026-01-01", 3, "status", "Etapa desconhecida")),
            call("", "end", values=("—", "—", "—", "Etapa desconhecida")),
        ])
        self.assertIn("Indefinidas: 2", self.dashboard.history_text.set.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
