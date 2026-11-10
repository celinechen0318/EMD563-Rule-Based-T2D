"""UI selection/labels only — independent of Streamlit and clinical engine changes."""
import unittest

from src.demo.presentation import (SHORT_POLICY_LABELS, GUIDED_READING_ID,
                                   guided_reading_id, message_heading,
                                   message_style)
from src.demo.research_data import load_research_data, load_policy_results
from src.core import classify_health, render


class DemoPresentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_research_data()

    def test_guided_sample_is_original_older_adult_row(self):
        rid = guided_reading_id(self.data)
        self.assertEqual(rid, GUIDED_READING_ID)
        row = self.data.readings[rid]
        person = self.data.profiles[row.patient_id]
        self.assertEqual(person.age, 83)
        self.assertEqual(classify_health(person), 'complex')
        self.assertEqual(row.glucose_mg_dl, 183.7)

    def test_guided_card_uses_unmodified_engine_text(self):
        rid = guided_reading_id(self.data)
        decisions = self.data.decisions[rid].decisions
        pushed = [d for d in decisions if d.status == 'pushed']
        self.assertEqual([d.rule_id for d in pushed], ['GLU-03'])
        self.assertEqual(message_heading(pushed[0]), 'Gentle activity suggestion')
        self.assertEqual(render(pushed[0]), pushed[0].action_text)

    def test_safety_priority_still_visible_in_trace(self):
        rid = self.data.scenario_readings['confusion_plus_low']
        decisions = self.data.decisions[rid].decisions
        safety = [d for d in decisions if d.status == 'pushed']
        self.assertEqual([d.rule_id for d in safety], ['SAF-01'])
        self.assertEqual(message_style(safety[0]), 'safety')
        self.assertTrue(any(d.status == 'suppressed' and d.suppressed_by == 'SAF-01'
                            for d in decisions))

    def test_short_chart_labels_keep_same_policies(self):
        rows = load_policy_results()
        self.assertEqual([SHORT_POLICY_LABELS[r['policy']] for r in rows],
                         ['A · 24h', 'B · 72h', 'C · Episode'])
        self.assertEqual([r['bp_pushes'] for r in rows], [629, 247, 137])


if __name__ == '__main__':
    unittest.main()
