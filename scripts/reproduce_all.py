"""Run the full EMD 563 synthetic research workflow into new output folders.

Usage (from anywhere): python scripts/reproduce_all.py

This orchestrates existing research scripts. It does not change the rule engine,
the frozen results shipped with the repository, or the Streamlit presentation.
All generated files are written under outputs/reproduced_*/ and are Git-ignored.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('outputs')
M3 = BASE / 'reproduced_m3'
M4 = BASE / 'reproduced_m4'
M5 = BASE / 'reproduced_m5'
BP = BASE / 'reproduced_bp_diagnostic'
M6 = BASE / 'reproduced_m6'
M6_FIGURES = BASE / 'reproduced_m6_figures'


def run(label: str, args: list[str]) -> None:
    print(f'\n=== {label} ===', flush=True)
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def check_reproduced_results() -> None:
    """Check important report counts from newly generated, not frozen, files."""
    summary = json.loads((ROOT / M4 / 'summary.json').read_text(encoding='utf-8'))
    cohort = summary['new_rule_summary']
    expected = {
        'patients': 30,
        'readings': 2700,
        'decision_records': 1248,
        'pushed_messages': 841,
    }
    for key, value in expected.items():
        actual = cohort[key]
        if actual != value:
            raise AssertionError(f'Reproduced {key}: expected {value}, found {actual}')
    if summary['case_verification']['passed'] != 32:
        raise AssertionError('Reproduced verification cases did not pass 32/32')

    with (ROOT / M6 / 'strategy_summary.csv').open(newline='', encoding='utf-8') as file:
        rows = list(csv.DictReader(file))
    expected_policies = ['A_original', 'B_72h', 'C_pattern']
    expected_bp = [629, 247, 137]
    expected_episodes = [61, 61, 61]
    policies = [row['policy'] for row in rows]
    bp_pushes = [int(row['bp_pushes']) for row in rows]
    episodes = [int(row['bp_episodes_with_at_least_one_push']) for row in rows]
    if policies != expected_policies or bp_pushes != expected_bp or episodes != expected_episodes:
        raise AssertionError(
            'Reproduced policy outputs differ from the report: '
            f'{policies=} {bp_pushes=} {episodes=}'
        )
    print('\nPASS: regenerated study data match the report headline counts.')
    print('New files are under outputs/reproduced_*/; frozen outputs are unchanged.')


def main() -> None:
    run('1/8: implementation tests', ['-m', 'unittest', 'discover', '-s', 'tests', '-q'])
    run('2/8: verify archived research results', ['scripts/verify_saved_results.py'])
    run('3/8: M3 synthetic cohort', ['run_synthetic_demo.py', '--output-dir', str(M3)])
    run('4/8: M4 rule verification, cohort evaluation and sensitivity',
        ['run_evaluation.py', '--output-dir', str(M4)])
    run('5/8: M5 descriptive tables and charts',
        ['run_reporting.py', '--source-dir', str(M4), '--out-dir', str(M5)])
    run('6/8: supplementary BP-01 diagnostic',
        ['run_bp_diagnostic.py', '--m3-dir', str(M3), '--m4-dir', str(M4), '--out-dir', str(BP)])
    run('7/8: M6 A/B/C BP notification strategy replay',
        ['run_alert_strategy_comparison.py', '--m3-dir', str(M3),
         '--m4-dir', str(M4), '--out-dir', str(M6)])
    run('8/8: supplementary M6 plots',
        ['run_alert_strategy_figures.py', '--source-dir', str(M6), '--out-dir', str(M6_FIGURES)])
    check_reproduced_results()


if __name__ == '__main__':
    main()
