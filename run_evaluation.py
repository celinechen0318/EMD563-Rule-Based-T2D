"""Run M4 synthetic software verification + paired legacy behavior comparison."""
import argparse
from datetime import date
from pathlib import Path
import json

from src.evaluation.report import export_evaluation
from src.simulation.generator import SimulationConfig


def main():
    cli = argparse.ArgumentParser(description='EMD563 M4: synthetic software evaluation (NOT clinical validation)')
    cli.add_argument('--patients',type=int,default=30)
    cli.add_argument('--days',type=int,default=30)
    cli.add_argument('--seed',type=int,default=5632026)
    cli.add_argument('--output-dir',type=Path,default=None)
    cli.add_argument('--no-sensitivity',action='store_true')
    args=cli.parse_args()
    cfg=SimulationConfig(patients=args.patients,days=args.days,seed=args.seed)
    target=args.output_dir or Path('outputs')/f'm4_eval_seed{args.seed}_n{args.patients}_d{args.days}'
    result=export_evaluation(target,cfg,sensitivity=not args.no_sensitivity)
    summary=json.loads(Path(result['summary.json']).read_text(encoding='utf-8'))
    print('Independent hand-authored cases:',summary['case_verification'])
    print('Revised full cohort:',{k:summary['new_rule_summary'][k] for k in
        ('patients','readings','decision_records','status_counts','pushed_messages',
         'nonlow_glucose_with_low_rule_push','over_250_with_exercise_push')})
    print('Paired legacy comparison:',{k:summary['paired_legacy_comparison'][k] for k in
        ('matched_readings','excluded_readings','legacy_messages','revised_pushed_messages',
         'legacy_low_alert_with_glucose_at_least_70',
         'revised_low_alert_with_glucose_at_least_70')})
    print('Sensitivity configurations:',summary['sensitivity_runs'])
    print('Results:',*result.values(),sep='\n  ')
    print('RESEARCH DISCLAIMER: no clinical accuracy, safety or efficacy established.')

if __name__ == '__main__':
    main()
