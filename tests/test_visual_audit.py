"""Synthetic layout and privacy tests; no window, capture or PC access."""
import json
import unittest
from unittest.mock import Mock

from luna_visual_audit import CONTROL_LABELS, audit_dashboard, layout_report, format_layout_findings
from luna_dashboard import Dashboard
from unittest.mock import patch


def sample(x, y, w, h, rw=None, rh=None):
    return {"bounds": (x, y, w, h), "requested": (rw if rw is not None else w, rh if rh is not None else h)}


def widget(parent, x, y, w, h, mapped=True):
    obj = Mock()
    obj.master = parent
    obj.winfo_ismapped.return_value = mapped
    obj.winfo_x.return_value = x
    obj.winfo_y.return_value = y
    obj.winfo_width.return_value = w
    obj.winfo_height.return_value = h
    obj.winfo_reqwidth.return_value = w
    obj.winfo_reqheight.return_value = h
    return obj


class VisualAuditTests(unittest.TestCase):
    def test_geometry_reports_only_fixed_schema_and_ids(self):
        report = layout_report((800, 600), {"stop": sample(20, 20, 120, 30)})
        self.assertEqual(set(report), {"schema", "kind", "viewport", "controls", "findings"})
        self.assertEqual({x["id"] for x in report["controls"]}, set(CONTROL_LABELS))
        self.assertEqual(report["kind"], "layout_geometry_only")
        self.assertEqual(len(report["findings"]), len(CONTROL_LABELS) - 1)
        json.dumps(report)

    def test_detects_offscreen_overlap_and_small_control(self):
        report = layout_report((100, 100), {
            "start": sample(95, 10, 10, 20, 25, 20),
            "stop": sample(90, 12, 10, 20),
            "history": sample(0, 50, 60, 45, 70, 50),
        })
        findings = report["findings"]
        self.assertIn({"code": "outside_viewport", "controls": ["start"]}, findings)
        self.assertIn({"code": "smaller_than_requested", "controls": ["start"]}, findings)
        self.assertIn({"code": "possible_overlap", "controls": ["start", "stop"]}, findings)
        self.assertNotIn({"code": "smaller_than_requested", "controls": ["history"]}, findings)

    def test_summary_prioritizes_emergency_control_without_claiming_failure(self):
        report = layout_report((100, 100), {
            "start": sample(80, 10, 40, 20),
            "stop": sample(90, 10, 20, 20, 40, 20),
        })
        original = json.dumps(report)
        lines = format_layout_findings(report["findings"]).splitlines()
        self.assertIn("não comprovam falhas", lines[0])
        prioritized = [line for line in lines if line.startswith("Prioridade")]
        self.assertEqual(len(prioritized), 3)
        self.assertTrue(all("Emergência" in line for line in prioritized))
        self.assertEqual(lines[1:4], prioritized)
        self.assertTrue(lines[4].startswith("Revisar"))
        self.assertEqual(json.dumps(report), original)

    def test_summary_handles_no_alerts_and_hides_duplicate_pairs(self):
        self.assertIn("Nenhum alerta geométrico detectado", format_layout_findings([]))
        findings = [
            {"code": "possible_overlap", "controls": ["start", "stop"]},
            {"code": "possible_overlap", "controls": ["stop", "start"]},
        ]
        self.assertEqual(format_layout_findings(findings).count("possível sobreposição"), 1)

    def test_summary_rejects_unknown_codes_ids_and_extra_fields(self):
        invalid = [
            {"code": "PRIVATE", "controls": ["stop"]},
            {"code": "not_visible", "controls": ["PRIVATE"]},
            {"code": "not_visible", "controls": ["stop"], "text": "PRIVATE"},
            {"code": "possible_overlap", "controls": ["stop"]},
            {"code": "possible_overlap", "controls": ["stop", "stop"]},
        ]
        for finding in invalid:
            with self.subTest(finding=finding), self.assertRaises(ValueError) as caught:
                format_layout_findings([finding])
            self.assertNotIn("PRIVATE", str(caught.exception))

    def test_touching_edges_are_not_overlap(self):
        report = layout_report((100, 100), {"start": sample(0, 0, 20, 20), "stop": sample(20, 0, 20, 20)})
        self.assertFalse(any(x["code"] == "possible_overlap" for x in report["findings"]))

    def test_rejects_unknown_identifiers_and_unexpected_payload(self):
        for data in ({"PRIVATE": sample(0, 0, 50, 30)},
                     {"start": dict(sample(0, 0, 50, 30), text="PRIVATE")},
                     {"start": sample("PRIVATE", 0, 50, 30)},
                     {"start": sample(True, 0, 50, 30)}):
            with self.subTest(data=data), self.assertRaises(ValueError) as exc:
                layout_report((100, 100), data)
            self.assertNotIn("PRIVATE", str(exc.exception))

    def test_geometry_is_window_relative_without_content_or_screen_position(self):
        root = widget(None, 900, 400, 800, 600)
        frame = widget(root, 20, 30, 500, 200)
        stop = widget(frame, 5, 8, 100, 24)
        report = audit_dashboard(root, {"stop": stop})
        row = next(x for x in report["controls"] if x["id"] == "stop")
        self.assertEqual(row["bounds"], [25, 38, 100, 24])
        root.winfo_x.assert_not_called()
        root.winfo_y.assert_not_called()
        for obj in (root, frame, stop):
            obj.winfo_rootx.assert_not_called()
            obj.winfo_rooty.assert_not_called()
            obj.cget.assert_not_called()
            obj.get.assert_not_called()

    def test_dashboard_audit_disabled_by_default_path_does_not_measure(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.audit_var = Mock()
        dashboard.audit_var.get.return_value = False
        with patch("luna_dashboard.audit_dashboard") as measure:
            dashboard.refresh_visual_audit()
        measure.assert_not_called()

    def test_emergency_disables_and_discards_report(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.audit_var = Mock()
        dashboard.audit_var.get.return_value = True
        dashboard.update_phase = None
        dashboard.status = Mock()
        dashboard.status.get.return_value = "PARADA ATIVA"
        dashboard.audit_report = {"synthetic": True}
        dashboard.audit_text = Mock()
        dashboard.audit_view = Mock()
        dashboard.audit_preview = Mock()
        preview = dashboard.audit_preview
        with patch("luna_dashboard.audit_dashboard") as measure:
            dashboard.refresh_visual_audit()
        measure.assert_not_called()
        dashboard.audit_var.set.assert_called_once_with(False)
        self.assertIsNone(dashboard.audit_report)
        preview.destroy.assert_called_once()

    def test_unmapped_and_foreign_widgets(self):
        root = widget(None, 0, 0, 800, 600)
        hidden = widget(root, 0, 0, 100, 24, mapped=False)
        report = audit_dashboard(root, {"stop": hidden})
        self.assertIn({"code": "not_visible", "controls": ["stop"]}, report["findings"])
        foreign = widget(None, 0, 0, 100, 24)
        with self.assertRaises(ValueError):
            audit_dashboard(root, {"stop": foreign})
        foreign.winfo_width.assert_not_called()


if __name__ == "__main__":
    unittest.main()
