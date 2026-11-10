"""Optional figures using the audited M6 result tables. Figures are not hash-based data artifacts."""
import argparse
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def read_rows(path):
    with path.open(newline='',encoding='utf-8') as f:
        return list(csv.DictReader(f))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source-dir',default='outputs/m6_alert_strategy_seed5632026')
    parser.add_argument('--out-dir',default='outputs/m6_alert_figures')
    args=parser.parse_args()
    src=Path(args.source_dir)
    out=Path(args.out_dir)
    sums=read_rows(src/'strategy_summary.csv')
    group=read_rows(src/'strategy_by_group.csv')
    label={'A_original':'A · Original (24h)','B_72h':'B · 72h interval','C_pattern':'C · Pattern-based'}
    names=[s['policy'] for s in sums]
    assert names==['A_original','B_72h','C_pattern']
    out.mkdir(parents=True,exist_ok=True)
    fig,ax=plt.subplots(figsize=(8.4,4.6))
    bp=[int(s['bp_pushes']) for s in sums]
    nonbp=[int(s['nonbp_pushed_unchanged']) for s in sums]
    bars=ax.bar([label[n] for n in names],bp,label='BP-01 messages')
    ax.bar([label[n] for n in names],nonbp,bottom=bp,label='All other messages (fixed)')
    for rect,b,o in zip(bars,bp,nonbp):
        ax.text(rect.get_x()+rect.get_width()/2,b+o+11,str(b+o),ha='center',va='bottom',fontsize=10)
        ax.text(rect.get_x()+rect.get_width()/2,b/2,str(b),ha='center',va='center',fontsize=10)
    ax.set_ylabel('Simulated messages over 30 days')
    ax.set_ylim(0,max(x+y for x,y in zip(bp,nonbp))*1.16)
    ax.set_title('Figure M6-1. Alert output under alternative BP notification policies')
    ax.legend(loc='upper right')
    fig.text(.07,.015,'Same 30 synthetic people. Non-BP outputs frozen; fewer messages ≠ clinical benefit.',fontsize=8)
    fig.tight_layout(rect=(0,0.045,1,1))
    fig.savefig(out/'figure_m6_1_policy_pushes.png',dpi=180)
    plt.close(fig)

    groups=['standard','healthy','complex','very_complex']
    count_by={(r['policy'],r['health_group']):float(r['bp_pushes_per_patient_day'])*30 for r in group}
    fig,ax=plt.subplots(figsize=(8.8,4.9))
    locations=range(len(groups))
    width=.24
    for j,name in enumerate(names):
        ax.bar([i+(j-1)*width for i in locations],
               [count_by[name,g] for g in groups],width=width,label=label[name])
    ax.set_xticks(list(locations),['Standard (<65)','Healthy older','Complex older','Very complex'])
    ax.set_ylabel('Average BP-01 pushes per patient / 30 days')
    ax.set_title('Figure M6-2. Alert burden by synthetic health-status group')
    ax.legend(loc='upper right')
    fig.text(.07,.015,'Observational simulation; groups contain 3, 10, 11 and 6 individuals.',fontsize=8)
    fig.tight_layout(rect=(0,0.045,1,1))
    fig.savefig(out/'figure_m6_2_by_group.png',dpi=180)
    plt.close(fig)

    sensitivity=read_rows(src/'strategy_sensitivity.csv')
    fig,ax=plt.subplots(figsize=(8.7,4.6))
    entries=[('A: Original',bp[0]),('B: 72h',bp[1]),('C: Pattern',bp[2])] +[(r['variant'],int(r['bp_pushes'])) for r in sensitivity]
    ax.barh([k for k,v in entries][::-1],[v for k,v in entries][::-1])
    ax.set_xlabel('BP-01 messages across the fixed 30-day cohort')
    ax.set_title('Figure M6-3. Sensitivity to notification-policy parameters')
    ax.set_xlim(0,max(v for _,v in entries)*1.18)
    for i,(key,val) in enumerate(entries[::-1]):
        ax.text(val+6,i,str(val),va='center',fontsize=9)
    fig.text(.08,.015,'These parameters are research assumptions, not endorsed medical schedules.',fontsize=8)
    fig.tight_layout(rect=(0,0.05,1,1))
    fig.savefig(out/'figure_m6_3_policy_sensitivity.png',dpi=180)
    plt.close(fig)
    print('Three M6 figures saved to:',out)


if __name__=='__main__': main()
