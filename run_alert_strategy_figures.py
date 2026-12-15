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


def publication_figures(sums, group, sensitivity, out, dpi):
    groups = ['standard', 'healthy', 'complex', 'very_complex']
    baseline = {r['health_group']: r for r in group if r['policy'] == 'A_original'}
    high = [int(baseline[g]['above_target']) for g in groups]
    total = [int(baseline[g]['bp_measurements']) for g in groups]
    rates = [100 * n / d for n, d in zip(high, total)]
    policies = {r['policy']: r for r in sums}
    assert sum(total) == int(policies['A_original']['bp_measurements'])
    assert sum(high) == int(policies['A_original']['above_target_measurements'])

    # Figure 1: above-target readings, not notification counts.
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    bars = ax.bar(range(4), rates, width=.58,
                  color=['#b8bdc2', '#a4a9ae', '#50565c', '#858a90'], zorder=3)
    for bar, n, d, rate in zip(bars, high, total, rates):
        ax.annotate(f'{rate:.1f}% ({n}/{d})',
                    (bar.get_x() + bar.get_width()/2, rate),
                    xytext=(0, 5), textcoords='offset points',
                    ha='center', va='bottom', fontsize=10)
    ax.set_xticks(range(4), ['Standard', 'Healthy', 'Complex', 'Very complex'])
    ax.set_ylabel('Above-target BP readings (%)')
    ax.set_ylim(0, 105)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.grid(axis='y', color='#e8e8e8', linewidth=.7)
    ax.spines[['top', 'right']].set_visible(False)
    fig.tight_layout()
    fig.savefig(out/'Figure_1.png', dpi=dpi, facecolor='white')
    plt.close(fig)

    # Figure 2: notification volume and episode coverage.
    variants = {r['variant']: r for r in sensitivity}
    episodes = int(policies['A_original']['bp_episodes'])
    assert episodes > 0
    assert all(int(r['bp_episodes']) == episodes for r in sums)

    def point(row, coverage_key):
        return int(row['bp_pushes']), 100 * int(row[coverage_key]) / episodes

    main_key = 'bp_episodes_with_at_least_one_push'
    variant_key = 'bp_episodes_notified'
    a = point(policies['A_original'], main_key)
    b = [point(variants['B_48h'], variant_key),
         point(policies['B_72h'], main_key),
         point(variants['B_96h'], variant_key),
         point(variants['B_168h'], variant_key)]
    c = [point(variants['C_followup_10d'], variant_key),
         point(policies['C_pattern'], main_key),
         point(variants['C_followup_5d'], variant_key)]
    assert all(point(variants[v], variant_key) == c[1]
               for v in ['C_confirm_2of7', 'C_confirm_4of7'])

    fig, ax = plt.subplots(figsize=(7.8, 4.4))
    ax.scatter(*a, marker='D', s=48, color='#262626', label='A · Original', zorder=3)
    ax.scatter(*zip(*b), marker='o', s=44, color='#555b61', label='B · Fixed interval', zorder=3)
    ax.scatter(*zip(*c), marker='s', s=44, color='#969da3', label='C · Episode based', zorder=3)
    labels = [(a, 'A 24h', (0, -14)),
              (b[0], 'B 48h', (0, 10)),
              (b[1], 'B 72h', (0, -14)),
              (b[2], 'B 96h', (9, 0)),
              (b[3], 'B 168h', (9, 0)),
              (c[0], 'C 10d', (-5, -17)),
              (c[1], 'C 7d*', (0, 10)),
              (c[2], 'C 5d', (10, -17))]
    for (x, y), text, offset in labels:
        ax.annotate(text, (x, y), xytext=offset, textcoords='offset points',
                    ha='left' if text in ('B 96h', 'B 168h') else 'center',
                    va='center', fontsize=9)
    ax.set_xlabel('BP-01 notifications over 30 days')
    ax.set_ylabel('Algorithm-defined episodes notified (%)')
    ax.set_xlim(65, max(a[0], *(p[0] for p in b+c)) + 45)
    ax.set_ylim(76, 107)
    ax.set_yticks([80, 85, 90, 95, 100])
    ax.set_yticklabels(['80%', '85%', '90%', '95%', '100%'])
    ax.grid(color='#e8e8e8', linewidth=.7)
    ax.spines[['top', 'right']].set_visible(False)
    ax.legend(loc='lower right', frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out/'Figure_2.png', dpi=dpi, facecolor='white')
    plt.close(fig)
    print('Publication figures saved to:', out)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source-dir',default='outputs/m6_alert_strategy_seed5632026')
    parser.add_argument('--out-dir',default='outputs/m6_alert_figures')
    parser.add_argument('--publication-dpi',type=int,default=600)
    args=parser.parse_args()
    if args.publication_dpi <= 0:
        parser.error('--publication-dpi must be positive')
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
    publication_figures(sums, group, sensitivity, out, args.publication_dpi)


if __name__=='__main__': main()
