"""Independent invariants for M6, including constructed policy boundary scenarios."""
import csv
import json
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.evaluation.alert_strategies import (
    STANDARD_POLICIES, _episode_assignments, evaluate_strategies,
    replay_policy, prepare_export, export,
)

M3=Path('outputs/m3_seed5632026_n30_d30')
M4=Path('outputs/m4_eval_seed5632026_n30_d30')


def toy_series(values):
    """One mock synthetic subject; day offsets, BP-high flag, original status."""
    rows=[];audits={}
    for i,(day,high,old) in enumerate(values,1):
        when=(datetime(2026,10,1,7)+timedelta(days=day)).isoformat()
        rid=f'CASE-{i:03}'
        rows.append(dict(reading_id=rid,patient_id='TEST-01',health_group='healthy',timestamp=when,
                         systolic=140 if high else 120,diastolic=90 if high else 75,
                         above_target=high,bp01_status=old))
        audits[rid]=dict(pushed_rule_ids=('SAF-03' if old=='suppressed' else ''))
    return rows,audits


class StrategyBoundaryCases(unittest.TestCase):
    def test_one_normal_day_does_not_reset_episode(self):
        records,_=toy_series([(0,True,'pushed'),(1,False,'not_triggered'),(2,True,'pushed')])
        tags=_episode_assignments(records)
        self.assertEqual(tags[0][1],tags[2][1])

    def test_two_normal_measured_days_resets(self):
        records,_=toy_series([(0,True,'pushed'),(1,False,'not_triggered'),
                              (2,False,'not_triggered'),(3,True,'pushed')])
        self.assertNotEqual(_episode_assignments(records)[0][1],_episode_assignments(records)[-1][1])

    def test_same_day_high_not_counted_twice_for_pattern(self):
        records,aux=toy_series([(0,True,'pushed'),(0,True,'logged'),(1,True,'pushed'),
                                (7,True,'pushed')])
        # At day 7, the date 0 falls outside the trailing 7-day period;
        # only day 1 and 7 qualify. Need 3 different *dates*.
        outputs=replay_policy(records,aux,'pattern',STANDARD_POLICIES['C_pattern'])
        self.assertEqual(sum(r['policy_status']=='pushed' for r in outputs),1)
        self.assertEqual(outputs[-1]['reason_code'],'insufficient_distinct_high_days')

    def test_followup_requires_multiple_days_and_7day_gap(self):
        records,a=toy_series([(0,True,'pushed'),(1,True,'pushed'),(2,True,'pushed'),
                              (6,True,'pushed'),(7,True,'pushed')])
        out=replay_policy(records,a,'pattern',STANDARD_POLICIES['C_pattern'])
        self.assertEqual([r['notification_type'] for r in out],
                         ['initial','none','none','none','followup'])
        self.assertEqual(out[-1]['reason_code'],'persistent_pattern_followup')

    def test_72hour_exact_boundary(self):
        rows,a=toy_series([(0,True,'pushed'),(2,True,'pushed'),(3,True,'pushed')])
        out=replay_policy(rows,a,'frequency',STANDARD_POLICIES['B_72h'])
        self.assertEqual([x['policy_status'] for x in out],['pushed','logged','pushed'])

    def test_safety_suppression_preserved(self):
        rows,a=toy_series([(0,True,'suppressed'),(1,True,'pushed')])
        out=replay_policy(rows,a,'pattern',STANDARD_POLICIES['C_pattern'])
        self.assertEqual([x['policy_status'] for x in out],['suppressed','pushed'])
        self.assertEqual(out[1]['notification_type'],'initial')


class FrozenCohortCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=evaluate_strategies(M3,M4)
        cls.by_name={s['policy']:s for s in cls.data['summaries']}

    def test_reproduces_current_system_exactly(self):
        s=self.by_name['A_original']
        self.assertEqual((s['bp_measurements'],s['above_target_measurements'],s['bp_pushes']),
                         (901,634,629))
        self.assertEqual(s['total_pushes_including_fixed_nonbp'],841)

    def test_three_main_strategies_and_subgroup_reconciliation(self):
        self.assertEqual(self.by_name['B_72h']['bp_pushes'],247)
        self.assertEqual(self.by_name['C_pattern']['bp_pushes'],137)
        for policy in STANDARD_POLICIES:
            s=self.by_name[policy]
            groups=[g for g in self.data['by_group'] if g['policy']==policy]
            ps=[p for p in self.data['by_patient'] if p['policy']==policy]
            self.assertEqual(sum(g['bp_pushes'] for g in groups),s['bp_pushes'])
            self.assertEqual(sum(p['bp_pushes'] for p in ps),s['bp_pushes'])
            self.assertEqual(s['bp_pushes']+s['bp_logged']+s['bp_priority_suppressed'],634)

    def test_episodes_notified_and_consequence_of_long_caps(self):
        for policy in STANDARD_POLICIES:
            s=self.by_name[policy]
            self.assertEqual((s['bp_episodes'],s['bp_episodes_with_at_least_one_push']), (61,61))
        capped={r['variant']:r for r in self.data['sensitivity']}
        self.assertLess(capped['B_168h']['bp_episodes_notified'],61)

    def test_high_priority_safety_alerts_and_nonbp_fixed(self):
        base=self.by_name['A_original']
        for s in self.data['summaries']:
            self.assertEqual(s['fixed_high_priority_glucose_or_symptom_alerts'],
                             base['fixed_high_priority_glucose_or_symptom_alerts'])
            self.assertEqual(s['nonbp_pushed_unchanged'],212)
            self.assertEqual(s['bp_priority_suppressed'],4)

    def test_no_duplicated_bp_audit_rows_or_wrong_patient(self):
        for name in STANDARD_POLICIES:
            rs=[r for r in self.data['reading_audit'] if r['policy']==name]
            self.assertEqual(len(rs),901)
            self.assertEqual(len({r['reading_id'] for r in rs}),901)
            self.assertEqual(len({r['patient_id'] for r in rs}),30)

    def test_export_idempotence_and_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'m6'
            export(M3,M4,out)
            first={p.name:p.read_bytes() for p in out.iterdir()}
            export(M3,M4,out)
            self.assertEqual(first,{p.name:p.read_bytes() for p in out.iterdir()})
            manifest=json.loads((out/'manifest.json').read_text())
            import hashlib
            for name,h in manifest['files_sha256'].items():
                self.assertEqual(hashlib.sha256((out/name).read_bytes()).hexdigest(),h)

    def test_existing_conflicting_output_refused(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'m6'
            out.mkdir(); (out/'unrelated.txt').write_text('keep')
            with self.assertRaises(FileExistsError): export(M3,M4,out)
            self.assertEqual((out/'unrelated.txt').read_text(),'keep')

    def test_source_manifest_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            m3=Path(d)/'m3';m3.mkdir()
            for name in ('manifest.json','readings.csv','scenario_labels.csv'):
                shutil.copyfile(M3/name,m3/name)
            with (m3/'readings.csv').open('ab') as f: f.write(b'\\n')
            with self.assertRaisesRegex(ValueError,'SHA-256'):
                evaluate_strategies(m3,M4)


if __name__=='__main__': unittest.main()
