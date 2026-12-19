import unittest

from zarvadon_continuity.model import Control, Inventory
from zarvadon_continuity.score import score_asset, score_inventory


def inv() -> Inventory:
    return Inventory.from_dict(
        {
            "owner": "t",
            "assets": [
                {"id": "mail", "kind": "mail", "provider": "P", "criticality": 5},
                {"id": "ads", "kind": "ads", "provider": "A", "criticality": 1},
            ],
        }
    )


class ScoreTests(unittest.TestCase):
    def test_empty_inventory_scores_zero(self):
        self.assertEqual(score_asset(inv(), "mail").score, 0)

    def test_only_verified_controls_count(self):
        i = inv()
        i.controls.append(Control(id="a", asset="mail", kind="offplatform_credential", verified=False))
        self.assertEqual(score_asset(i, "mail").score, 0)
        i.controls.append(Control(id="b", asset="mail", kind="secondary_mail_route", verified=True, evidence="e"))
        self.assertEqual(score_asset(i, "mail").score, 25)

    def test_score_is_normalised_by_applicable_controls(self):
        mail = score_asset(inv(), "mail")
        ads = score_asset(inv(), "ads")
        self.assertEqual(mail.max_score, 65)
        self.assertEqual(ads.max_score, 40)

    def test_recoverable_and_survivable_are_separate(self):
        i = inv()
        i.controls.append(Control(id="b", asset="mail", kind="secondary_mail_route", verified=True, evidence="e"))
        s = score_asset(i, "mail")
        self.assertTrue(s.recoverable)
        self.assertFalse(s.survivable)

    def test_weighted_readiness_weights_by_criticality(self):
        i = inv()
        i.controls.append(Control(id="b", asset="ads", kind="offplatform_credential", verified=True, evidence="e"))
        result = score_inventory(i)
        self.assertEqual(result.weighted, round((30 * 1) / 6))


if __name__ == "__main__":
    unittest.main()
