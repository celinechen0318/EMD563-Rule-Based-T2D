"""Read-only dashboard input consistency checks (no Streamlit dependency)."""
import unittest

from src.demo.research_data import (load_research_data, load_policy_results,
                                    load_sensitivity_results)
from src.core import render


class DemoIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_research_data()

    def test_frozen_cohort_matches_saved_m4_audit(self):
        # load_research_data rejects any pushed/logged/suppressed mismatch.
        self.assertEqual((len(self.data.profiles), len(self.data.readings)), (30, 2700))
        pushed = sum(d.status == 'pushed' for e in self.data.decisions.values()
                     for d in e.decisions)
        self.assertEqual(pushed, 841)

    def test_designed_safety_cases(self):
        cases = self.data.scenario_readings
        self.assertEqual(len(cases), 8)
        low = self.data.decisions[cases['hypo_plus_missed']].decisions
        self.assertIn(('SAF-03', 'pushed'), {(d.rule_id, d.status) for d in low})
        self.assertIn(('MED-01', 'suppressed'), {(d.rule_id, d.status) for d in low})
        confused = self.data.decisions[cases['confusion_plus_low']].decisions
        self.assertIn(('SAF-01', 'pushed'), {(d.rule_id, d.status) for d in confused})
        self.assertIn(('SAF-02', 'suppressed'), {(d.rule_id, d.status) for d in confused})
        marked = self.data.decisions[cases['marked_high_sedentary']].decisions
        self.assertEqual([d.rule_id for d in marked if d.status == 'pushed'], ['GLU-02'])
        self.assertNotIn('GLU-03', [d.rule_id for d in marked])
        for e in self.data.decisions.values():
            for d in e.decisions:
                if d.status == 'pushed':
                    self.assertEqual(render(d), d.action_text)

    def test_repeated_bp_uses_true_push_history(self):
        scenarios = self.data.scenario_readings
        first = self.data.decisions[scenarios['repeat_bp_am']].decisions
        second = self.data.decisions[scenarios['repeat_bp_pm']].decisions
        self.assertIn(('BP-01', 'pushed'), {(d.rule_id, d.status) for d in first})
        self.assertIn(('BP-01', 'logged'), {(d.rule_id, d.status) for d in second})

    def test_m6_policy_figures_are_from_frozen_outputs(self):
        strategies = load_policy_results()
        self.assertEqual([p['bp_pushes'] for p in strategies], [629, 247, 137])
        self.assertTrue(all(p['bp_episodes_with_at_least_one_push'] == 61 for p in strategies))
        self.assertTrue(all(p['nonbp_pushed_unchanged'] == 212 for p in strategies))
        self.assertTrue(all(p['bp_priority_suppressed'] == 4 for p in strategies))
        self.assertEqual(len(load_sensitivity_results()), 7)


if __name__ == '__main__':
    unittest.main()
