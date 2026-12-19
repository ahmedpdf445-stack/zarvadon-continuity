import json
import unittest
from pathlib import Path

from zarvadon_continuity.model import Control, Inventory, ModelError

ROOT = Path(__file__).resolve().parent.parent


def minimal() -> Inventory:
    return Inventory.from_dict(
        {
            "owner": "t",
            "assets": [
                {"id": "mail", "kind": "mail", "provider": "P", "criticality": 5},
                {"id": "domain", "kind": "domain", "provider": "R", "criticality": 5},
            ],
            "depends_on": [{"from": "domain", "to": "mail", "kind": "auth_recovery"}],
            "controls": [],
        }
    )


class ModelTests(unittest.TestCase):
    def test_rejects_unknown_kind(self):
        with self.assertRaises(ModelError):
            Inventory.from_dict(
                {"owner": "t", "assets": [{"id": "x", "kind": "printer", "provider": "P", "criticality": 3}]}
            )

    def test_rejects_edge_to_missing_asset(self):
        with self.assertRaises(ModelError):
            Inventory.from_dict(
                {
                    "owner": "t",
                    "assets": [{"id": "mail", "kind": "mail", "provider": "P", "criticality": 3}],
                    "depends_on": [{"from": "mail", "to": "ghost", "kind": "sso"}],
                }
            )

    def test_rejects_control_that_does_not_apply(self):
        with self.assertRaises(ModelError):
            Inventory.from_dict(
                {
                    "owner": "t",
                    "assets": [{"id": "ads", "kind": "ads", "provider": "P", "criticality": 2}],
                    "controls": [{"id": "c", "asset": "ads", "kind": "secondary_mail_route"}],
                }
            )

    def test_verified_control_needs_evidence(self):
        with self.assertRaises(ModelError):
            Inventory.from_dict(
                {
                    "owner": "t",
                    "assets": [{"id": "mail", "kind": "mail", "provider": "P", "criticality": 5}],
                    "controls": [
                        {"id": "c", "asset": "mail", "kind": "offplatform_credential", "verified": True}
                    ],
                }
            )

    def test_without_controls_drops_everything(self):
        inv = minimal()
        inv.controls.append(Control(id="c1", asset="mail", kind="offplatform_credential", verified=True, evidence="e"))
        self.assertEqual(len(inv.without_controls().controls), 0)
        self.assertEqual(len(inv.controls), 1)

    def test_plan_controls_are_all_unverified(self):
        inv = minimal().with_plan_controls()
        self.assertTrue(inv.controls)
        self.assertFalse(any(c.verified for c in inv.controls))

    def test_evidence_does_not_verify_on_a_failed_check(self):
        inv = minimal().with_plan_controls()
        control_id = "mail--offplatform_credential"
        after = inv.with_evidence({control_id: {"pass": False, "source": "live"}})
        control = next(c for c in after.controls if c.id == control_id)
        self.assertFalse(control.verified)

    def test_evidence_verifies_only_named_controls(self):
        inv = minimal().with_plan_controls()
        after = inv.with_evidence({"mail--offplatform_credential": {"pass": True, "source": "live", "evidence": "x"}})
        verified = [c.id for c in after.controls if c.verified]
        self.assertEqual(verified, ["mail--offplatform_credential"])

    def test_secondary_route_is_wired_to_the_second_mailbox(self):
        inv = Inventory.from_dict(
            {
                "owner": "t",
                "assets": [
                    {"id": "mail", "kind": "mail", "provider": "P", "criticality": 5},
                    {"id": "mail2", "kind": "mail", "provider": "Q", "criticality": 4},
                ],
            }
        ).with_plan_controls()
        route = next(c for c in inv.controls if c.id == "mail--secondary_mail_route")
        self.assertEqual(route.depends_on, "mail2")

    def test_fixtures_load(self):
        for name in ("inventory.example.json", "case-billing-mail.json", "case-registrar.json"):
            inv = Inventory.load(ROOT / "fixtures" / name)
            self.assertTrue(inv.assets, name)


if __name__ == "__main__":
    unittest.main()
