"""Regenerate M5 quantitative tables and figures from immutable M4 output files."""
import argparse
from pathlib import Path
from src.reporting.build import generate

if __name__ == '__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--source-dir',type=Path,default=Path('outputs/m4_eval_seed5632026_n30_d30'))
    a.add_argument('--out-dir',type=Path,default=Path('outputs/m5_report_seed5632026_n30_d30'))
    args=a.parse_args()
    result=generate(args.source_dir,args.out_dir)
    print(f"Verified source: {args.source_dir}")
    print(f"Full cohort: {result['patients']} patients, {result['readings']} readings, {result['pushes']} pushes")
    print(f"Independent rule cases: {result['independent_cases_passed']}/{result['independent_cases_total']}")
    print(f"Paired messages (n={result['matched_readings']}): {result['paired_legacy_messages']} legacy, {result['paired_new_messages']} revised")
    print(f"BP-01: {result['bp_pushes']} messages ({result['bp_share_of_pushes_pct']}% of pushes)")
    print(f'Charts/tables: {args.out_dir}')
    print('NOTE: synthetic software-behavior reporting; not clinical validation.')
