import unittest

from zarvadon_continuity.drill import run_drill
from zarvadon_continuity.graph import DependencyGraph
from zarvadon_continuity.model import Inventory
from zarvadon_continuity.plan import build_plan
from zarvadon_continuity.report import DISCLAIMER, render_audit, render_drill, render_evidence
from zarvadon_continuity.score import score_inventory


def inventory() -> Inventory:
    return Inventory.from_dict(
        {
            "owner": "t",
            "assets": [
                {"id": "mail", "kind": "mail", "provider": "P", "criticality": 5},
                {"id": "domain", "kind": "domain", "provider": "R", "criticality": 5},
            ],
            "depends_on": [
                {"from": "domain", "to": "mail", "kind": "auth_recovery"},
                {"from": "mail", "to": "domain", "kind": "auth_recovery"},
            ],
        }
    )


class PlanTests(unittest.TestCase):
    def test_plan_covers_every_asset_and_step(self):
        inv = inventory()
        text = build_plan(inv, DependencyGraph(inv))
        self.assertIn("## mail - P", text)
        self.assertIn("## domain - R", text)
        self.assertIn("**Verify.**", text)
        self.assertIn("**What this does not fix.**", text)

    def test_plan_states_the_recovery_loop(self):
        inv = inventory()
        text = build_plan(inv, DependencyGraph(inv))
        self.assertIn("## Order of work", text)


class ReportTests(unittest.TestCase):
    def test_audit_report_names_the_spof_and_the_disclaimer(self):
        inv = inventory()
        text = render_audit(inv, DependencyGraph(inv), score_inventory(inv))
        self.assertIn("single point of failure", text)
        self.assertIn("Recovery loops", text)
        self.assertTrue(text.strip().endswith(DISCLAIMER.strip()))

    def test_drill_report_says_it_is_a_simulation(self):
        text = render_drill(run_drill(inventory()))
        self.assertIn("simulation", text.lower())
        self.assertIn("collateral", text.lower())

    def test_evidence_register_renders_rows(self):
        text = render_evidence(
            {"mail--secondary_mail_route": {"check": "mail_delivery", "source": "live", "target": "x", "pass": True}}
        )
        self.assertIn("mail--secondary_mail_route", text)
        self.assertIn("pass", text)


if __name__ == "__main__":
    unittest.main()
