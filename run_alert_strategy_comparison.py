"""Independent A/B/C BP-01 strategy comparison; does not modify clinical core."""
import argparse
from src.evaluation.alert_strategies import export


def main():
    p=argparse.ArgumentParser(description='Research-only BP alert notification-policy replay')
    p.add_argument('--m3-dir', default='outputs/m3_seed5632026_n30_d30')
    p.add_argument('--m4-dir', default='outputs/m4_eval_seed5632026_n30_d30')
    p.add_argument('--out-dir', default='outputs/m6_alert_strategy_seed5632026')
    a=p.parse_args()
    result=export(a.m3_dir,a.m4_dir,a.out_dir)
    print('Source: 30 synthetic patients, 901 BP observations, 634 above target')
    for r in result['summaries']:
        print(f"{r['policy']}: BP pushes={r['bp_pushes']}, total pushes={r['total_pushes_including_fixed_nonbp']}, episodes notified={r['bp_episodes_with_at_least_one_push']}/{r['bp_episodes']}")
    print('Output:',a.out_dir)
    print('Research-only software notification replay; no clinical safety/efficacy claims.')


if __name__=='__main__': main()
