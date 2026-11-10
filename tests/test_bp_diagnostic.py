"""Checks based on recorded synthetic BP inputs and M4 output audits."""
import tempfile
import unittest
from pathlib import Path
from src.evaluation.bp_diagnostic import diagnose,export_diagnostic


class BP01Diagnostics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m3=Path('outputs/m3_seed5632026_n30_d30')
        cls.m4=Path('outputs/m4_eval_seed5632026_n30_d30')
        cls.summary,cls.patients,cls.rows=diagnose(cls.m3,cls.m4)

    def test_reconciles_all_bp_measurements(self):
        s=self.summary
        self.assertEqual(s['bp_measurements'],901)
        self.assertEqual(s['bp_over_target_measurements'],634)
        self.assertEqual(s['status_counts']['pushed'],629)
        self.assertEqual(s['status_counts']['logged'],1)
        self.assertEqual(s['status_counts']['suppressed'],4)

    def test_trigger_channels_cover_each_exceedance(self):
        self.assertEqual(sum(self.summary['trigger_channels'].values()),634)
        self.assertEqual(self.summary['trigger_channels']['diastolic_only'],146)

    def test_group_counts_reconcile(self):
        groups=self.summary['group_summary']
        self.assertEqual(sum(x['patients'] for x in groups),30)
        self.assertEqual(sum(x['bp_measurements'] for x in groups),901)
        self.assertEqual(sum(x['pushed'] for x in groups),629)

    def test_patient_repetition(self):
        self.assertEqual(self.summary['patient_push_distribution']['patients_with_30'],10)
        self.assertEqual(self.summary['patient_push_distribution']['patients_with_at_least_25'],16)

    def test_hypothetical_capped_never_exceeds_baseline(self):
        caps=self.summary['hypothetical_notification_caps']
        self.assertLessEqual(caps['7_day_cap']['remaining_notifications'],caps['3_day_cap']['remaining_notifications'])
        self.assertLessEqual(caps['3_day_cap']['remaining_notifications'],629)

    def test_repeat_run_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            export_diagnostic(self.m3,self.m4,d)
            first={f.name:f.read_bytes() for f in Path(d).iterdir()}
            export_diagnostic(self.m3,self.m4,d)
            self.assertEqual(first,{f.name:f.read_bytes() for f in Path(d).iterdir()})


if __name__=='__main__':unittest.main()
