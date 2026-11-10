"""Read-only BP-01 investigation using M3 input and M4 output files."""
import argparse
from src.evaluation.bp_diagnostic import export_diagnostic


def main():
    parser=argparse.ArgumentParser(description='Reproduce synthetic BP-01 burden diagnostics')
    parser.add_argument('--m3-dir',default='outputs/m3_seed5632026_n30_d30')
    parser.add_argument('--m4-dir',default='outputs/m4_eval_seed5632026_n30_d30')
    parser.add_argument('--out-dir',default='outputs/bp01_diagnostic_seed5632026')
    args=parser.parse_args()
    summary=export_diagnostic(args.m3_dir,args.m4_dir,args.out_dir)
    print('BP readings:',summary['bp_measurements'])
    print('Over target:',summary['bp_over_target_measurements'])
    print('BP-01 outcomes:',summary['status_counts'])
    print('Trigger channels:',summary['trigger_channels'])
    print('Patients with 30 BP notifications:', summary['patient_push_distribution']['patients_with_30'])
    for name,detail in summary['hypothetical_notification_caps'].items():
        print(name,detail['remaining_notifications'],'(illustrative post-hoc cap, NOT clinical recommendation)')
    print('Saved read-only diagnostic files to:',args.out_dir)


if __name__=='__main__':
    main()
