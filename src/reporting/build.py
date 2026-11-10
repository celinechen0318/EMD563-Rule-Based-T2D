"""Milestone 05 reporting on M4 outputs; does not run or modify clinical rules.

Inputs are verified against the M4 checksum manifest. All charts and statements
are *synthetic software implementation outputs*, not evidence of patient benefit.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

REQUIRED = ('summary.json', 'revised_reading_audit.csv', 'paired_legacy_comparison.csv',
            'independent_case_results.csv', 'sensitivity_summary.csv',
            'injected_scenario_audit.csv')


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_csv(path: Path) -> list[dict[str,str]]:
    with path.open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def checked_inputs(source: Path) -> tuple[dict, dict[str,list[dict[str,str]]]]:
    manifest = json.loads((source / 'manifest.json').read_text())
    for name in REQUIRED:
        expected = manifest['files_sha256'].get(name)
        if not expected or digest((source / name).read_bytes()) != expected:
            raise ValueError(f'M4 source checksum failed: {name}')
    summary = json.loads((source / 'summary.json').read_text())
    tables = {name: read_csv(source / name) for name in REQUIRED if name.endswith('.csv')}
    a, b = tables['revised_reading_audit.csv'], tables['paired_legacy_comparison.csv']
    c, v = tables['sensitivity_summary.csv'], tables['independent_case_results.csv']
    ns = summary['new_rule_summary']
    ps = summary['paired_legacy_comparison']
    if len(a) != ns['readings'] or len(b) != ps['matched_readings'] or len(v) != summary['case_verification']['cases']:
        raise ValueError('M4 source counts differ from row-level CSV')
    if any(i['pass'] != '1' for i in v) or len(v) != summary['case_verification']['passed']:
        raise ValueError('One or more independent scenarios did not pass')
    if sum(int(r['pushed_count']) for r in a) != ns['pushed_messages']:
        raise ValueError('Mismatch in full-cohort pushed-message count')
    if sum(int(r['decision_count']) for r in a) != ns['decision_records']:
        raise ValueError('Mismatch in full-cohort decision count')
    if sum(int(r['legacy_alert_count']) for r in b) != ps['legacy_messages']:
        raise ValueError('Mismatch in paired legacy-message count')
    if sum(int(r['revised_pushed_count']) for r in b) != ps['revised_pushed_messages']:
        raise ValueError('Mismatch in paired revised-message count')
    if len(a) != len(b) + sum(ps['excluded_readings'].values()):
        raise ValueError('Paired exclusion counts do not reconcile')
    if len(c) != summary['sensitivity_runs']:
        raise ValueError('Sensitivity row count does not reconcile')
    # Ensure the matched new-system reading outputs match the full-cohort audit.
    by_id = {r['reading_id']: r for r in a}
    if len(by_id) != len(a) or len(set(r['reading_id'] for r in b)) != len(b):
        raise ValueError('Duplicate reading IDs')
    for r in b:
        original = by_id.get(r['reading_id'])
        if original is None or original['glucose_mg_dl'] != r['glucose_mg_dl'] or int(original['pushed_count']) != int(r['revised_pushed_count']):
            raise ValueError('Paired reading does not match cohort audit')
    return summary, tables


def build_metrics(summary: dict, tables: dict[str,list[dict]]) -> dict:
    ns, ps = summary['new_rule_summary'], summary['paired_legacy_comparison']
    pushed = Counter(rule for row in tables['revised_reading_audit.csv']
                     for rule in row['pushed_rule_ids'].split(';') if rule)
    if sum(pushed.values()) != ns['pushed_messages']:
        raise ValueError('Per-rule pushes do not add up')
    bp = pushed['BP-01']
    return {
        'evaluation_version': summary['evaluation_version'],
        'source_rule_version': summary['rule_version'],
        'scope': 'Preliminary descriptive software evaluation using entirely synthetic inputs',
        'independent_cases_passed': summary['case_verification']['passed'],
        'independent_cases_total': summary['case_verification']['cases'],
        'patients': ns['patients'], 'readings': ns['readings'], 'patient_days': ns['patient_days'],
        'decision_records': ns['decision_records'],
        'pushes': ns['pushed_messages'], 'logged': ns['status_counts']['logged'],
        'suppressed': ns['status_counts']['suppressed'],
        'mean_pushes_per_patient_day': ns['pushed_per_patient_day_mean'],
        'p95_pushes_per_patient_day': ns['pushed_per_patient_day_p95'],
        'pushed_rules': dict(sorted(pushed.items())),
        'bp_pushes': bp, 'bp_share_of_pushes_pct': round(bp / ns['pushed_messages'] * 100, 1),
        'glucose_under_70': ns['low_glucose_readings_under_70'],
        'low_with_safety_push': ns['low_glucose_readings_with_safety_push'],
        'nonlow_with_low_rule_push': ns['nonlow_glucose_with_low_rule_push'],
        'over_250': ns['over_250_readings'],
        'over_250_with_exercise_push': ns['over_250_with_exercise_push'],
        'matched_readings': ps['matched_readings'],
        'matched_excluded': sum(ps['excluded_readings'].values()),
        'matched_share_pct': round(100 * ps['matched_readings'] / ps['all_input_readings'], 1),
        'paired_legacy_messages': ps['legacy_messages'],
        'paired_new_messages': ps['revised_pushed_messages'],
        'legacy_per_100': ps['legacy_messages_per_100_readings'],
        'new_per_100': ps['revised_messages_per_100_readings'],
        'legacy_nonlow_low_alerts': ps['legacy_low_alert_with_glucose_at_least_70'],
        'new_nonlow_low_alerts': ps['revised_low_alert_with_glucose_at_least_70'],
        'legacy_over250_walk': ps['legacy_over250_with_walk_prompt'],
        'new_over250_walk': ps['revised_over250_with_exercise_prompt'],
        'sensitivity_pushes': {r['scenario']:int(r['pushed_messages'])
                               for r in tables['sensitivity_summary.csv']},
        'interpretation_warning': ('The legacy adapter is lossy, 34% of readings are outside the paired scope, '
          'and the systems support different reminders. Alert-count differences are not evidence of improved '
          'clinical care, cognitive load, readability or adherence. The synthetic generator is not empirically calibrated.'),
    }


def plot_rule_counts(metrics: dict, path: Path) -> None:
    counts = sorted(metrics['pushed_rules'].items(), key=lambda x:x[1])
    fig, ax = plt.subplots(figsize=(8.5,4.4))
    ax.barh([a for a,b in counts], [b for a,b in counts])
    ax.set_xlabel('Pushed messages (30 patients × 30 days)')
    ax.set_title('Figure 1. Distribution of rule-based messages in the synthetic cohort',pad=13)
    ax.set_xlim(0,max(v for k,v in counts)*1.13)
    for j,(label,count) in enumerate(counts):ax.text(count+5,j,str(count),va='center',fontsize=9)
    ax.text(0,-0.22,f"BP-01 accounts for {metrics['bp_share_of_pushes_pct']}% of pushes; simulation assumptions strongly influence burden.",
            transform=ax.transAxes,fontsize=8)
    fig.tight_layout(); fig.savefig(path,dpi=180); plt.close(fig)


def plot_paired(metrics: dict, path: Path) -> None:
    fig,ax=plt.subplots(figsize=(8,4.2))
    names=['Legacy','Revised']
    vals=[metrics['legacy_per_100'],metrics['new_per_100']]
    ax.bar(names,vals,width=0.55)
    ax.set_ylabel('Messages per 100 eligible readings')
    ax.set_ylim(0,max(vals)*1.25)
    ax.set_title('Figure 2. Paired software-output comparison (n=1,782 readings)',pad=13)
    for i,v in enumerate(vals):ax.text(i,v+1.0,f'{v:.2f}',ha='center',fontsize=12)
    fig.text(.09,.02,'Descriptive only: different rule coverage/eligibility; not a clinical effectiveness comparison.',fontsize=8)
    fig.tight_layout(rect=[0,.05,1,1]);fig.savefig(path,dpi=180);plt.close(fig)


def plot_sensitivity(metrics: dict,path:Path) -> None:
    d=metrics['sensitivity_pushes']
    alias={'baseline':'Baseline','alternative_seed_21':'Seed 21',
           'alternative_seed_99':'Seed 99','without_injected_cases':'No injections',
           'higher_missingness':'Higher missingness', 'alternative_group_mix':'Different mix'}
    fig,ax=plt.subplots(figsize=(9,4.35))
    lab=[alias.get(i,i) for i in d];val=list(d.values())
    bars=ax.bar(range(len(lab)),val)
    ax.set_xticks(range(len(lab)),lab,rotation=24,ha='right')
    ax.set_ylabel('Pushed messages per 2,700 synthetic readings')
    ax.set_ylim(0,max(val)*1.16)
    ax.set_title('Figure 3. Sensitivity to synthetic cohort assumptions (six configurations)',pad=13)
    for b,v in zip(bars,val):ax.text(b.get_x()+b.get_width()/2,v+10,str(v),ha='center',fontsize=9)
    fig.tight_layout();fig.savefig(path,dpi=180);plt.close(fig)


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open('w', newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def generate(source: Path, out_dir: Path) -> dict:
    """Verify read-only M4 sources then atomically install a new, idempotent M5 output dir."""
    source,out_dir=Path(source),Path(out_dir)
    s,t=checked_inputs(source);m=build_metrics(s,t)
    out_dir.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='m5_',dir=out_dir.parent) as tmp:
        p=Path(tmp)
        (p/'reporting_summary.json').write_text(json.dumps(m,indent=2,ensure_ascii=False,sort_keys=True)+'\n',encoding='utf-8')
        write_csv(p/'table1_full_cohort.csv',[
          {'measure':'Synthetic patients','value':m['patients'],'denominator':'patients'},
          {'measure':'Synthetic readings','value':m['readings'],'denominator':'readings'},
          {'measure':'Decisions (all statuses)','value':m['decision_records'],'denominator':'decision records'},
          {'measure':'Pushed messages','value':m['pushes'],'denominator':'messages'},
          {'measure':'Logged decisions','value':m['logged'],'denominator':'decisions'},
          {'measure':'Suppressed decisions','value':m['suppressed'],'denominator':'decisions'},
          {'measure':'Mean pushed per patient-day','value':m['mean_pushes_per_patient_day'],'denominator':'900 patient-days'},
          {'measure':'BP-01 share of pushed messages (%)','value':m['bp_share_of_pushes_pct'],'denominator':f"{m['pushes']} pushes"},
          {'measure':'Blood glucose <70 with safety push','value':f"{m['low_with_safety_push']}/{m['glucose_under_70']}",'denominator':'synthetic low readings'},
        ])
        write_csv(p/'table2_paired_scope.csv',[
          {'measure':'Eligible matched readings','legacy':m['matched_readings'],'revised':m['matched_readings'],'note':'same readings'},
          {'measure':'Total messages','legacy':m['paired_legacy_messages'],'revised':m['paired_new_messages'],'note':'different rule coverage'},
          {'measure':'Messages per 100 eligible readings','legacy':m['legacy_per_100'],'revised':m['new_per_100'],'note':'software outputs'},
          {'measure':'Nonlow glucose with low alert','legacy':m['legacy_nonlow_low_alerts'],'revised':m['new_nonlow_low_alerts'],'note':'glucose ≥70 mg/dL'},
          {'measure':'Over-250 reading with exercise prompt','legacy':m['legacy_over250_walk'],'revised':m['new_over250_walk'],'note':'glucose >250 mg/dL'},
        ])
        plot_rule_counts(m,p/'figure1_rule_pushes.png')
        plot_paired(m,p/'figure2_paired_messages.png')
        plot_sensitivity(m,p/'figure3_sensitivity.png')
        files=sorted(f for f in p.iterdir() if f.is_file())
        (p/'manifest.json').write_text(json.dumps({'reporting_version':'m5-v1',
           'source_manifest_sha256':digest((source/'manifest.json').read_bytes()),
           'files_sha256':{f.name:digest(f.read_bytes()) for f in files}},indent=2,sort_keys=True)+'\n')
        if out_dir.exists():
            originals={f.relative_to(p):digest(f.read_bytes()) for f in p.iterdir() if f.is_file()}
            existing={f.relative_to(out_dir):digest(f.read_bytes()) for f in out_dir.iterdir() if f.is_file()}
            if originals != existing:
                raise FileExistsError('Output dir exists with differing contents; choose another --out-dir')
        else:
            os.replace(p,out_dir)
    return m
