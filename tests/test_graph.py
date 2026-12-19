import unittest

from zarvadon_continuity.graph import DependencyGraph
from zarvadon_continuity.model import Control, Inventory


def chain() -> Inventory:
    return Inventory.from_dict(
        {
            "owner": "t",
            "assets": [
                {"id": "mail", "kind": "mail", "provider": "P", "criticality": 5},
                {"id": "domain", "kind": "domain", "provider": "R", "criticality": 5},
                {"id": "cloud", "kind": "cloud", "provider": "C", "criticality": 5},
                {"id": "ads", "kind": "ads", "provider": "A", "criticality": 1},
            ],
            "depends_on": [
                {"from": "domain", "to": "mail", "kind": "auth_recovery"},
                {"from": "cloud", "to": "mail", "kind": "auth_recovery"},
                {"from": "ads", "to": "cloud", "kind": "billing"},
            ],
        }
    )


class GraphTests(unittest.TestCase):
    def test_blast_radius_is_transitive(self):
        graph = DependencyGraph(chain())
        radius = graph.blast_radius("mail")
        self.assertEqual(set(radius.transitive), {"domain", "cloud", "ads"})
        self.assertEqual(radius.critical_count, 2)

    def test_leaf_has_empty_radius(self):
        graph = DependencyGraph(chain())
        self.assertEqual(graph.blast_radius("ads").transitive, ())

    def test_cycle_detection_reports_a_loop_once(self):
        inv = chain()
        inv.edges.append(type(inv.edges[0])(src="mail", dst="domain", kind="auth_recovery"))
        graph = DependencyGraph(inv)
        cycles = graph.cycles()
        self.assertEqual(len(cycles), 1)
        self.assertEqual(set(cycles[0].path), {"mail", "domain"})

    def test_spof_requires_missing_recovery(self):
        inv = chain()
        graph = DependencyGraph(inv)
        spofs = {s.asset_id for s in graph.single_points_of_failure()}
        self.assertIn("mail", spofs)
        inv.controls.append(
            Control(id="k", asset="mail", kind="offplatform_credential", verified=True, evidence="ev")
        )
        spofs_after = {s.asset_id for s in DependencyGraph(inv).single_points_of_failure()}
        self.assertNotIn("mail", spofs_after)

    def test_unverified_control_does_not_remove_a_spof(self):
        inv = chain()
        inv.controls.append(Control(id="k", asset="mail", kind="offplatform_credential", verified=False))
        spofs = {s.asset_id for s in DependencyGraph(inv).single_points_of_failure()}
        self.assertIn("mail", spofs)

    def test_recovery_depth(self):
        inv = chain()
        graph = DependencyGraph(inv)
        self.assertEqual(graph.recovery_depth("mail"), -1)
        inv.controls.append(
            Control(id="k", asset="mail", kind="offplatform_credential", verified=True, evidence="ev")
        )
        self.assertEqual(DependencyGraph(inv).recovery_depth("mail"), 0)


if __name__ == "__main__":
    unittest.main()
