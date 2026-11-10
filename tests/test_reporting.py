"""Reporting integration tests; reads M4 results but never mutates the baseline."""
from __future__ import annotations
import copy
import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from src.reporting.build import checked_inputs, build_metrics, generate

SOURCE = Path(__file__).resolve().parents[1]/'outputs'/'m4_eval_seed5632026_n30_d30'

class ReportingCases(unittest.TestCase):
    def test_01_m4_checksum_verified(self):
        s,t=checked_inputs(SOURCE)
        self.assertEqual(s['new_rule_summary']['pushed_messages'],841)
        self.assertEqual(len(t['paired_legacy_comparison.csv']),1782)

    def test_02_bp_dominates_all_pushes(self):
        s,t=checked_inputs(SOURCE)
        m=build_metrics(s,t)
        self.assertEqual(m['bp_pushes'],629)
        self.assertEqual(m['bp_share_of_pushes_pct'],74.8)
        self.assertEqual(sum(m['pushed_rules'].values()),m['pushes'])

    def test_03_match_exclusions_are_explicit(self):
        s,t=checked_inputs(SOURCE)
        m=build_metrics(s,t)
        self.assertEqual(m['matched_readings']+m['matched_excluded'],m['readings'])
        self.assertEqual(m['matched_excluded'],918)

    def test_04_legacy_is_not_presented_as_clinical_effect(self):
        s,t=checked_inputs(SOURCE)
        m=build_metrics(s,t)
        self.assertEqual(m['legacy_nonlow_low_alerts'],4)
        self.assertEqual(m['new_nonlow_low_alerts'],0)
        self.assertIn('not evidence of improved',m['interpretation_warning'])

    def test_05_report_files_have_checksums(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'m5'
            generate(SOURCE,dest)
            mf=json.loads((dest/'manifest.json').read_text())
            self.assertEqual(len(mf['files_sha256']),6)
            for name,expected in mf['files_sha256'].items():
                self.assertEqual(hashlib.sha256((dest/name).read_bytes()).hexdigest(),expected)

    def test_06_identical_reexport_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'m5'
            generate(SOURCE,dest)
            before=hashlib.sha256((dest/'figure1_rule_pushes.png').read_bytes()).hexdigest()
            generate(SOURCE,dest)
            self.assertEqual(hashlib.sha256((dest/'figure1_rule_pushes.png').read_bytes()).hexdigest(),before)

    def test_07_refuses_unrelated_output_collision(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'m5';dest.mkdir()
            (dest/'do_not_wipe.txt').write_text('protected')
            with self.assertRaises(FileExistsError):generate(SOURCE,dest)
            self.assertEqual((dest/'do_not_wipe.txt').read_text(),'protected')

    def test_08_rejects_corrupt_m4_manifested_file(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'m4';dest.mkdir()
            for p in SOURCE.iterdir():
                if p.is_file():(dest/p.name).write_bytes(p.read_bytes())
            (dest/'revised_reading_audit.csv').write_text('garbage')
            with self.assertRaisesRegex(ValueError,'checksum'):checked_inputs(dest)

    def test_09_rejects_tampered_rows_even_if_manifest_rehashed(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'m4';dest.mkdir()
            for p in SOURCE.iterdir():
                if p.is_file():(dest/p.name).write_bytes(p.read_bytes())
            file=dest/'paired_legacy_comparison.csv'
            lines=file.read_text().splitlines()
            parts=lines[1].split(',')
            # The paired row changed, while the matching audit was not.
            parts[5]=str(int(parts[5])+1)
            lines[1]=','.join(parts)
            file.write_text('\n'.join(lines)+'\n')
            manifest=json.loads((dest/'manifest.json').read_text())
            manifest['files_sha256'][file.name]=hashlib.sha256(file.read_bytes()).hexdigest()
            (dest/'manifest.json').write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):checked_inputs(dest)

    def test_10_sensitivity_counts_all_2700(self):
        s,t=checked_inputs(SOURCE)
        self.assertEqual(len(t['sensitivity_summary.csv']),6)
        self.assertTrue(all(int(r['readings'])==2700 for r in t['sensitivity_summary.csv']))
        self.assertEqual(build_metrics(s,t)['sensitivity_pushes']['alternative_seed_21'],581)

if __name__=='__main__':unittest.main()
