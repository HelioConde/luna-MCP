"""Synthetic core rendering tests; no Tk window or local device access."""
import unittest
from unittest.mock import Mock

from luna_dashboard_visual import core_appearance, draw_connection_core
from luna_dashboard import Dashboard


class DashboardVisualTests(unittest.TestCase):
    def test_unconfirmed_connection_has_no_moving_highlight(self):
        for status in (
            "", "INICIANDO | Conexao ainda nao confirmada",
            "AGUARDANDO GITHUB | Ultima consulta desatualizada",
            "PONTE FINALIZANDO | Consulte Log local",
            "PONTE ENCERRADA | Codigo de saida: 1 | Consulte Log local",
            "PAINEL PRONTO | Nenhuma ponte iniciada por este painel",
            "MCP remoto online",
        ):
            with self.subTest(status=status):
                color, highlight, phase = core_appearance(status, 7)
                self.assertIsNone(highlight)
                self.assertEqual(phase, 0)
                self.assertNotEqual(color, "#63e3f3")

    def test_known_github_status_advances_orbit_only(self):
        status = "ONLINE (GitHub) | MCP direto nao verificado"
        self.assertEqual(core_appearance(status, 11), ("#63e3f3", 11, 0))
        self.assertEqual(core_appearance(status, 0), ("#63e3f3", 0, 1))

    def test_stop_and_error_are_distinct_from_online(self):
        for status in ("PARADA ATIVA", "FALHA NA FILA GITHUB | Consulte Log local"):
            self.assertEqual(core_appearance(status, 5), ("#ff8390", None, 0))

    def test_dashboard_reuses_status_and_cancels_highlight_when_stopped(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.core_canvas = Mock()
        dashboard.connection_label = Mock()
        dashboard.status = Mock()
        dashboard._core_phase = 0
        dashboard.status.get.return_value = "ONLINE (GitHub) | MCP direto nao verificado"
        dashboard.refresh_connection_core()
        self.assertEqual(dashboard._core_phase, 1)
        dashboard.connection_label.configure.assert_called_with(fg="#63e3f3")
        dashboard.status.get.return_value = "PARADA ATIVA"
        dashboard.refresh_connection_core()
        self.assertEqual(dashboard._core_phase, 0)
        dashboard.connection_label.configure.assert_called_with(fg="#ff8390")
        self.assertEqual(dashboard.status.get.call_count, 2)

    def test_renderer_clears_only_its_own_elements_and_resets_when_offline(self):
        canvas = Mock()
        self.assertEqual(draw_connection_core(canvas, "INICIANDO", 9), ("#f3bc73", 0))
        canvas.delete.assert_called_once_with("core")
        self.assertEqual(canvas.create_oval.call_count, 16)
        canvas.create_polygon.assert_called_once()
        for call in canvas.create_oval.call_args_list:
            self.assertEqual(call.kwargs["tags"], "core")
        self.assertEqual(canvas.create_polygon.call_args.kwargs["tags"], "core")


if __name__ == "__main__":
    unittest.main()
