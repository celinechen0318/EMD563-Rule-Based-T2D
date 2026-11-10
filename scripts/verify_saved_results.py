"""Check frozen synthetic files against headline report numbers; stdlib only."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'outputs'


def check(name, actual, expected):
    if actual != expected:
        raise AssertionError(f'{name}: expected {expected!r}, found {actual!r}')
    print(f'OK: {name}: {actual}')


def main():
    source = BASE / 'm4_eval_seed5632026_n30_d30' / 'summary.json'
    m4 = json.loads(source.read_text(encoding='utf-8'))
    overall = m4['new_rule_summary']
    check('seed', overall['seed'], 5632026)
    check('synthetic patients', overall['patients'], 30)
    check('health records', overall['readings'], 2700)
    check('rule decisions', overall['decision_records'], 1248)
    check('pushed/logged/suppressed', overall['status_counts'], {'pushed':841,'logged':401,'suppressed':6})
    check('verification cases passed', m4['case_verification']['passed'], 32)
    check('low glucose safety notifications', overall['low_glucose_readings_with_safety_push'], 5)
    check('BP pushes baseline', overall['rules']['BP-01']['pushed'], 629)
    check('comparable subset', m4['paired_legacy_comparison']['matched_readings'], 1782)
    check('earlier/revised subset pushes', [m4['paired_legacy_comparison']['legacy_messages'],m4['paired_legacy_comparison']['revised_pushed_messages']], [887,779])
    with (BASE / 'm6_alert_strategy_seed5632026' / 'strategy_summary.csv').open(newline='',encoding='utf-8') as file:
        rows=list(csv.DictReader(file))
    check('policy labels', [x['policy'] for x in rows], ['A_original','B_72h','C_pattern'])
    check('BP pushes A/B/C', [int(x['bp_pushes']) for x in rows], [629,247,137])
    check('algorithmic episodes with notice A/B/C', [int(x['bp_episodes_with_at_least_one_push']) for x in rows], [61,61,61])
    check('non-BP pushes held fixed', [int(x['nonbp_pushed_unchanged']) for x in rows], [212,212,212])
    print('PASS: frozen synthetic report numbers match the committed outputs.')


if __name__ == '__main__':
    main()
