import unittest

from zarvadon_continuity.drill import run_drill, run_phase, scenarios_for, Scenario
from zarvadon_continuity.model import Control, Inventory


def inventory() -> Inventory:
    return Inventory.from_dict(
        {
            "owner": "t",
            "assets": [
                {"id": "mail", "kind": "mail", "provider": "P", "criticality": 5},
                {"id": "cloud", "kind": "cloud", "provider": "C", "criticality": 5},
                {"id": "ads", "kind": "ads", "provider": "A", "criticality": 2},
            ],
            "depends_on": [
                {"from": "cloud", "to": "mail", "kind": "auth_recovery"},
                {"from": "ads", "to": "cloud", "kind": "billing"},
            ],
        }
    )


class DrillTests(unittest.TestCase):
    def test_one_scenario_per_critical_asset(self):
        ids = {s.id for s in scenarios_for(inventory())}
        self.assertEqual(ids, {"lock-mail", "lock-cloud"})

    def test_plan_only_matches_before(self):
        report = run_drill(inventory())
        agg = report.aggregate()
        self.assertEqual(
            agg["before"]["collateral_critical_lost"], agg["plan_only"]["collateral_critical_lost"]
        )
        self.assertEqual(agg["before"]["mean_recovery_steps"], agg["plan_only"]["mean_recovery_steps"])

    def test_verified_controls_reduce_collateral(self):
        inv = inventory().with_plan_controls()
        evidence = {
            "cloud--offplatform_credential": {"pass": True, "source": "live", "evidence": "e"},
        }
        with_evidence = run_drill(inv, evidence).aggregate()
        without = run_drill(inv).aggregate()
        self.assertLess(
            with_evidence["after"]["collateral_critical_lost"],
            without["after"]["collateral_critical_lost"],
        )

    def test_failed_evidence_does_not_help(self):
        inv = inventory().with_plan_controls()
        evidence = {"cloud--offplatform_credential": {"pass": False, "source": "live"}}
        report = run_drill(inv, evidence)
        before = run_drill(inv).aggregate()
        self.assertEqual(
            report.aggregate()["after"]["collateral_critical_lost"],
            before["after"]["collateral_critical_lost"],
        )

    def test_revoked_asset_is_not_counted_as_collateral(self):
        report = run_drill(inventory())
        scenario = next(s for s in report.scenarios if s.id == "lock-cloud")
        result = next(r for r in report.results if r.scenario == scenario.id and r.phase == "before")
        self.assertEqual(result.critical_lost, 1)  # cloud itself
        self.assertEqual(result.collateral_lost, 0)  # ads is not critical

    def test_route_depending_on_a_locked_mailbox_is_unusable(self):
        inv = Inventory.from_dict(
            {
                "owner": "t",
                "assets": [
                    {"id": "mail", "kind": "mail", "provider": "P", "criticality": 5},
                    {"id": "mail2", "kind": "mail", "provider": "Q", "criticality": 4},
                ],
                "depends_on": [{"from": "mail", "to": "mail2", "kind": "auth_recovery"}],
                "controls": [
                    {
                        "id": "route",
                        "asset": "mail",
                        "kind": "secondary_mail_route",
                        "verified": True,
                        "evidence": "ev",
                        "depends_on": "mail2",
                    }
                ],
            }
        )
        scenario = Scenario(id="lock-mail2", title="second mailbox gone", lock=("mail2",))
        result = run_phase(inv, scenario, "after")
        self.assertEqual(result.statuses["mail"], "locked")

    def test_drill_is_deterministic(self):
        first = run_drill(inventory()).to_dict()
        second = run_drill(inventory()).to_dict()
        self.assertEqual(first["aggregate"], second["aggregate"])
        self.assertEqual(first["results"], second["results"])

    def test_every_result_reports_its_phase(self):
        report = run_drill(inventory())
        self.assertEqual(len(report.results), len(report.scenarios) * 3)


if __name__ == "__main__":
    unittest.main()
