"""M4 independent scenario fixtures, paired comparability and reproducibility."""
import csv
from dataclasses import replace
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest

from src.core.models import PatientProfile
from src.core.guidelines import glucose_goal
from src.evaluation.verification import load_cases, verify_cases
from src.evaluation.metrics import evaluate_cohort, summarise, audit_rows, p95
from src.evaluation.legacy_compare import legacy_inputs, paired_comparison
from src.evaluation.report import prepare_evaluation, export_evaluation
from src.simulation.generator import SimulationConfig, generate_cohort


class IndependentScenarioTests(unittest.TestCase):
    def test_hand_written_oracle_is_independent_data_file(self):
        cases = load_cases()
        self.assertEqual(32, len(cases))
        self.assertEqual(32, len({c['case_id'] for c in cases}))
        self.assertTrue(all({'pushed','suppressed','logged'} == set(c['expected']) for c in cases))

    def test_expected_vs_engine_output_for_every_case(self):
        findings = verify_cases()
        self.assertEqual([], [(c.case_id, c.expected, c.observed) for c in findings if not c.passed])

    def test_fixture_is_independent_of_generator_scenario_labels(self):
        cases = load_cases()
        self.assertTrue(all('scenario_label' not in c for c in cases))

    def test_mismatched_or_duplicate_expectations_are_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'oracle.json'
            one=load_cases()[0]
            p.write_text(json.dumps([one,one]))
            with self.assertRaises(ValueError):load_cases(p)
            invalid={**one,'case_id':'unique','expected':{'pushed':['SAF-03','SAF-03'], 'logged':[], 'suppressed':[]}}
            p.write_text(json.dumps([invalid]))
            with self.assertRaises(ValueError):load_cases(p)


class CohortEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cohort=generate_cohort(SimulationConfig())
        cls.evaluated=evaluate_cohort(cls.cohort)
        cls.summary=summarise(cls.cohort,cls.evaluated)

    def test_every_reading_evaluated_exactly_once(self):
        self.assertEqual(2700,len(self.evaluated))
        self.assertEqual(2700,len({e.reading.reading_id for e in self.evaluated}))
        self.assertEqual(30,self.summary['patients'])

    def test_decision_count_matches_prior_sqlite_milestone(self):
        self.assertEqual(1248,self.summary['decision_records'])
        self.assertEqual(1248,sum(self.summary['status_counts'].values()))
        self.assertEqual(841,self.summary['pushed_messages'])
        self.assertEqual(900,self.summary['patient_days'])

    def test_protective_software_invariants_and_denominators(self):
        s=self.summary
        self.assertGreater(s['low_glucose_readings_under_70'], 0)
        self.assertEqual(s['low_glucose_readings_under_70'],s['low_glucose_readings_with_safety_push'])
        self.assertEqual(0,s['nonlow_glucose_with_low_rule_push'])
        self.assertEqual(0,s['over_250_with_exercise_push'])
        self.assertEqual(0,s['low_and_missed_med_both_pushed'])
        self.assertEqual(s['emergency_symptom_readings'],s['emergency_symptom_with_SAF01_push'])
        self.assertEqual(s['missing_glucose_readings'],s['missing_glucose_with_DATA01_log'])

    def test_status_count_pushes_within_per_reading_limit(self):
        self.assertTrue(all(len(e.pushed)<=2 for e in self.evaluated))
        for e in self.evaluated:
            if e.reading.glucose_mg_dl is not None and e.reading.glucose_mg_dl>250:
                self.assertNotIn('GLU-03',e.pushed)

    def test_audit_rows_capture_all_inputs(self):
        rows=audit_rows(self.evaluated)
        self.assertEqual(2700,len(rows))
        self.assertEqual(set(r['reading_id'] for r in rows),set(x.reading.reading_id for x in self.evaluated))
        self.assertEqual(sum(x['decision_count'] for x in rows),1248)

    def test_p95_nearest_rank_handles_zero(self):
        self.assertEqual(0,p95([]))
        self.assertEqual(0,p95([0]*99+[12]))
        self.assertEqual(12,p95([0]*94+[12]*6))


class LegacyComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cohort=generate_cohort(SimulationConfig())
        cls.evaluated=evaluate_cohort(cls.cohort)
        cls.report,cls.rows=paired_comparison(cls.cohort,cls.evaluated)

    def test_explicit_matching_exclusions_add_to_total(self):
        report=self.report
        self.assertEqual(1782,report['matched_readings'])
        self.assertEqual(2700,report['all_input_readings'])
        self.assertEqual(2700,report['matched_readings']+sum(report['excluded_readings'].values()))
        self.assertEqual(1782,len(self.rows))
        self.assertTrue(all(row['timing'] in {'fasting','postprandial_2h'} for row in self.rows))

    def test_paired_behavior_difference_is_factual_not_clinical_label(self):
        report=self.report
        self.assertEqual(4,report['legacy_low_alert_with_glucose_at_least_70'])
        self.assertEqual(0,report['revised_low_alert_with_glucose_at_least_70'])
        self.assertEqual(2,report['legacy_over250_with_walk_prompt'])
        self.assertEqual(0,report['revised_over250_with_exercise_prompt'])
        self.assertIn('NOT clinical safety/accuracy',report['comparison_type'])

    def test_legacy_adapter_never_fabricates_insulin_measurement(self):
        from src.core.models import Reading
        from datetime import datetime
        p=PatientProfile(patient_id='X',age=75,bmi=None,family_history=None)
        r=Reading(reading_id='R',patient_id='X',timestamp=datetime(2026,10,1,7),
                  glucose_mg_dl=100,timing='fasting')
        old,p_old=legacy_inputs(p,r)
        self.assertNotIn('insulin_level',old)
        self.assertNotIn('family_history',p_old)
        self.assertNotIn('bmi',p_old)
        self.assertEqual('Before Breakfast',old['meal_tag'])

    def test_summarises_identical_glucose_values_for_same_matched_reading(self):
        ids={x.reading.reading_id:x.reading for x in self.evaluated}
        self.assertEqual(1782,len(self.rows))
        for row in self.rows:
            self.assertEqual(ids[row['reading_id']].glucose_mg_dl,row['glucose_mg_dl'])


class ExportEvaluationTests(unittest.TestCase):
    def test_deterministic_output_and_manifest_checksums(self):
        a=prepare_evaluation(sensitivity=True)
        b=prepare_evaluation(sensitivity=True)
        self.assertEqual(a,b)
        manifest=json.loads(a['manifest.json'])
        for name,digest in manifest['files_sha256'].items():
            self.assertEqual(digest,sha256(a[name]).hexdigest())

    def test_exact_rerun_is_idempotent_while_collision_refused(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'m4'
            first=export_evaluation(path,sensitivity=False)
            before={name:Path(location).read_bytes() for name,location in first.items()}
            self.assertEqual(first,export_evaluation(path,sensitivity=False))
            self.assertEqual(before,{name:Path(location).read_bytes() for name,location in first.items()})
            with self.assertRaises(FileExistsError):
                export_evaluation(path,SimulationConfig(seed=21),sensitivity=False)
            self.assertEqual(before,{name:Path(location).read_bytes() for name,location in first.items()})

    def test_sensitivity_includes_seeds_and_input_assumption_alternatives(self):
        bundle=prepare_evaluation(sensitivity=True)
        report=json.loads(bundle['summary.json'])
        rows=list(csv.DictReader(io.StringIO(bundle['sensitivity_summary.csv'].decode())))
        self.assertEqual(6,len(rows))
        self.assertEqual(6,report['sensitivity_runs'])
        self.assertEqual({'baseline','alternative_seed_21','alternative_seed_99',
                          'without_injected_cases','higher_missingness','alternative_group_mix'},
                         {row['scenario'] for row in rows})
        self.assertEqual(0,sum(int(row['nonlow_with_low_alert']) for row in rows))
        self.assertEqual(0,sum(int(row['over250_with_exercise_prompt']) for row in rows))

if __name__=='__main__': unittest.main()
