"""M6: transparent, *non-clinical* BP-01 notification-policy shadow replay.

Input is the frozen M3 synthetic cohort and M4 engine output. Clinical trigger
and every non-BP decision are held constant. We do not write to the database
or change guidelines, rule thresholds, generator, or previous study outputs.

Policies and BP-specific scheduling thresholds are research assumptions, not
medical recommendations. The study contains no validated urgent-BP escalation.
"""
from __future__ import annotations

import csv
import io
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, date
from hashlib import sha256
from pathlib import Path
from statistics import median
from typing import Any

from src.evaluation.bp_diagnostic import diagnose

VERSION = 'bp-alert-strategies-m6-v1'
SAFETY_RULES = {'SAF-01','SAF-02','SAF-03','SAF-04','GLU-02'}
STANDARD_POLICIES = {
    'A_original': {'kind': 'original'},
    'B_72h': {'kind': 'frequency', 'min_hours': 72},
    'C_pattern': {'kind': 'pattern', 'lookback_days': 7,
                  'min_high_days': 3, 'followup_days': 7,
                  'reset_normal_days': 2},
}


def _csv_read(path: Path) -> list[dict[str,str]]:
    with path.open(newline='',encoding='utf-8') as f:
        return list(csv.DictReader(f))


def _csv_bytes(rows: list[dict], fields: list[str]) -> bytes:
    stream=io.StringIO(newline='')
    writer=csv.DictWriter(stream,fieldnames=fields,lineterminator='\n', extrasaction='raise')
    writer.writeheader(); writer.writerows(rows)
    return stream.getvalue().encode('utf-8')


def _json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8')


def _rule_ids(text: str) -> set[str]:
    return set(filter(None,text.split(';')))


def _verify_manifest(folder: Path, names: tuple[str,...]):
    manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    for name in names:
        expected=manifest['files_sha256'].get(name)
        if not expected or sha256((folder/name).read_bytes()).hexdigest()!=expected:
            raise ValueError(f'Source file failed SHA-256 provenance check: {folder/name}')


def _load_sources(m3_dir: Path, m4_dir: Path):
    # Independently verify the previously published input hashes first.
    _verify_manifest(m3_dir,('readings.csv','scenario_labels.csv'))
    _verify_manifest(m4_dir,('revised_reading_audit.csv','summary.json'))
    diagnostic,_,bp_rows=diagnose(m3_dir,m4_dir)
    m4=_csv_read(m4_dir/'revised_reading_audit.csv')
    m4_by_id={r['reading_id']:r for r in m4}
    if len(m4_by_id)!=len(m4) or len(m4)!=2700:
        raise ValueError('Unexpected baseline audit row count or duplicate ID')
    if diagnostic['status_counts']['pushed']!=629 or diagnostic['bp_over_target_measurements']!=634:
        raise ValueError('Expected frozen BP baseline has changed; review before continuing')
    for row in bp_rows:
        a=m4_by_id[row['reading_id']]
        if (a['patient_id'],a['timestamp'],a['health_group'])!=(row['patient_id'],row['timestamp'],row['health_group']):
            raise ValueError('BP audit / M4 cohort identifiers mismatch')
        if row['bp01_status']=='suppressed' and not (_rule_ids(a['pushed_rule_ids']) & SAFETY_RULES):
            raise ValueError('Suppressed BP case requires an explicit safety alert for this comparison')
        if row['bp01_status']=='logged' and row['above_target'] is False:
            raise ValueError('Logged BP without trigger')
    baseline_total=sum(int(a['pushed_count']) for a in m4)
    baseline_nonbp=sum(len(_rule_ids(a['pushed_rule_ids'])-{'BP-01'}) for a in m4)
    if baseline_total != 841 or baseline_nonbp!=212:
        raise ValueError('Frozen M4 totals changed unexpectedly')
    return diagnostic,bp_rows,m4,m4_by_id,baseline_nonbp


def _episode_assignments(records: list[dict], reset_normal_days: int=2):
    """Episodes are descriptive segments; only distinct consecutive normal BP dates reset.

    A repeat high on the same date does not count as independent confirmation.
    """
    episode=0
    active=False
    normal_days=0
    latest_normal: date | None=None
    tagged=[]
    for r in records:
        day=datetime.fromisoformat(r['timestamp']).date()
        if r['above_target']:
            if not active:
                episode+=1
                active=True
            normal_days=0
            latest_normal=None
            tagged.append((r,episode))
        else:
            if active and day!=latest_normal:
                normal_days+=1
                latest_normal=day
            if normal_days>=reset_normal_days:
                active=False
                normal_days=0
                latest_normal=None
            tagged.append((r,0))
    return tagged


def replay_policy(bp_rows: list[dict], audit_by_id: dict[str,dict], name: str, cfg: dict):
    """Replay *only* delivery of BP-01 on original eligible readings.

    Previously safety-suppressed BP remains suppressed; other rule outputs are
    never altered. Normal records and all events are retained in audit output.
    """
    grouped: dict[str,list[dict]] = defaultdict(list)
    for row in bp_rows:
        grouped[row['patient_id']].append(row)
    outcomes=[]
    for pid,rs in sorted(grouped.items()):
        rs.sort(key=lambda r:(r['timestamp'],r['reading_id']))
        tagged=_episode_assignments(rs, cfg.get('reset_normal_days',2))
        last_sent: datetime|None=None
        last_by_episode={}
        recent_high: list[date]=[]
        last_episode=0
        for r,ep in tagged:
            t=datetime.fromisoformat(r['timestamp'])
            day=t.date()
            # Normal readings do not interrupt a still-active episode; only a
            # *new* elevated episode (after two normal measured dates) resets history.
            if r['above_target'] and ep != last_episode:
                recent_high=[]
                last_episode=ep
            if r['above_target'] and day not in recent_high:
                recent_high.append(day)
            if r['above_target']:
                recent_high=[d for d in recent_high if timedelta(days=0)<= day-d < timedelta(days=cfg.get('lookback_days',7))]
            original=r['bp01_status']
            if not r['above_target']:
                new_status,reason,phase='not_triggered','in_range','none'
            elif original=='suppressed':
                new_status,reason,phase='suppressed','original_safety_priority','none'
            elif cfg['kind']=='original':
                new_status=original
                reason={'pushed':'original_push','logged':'original_cooldown'}[original]
                phase='original' if new_status=='pushed' else 'none'
            elif cfg['kind']=='frequency':
                gap=timedelta(hours=cfg['min_hours'])
                if last_sent is None or t-last_sent>=gap:
                    new_status,reason,phase='pushed','frequency_gap_met','ordinary'
                else:
                    new_status,reason,phase='logged','frequency_cooldown','none'
            elif cfg['kind']=='pattern':
                earlier_in_ep=last_by_episode.get(ep)
                if earlier_in_ep is None:
                    # First eligible above-target reading in an episode.
                    new_status,reason,phase='pushed','first_episode_alert','initial'
                elif len(recent_high) < cfg['min_high_days']:
                    new_status,reason,phase='logged','insufficient_distinct_high_days','none'
                elif t-earlier_in_ep < timedelta(days=cfg['followup_days']):
                    new_status,reason,phase='logged','followup_wait','none'
                else:
                    new_status,reason,phase='pushed','persistent_pattern_followup','followup'
            else:
                raise ValueError('Unknown policy type')
            if new_status=='pushed':
                # Original candidate has at most 2 non-BP messages per reading.
                existing=audit_by_id[r['reading_id']]
                non_bp=_rule_ids(existing['pushed_rule_ids'])-{'BP-01'}
                if len(non_bp)>=2 or non_bp & SAFETY_RULES:
                    raise ValueError(f'Candidate conflicts with fixed baseline priority/limit at {r["reading_id"]}')
                last_sent=t
                if cfg['kind']=='pattern':
                    last_by_episode[ep]=t
            outcomes.append(dict(policy=name, reading_id=r['reading_id'],patient_id=pid,
                                 health_group=r['health_group'],timestamp=r['timestamp'],
                                 systolic=r['systolic'],diastolic=r['diastolic'],
                                 above_target=int(r['above_target']),
                                 episode_id=(f'{pid}-E{ep:02d}' if ep else ''),
                                 original_status=original,policy_status=new_status,
                                 reason_code=reason,notification_type=phase,
                                 distinct_high_days_7d=(len(recent_high) if r['above_target'] else 0)))
    return outcomes


def _stats_for_policy(rows: list[dict], m4: list[dict], non_bp_total: int, name: str, *, expected_patients: int=30, days: int=30):
    bp_pushed=[r for r in rows if r['policy_status']=='pushed']
    pushed_ids={r['reading_id'] for r in bp_pushed}
    bp_reads=[r for r in rows if r['above_target']]
    groups=defaultdict(list)
    by_patient=defaultdict(list)
    for r in rows:
        groups[r['health_group']].append(r)
        by_patient[r['patient_id']].append(r)
    if len(by_patient)!=expected_patients:
        raise ValueError('Patient count changed in policy replay')
    all_episodes={r['episode_id'] for r in bp_reads}
    notified_episodes={r['episode_id'] for r in bp_pushed}
    day_sets={pid:{datetime.fromisoformat(r['timestamp']).date() for r in rs if r['policy_status']=='pushed'}
              for pid,rs in by_patient.items()}
    daily={}
    for a in m4:
        key=(a['patient_id'],a['timestamp'][:10])
        if key not in daily: daily[key]=0
        daily[key]+=len(_rule_ids(a['pushed_rule_ids'])-{'BP-01'})
        if a['reading_id'] in pushed_ids: daily[key]+=1
    if len(daily)!=expected_patients*days:
        raise ValueError('Missing patient-day in source audit')
    high_days_by_patient=defaultdict(set)
    for r in bp_reads: high_days_by_patient[r['patient_id']].add(r['timestamp'][:10])
    group_rows=[]
    patient_rows=[]
    for pid,rs in sorted(by_patient.items()):
        pushes=sum(r['policy_status']=='pushed' for r in rs)
        patient_rows.append(dict(policy=name,patient_id=pid,health_group=rs[0]['health_group'],
                                 bp_readings=len(rs),above_target_readings=sum(r['above_target'] for r in rs),
                                 bp_pushes=pushes,days_with_bp_push=len(day_sets[pid]),
                                 episode_count=len({r['episode_id'] for r in rs if r['above_target']}),
                                 episodes_notified=len({r['episode_id'] for r in rs if r['policy_status']=='pushed'})))
    for group,rs in sorted(groups.items()):
        gr_patients={r['patient_id'] for r in rs}
        group_rows.append(dict(policy=name,health_group=group,patients=len(gr_patients),
                               bp_measurements=len(rs),above_target=sum(r['above_target'] for r in rs),
                               bp_pushes=sum(r['policy_status']=='pushed' for r in rs),
                               patient_days=len(gr_patients)*days,
                               bp_pushes_per_patient_day=round(sum(r['policy_status']=='pushed' for r in rs)/(len(gr_patients)*days),4)))
    vals=[x['bp_pushes'] for x in patient_rows]
    alert_times=[]
    episode_first={}
    for r in sorted(bp_reads,key=lambda a:a['timestamp']):
        episode_first.setdefault(r['episode_id'],datetime.fromisoformat(r['timestamp']))
    for ep in notified_episodes:
        first_sent=min(datetime.fromisoformat(r['timestamp']) for r in bp_pushed if r['episode_id']==ep)
        alert_times.append(round((first_sent-episode_first[ep]).total_seconds()/86400,2))
    s={
        'policy':name,'patients':len(by_patient),'patient_days':len(daily),
        'bp_measurements':len(rows),'above_target_measurements':len(bp_reads),
        'bp_pushes':len(bp_pushed),'bp_logged':sum(r['policy_status']=='logged' for r in rows),
        'bp_priority_suppressed':sum(r['policy_status']=='suppressed' for r in rows),
        'bp_distinct_days_pushed':sum(len(days_set) for days_set in day_sets.values()),
        'bp_episodes':len(all_episodes),'bp_episodes_with_at_least_one_push':len(notified_episodes),
        'bp_repeat_pushes_within_episode':len(bp_pushed)-len(notified_episodes),
        'bp_unalerted_episodes':len(all_episodes-notified_episodes),
        'mean_first_alert_lag_days':round(sum(alert_times)/len(alert_times),3) if alert_times else None,
        'bp_pushes_per_patient_day':round(len(bp_pushed)/len(daily),4),
        'total_pushes_including_fixed_nonbp':len(bp_pushed)+non_bp_total,
        'all_message_pushes_per_patient_day':round((len(bp_pushed)+non_bp_total)/len(daily),4),
        'nonbp_pushed_unchanged':non_bp_total,
        'median_bp_pushes_per_patient':median(vals),
        'max_bp_pushes_per_patient':max(vals),
        'patients_with_25_or_more_bp_pushes':sum(v>=25 for v in vals),
        'patients_with_bp_elevation_but_no_push':sum(x['bp_pushes']==0 and x['above_target_readings']>0 for x in patient_rows),
        'days_with_any_message_push':sum(x>0 for x in daily.values()),
        'baseline_priority_suppression_preserved':True,
        'model_scope':'research notification shadow-replay, not clinical safety/efficacy assessment'
    }
    return s,patient_rows,group_rows


def evaluate_strategies(m3_dir, m4_dir, policy_configs=None):
    m3_dir,m4_dir=Path(m3_dir),Path(m4_dir)
    diagnostic,bp_rows,m4,by_id,non_bp_total=_load_sources(m3_dir,m4_dir)
    configs=STANDARD_POLICIES if policy_configs is None else policy_configs
    audits=[]; summaries=[]; patient_rows=[]; group_rows=[]
    safety_count=sum(len(_rule_ids(r['pushed_rule_ids']) & SAFETY_RULES) for r in m4)
    for name,cfg in configs.items():
        rows=replay_policy(bp_rows,by_id,name,cfg)
        s,p,g=_stats_for_policy(rows,m4,non_bp_total,name)
        s['fixed_high_priority_glucose_or_symptom_alerts']=safety_count
        audits.extend(rows); summaries.append(s);patient_rows.extend(p);group_rows.extend(g)
    base=next((x for x in summaries if x['policy']=='A_original'),None)
    if base and (base['bp_pushes']!=629 or base['total_pushes_including_fixed_nonbp']!=841):
        raise ValueError('Original-policy replay does not match frozen M4 output')
    # Cross-policy invariant: each BP observation appears once per policy.
    for name in configs:
        policy_rows=[r for r in audits if r['policy']==name]
        if len(policy_rows)!=len(bp_rows) or len({r['reading_id'] for r in policy_rows})!=len(bp_rows):
            raise ValueError('Missing/duplicated BP observations during replay')
        if {r['reading_id'] for r in policy_rows if r['policy_status']=='suppressed'}!=\
           {r['reading_id'] for r in bp_rows if r['bp01_status']=='suppressed'}:
            raise ValueError('Policy altered protected BP suppression')
    # Sensitivity is about *notification-design assumptions* on identical
    # readings/thresholds. Not about medical correctness or patient outcomes.
    candidates=[
        ('B_48h',{'kind':'frequency','min_hours':48}),
        ('B_96h',{'kind':'frequency','min_hours':96}),
        ('B_168h',{'kind':'frequency','min_hours':168}),
        ('C_followup_5d',{'kind':'pattern','lookback_days':7,'min_high_days':3,'followup_days':5,'reset_normal_days':2}),
        ('C_followup_10d',{'kind':'pattern','lookback_days':7,'min_high_days':3,'followup_days':10,'reset_normal_days':2}),
        ('C_confirm_2of7',{'kind':'pattern','lookback_days':7,'min_high_days':2,'followup_days':7,'reset_normal_days':2}),
        ('C_confirm_4of7',{'kind':'pattern','lookback_days':7,'min_high_days':4,'followup_days':7,'reset_normal_days':2}),
    ]
    sensitivity=[]
    for name,cfg in candidates:
        tmp=replay_policy(bp_rows,by_id,name,cfg)
        metrics,_,_=_stats_for_policy(tmp,m4,non_bp_total,name)
        sensitivity.append({'variant':name,'kind':cfg['kind'],
                            'min_hours':cfg.get('min_hours',''),
                            'lookback_days':cfg.get('lookback_days',''),
                            'min_high_days':cfg.get('min_high_days',''),
                            'followup_days':cfg.get('followup_days',''),
                            'reset_normal_days':cfg.get('reset_normal_days',''),
                            'bp_pushes':metrics['bp_pushes'],
                            'bp_episodes_notified':metrics['bp_episodes_with_at_least_one_push'],
                            'total_pushes':metrics['total_pushes_including_fixed_nonbp']})
    metadata={
        'version':VERSION,
        'research_only':True,
        'inputs':{'m3_dir':str(m3_dir),'m4_dir':str(m4_dir)},
        'source_sha256':diagnostic['source_files_sha256'],
        'frozen_source_counts':{'readings':len(m4),'bp_measurements':len(bp_rows),
                                'bp_above_target':634,'bp_pushes':629,
                                'all_pushes':841,'non_bp_pushes':non_bp_total,
                                'fixed_high_priority_glucose_or_symptom_alerts':safety_count},
        'policies':configs,
        'interpretation':[
            'Same frozen 30-person, 30-day synthetic cohort; original BP thresholds not modified.',
            'A reproduces historical BP-01 statuses; B and C re-evaluate BP notification delivery on every above-target measurement.',
            'Original higher-priority safety suppressions and all non-BP decisions are held fixed.',
            'B is a hypothetical 72-hour cooldown; C sends one episode-initial message and periodic follow-ups only when at least 3 distinct above-target measurement dates occur within 7 days, with a 7-day gap. Two successive normal-measurement dates reset an episode.',
            'A 30-day synthetic replay cannot establish whether fewer reminders are clinically safe, actionable, or reduce real patient cognitive burden.',
            'No urgent hypertensive-crisis safety rules or associated symptom triage are implemented/validated. No patient-facing deployment of B or C is supported.',
            'Because non-BP decisions are frozen, the shadow comparison is not a fully integrated re-run of the clinical engine.',
        ]
    }
    return {'meta':metadata,'summaries':summaries,'by_patient':patient_rows,
            'by_group':group_rows,'reading_audit':audits, 'sensitivity':sensitivity}


def _make_report(results: dict) -> str:
    s={r['policy']:r for r in results['summaries']}
    a,b,c=[s[x] for x in ('A_original','B_72h','C_pattern')]
    pct=lambda x: round(x/a['bp_pushes']*100,1)
    sens='\n'.join(f"| {x['variant']} | {x['bp_pushes']} | {x['bp_episodes_notified']} |" for x in results['sensitivity'])
    return f'''# Milestone 06: BP-01 notification strategy comparison (research-only)

## Design

Prespecified A/B/C notification policies were replayed on the **same frozen 30-person, 30-day, synthetic cohort**, with 901 BP measurements and 634 BP observations above the project's existing individualized targets. The clinical BP threshold and all non-BP outputs were held fixed. All four BP-01 opportunities originally suppressed by higher-priority low-glucose alerts remain suppressed in all scenarios.

- **A — Original:** mirror the previously validated rule-engine BP-01 delivery and 24h cooldown.
- **B — 72h cooldown:** evaluate every above-target BP measurement with a minimum 72-hour gap from the last delivered BP reminder (other-safety-suppressed observations remain suppressed).
- **C — Pattern-based:** initial reminder on the first eligible above-target observation of an episode. Further follow-ups require at least 3 distinct above-target measurement **dates** in the preceding 7 days and a minimum 7 days since the last delivered BP message. Two successive measured days in target reset the episode. These are research design assumptions, not clinical recommendations.

## Results from the fixed cohort

| Measure | A: Original | B: 72h | C: Pattern |
|---|---:|---:|---:|
| BP-01 pushes | {a['bp_pushes']} | {b['bp_pushes']} | {c['bp_pushes']} |
| Difference vs A | 0 | {b['bp_pushes']-a['bp_pushes']} ({pct(a['bp_pushes']-b['bp_pushes'])}% fewer) | {c['bp_pushes']-a['bp_pushes']} ({pct(a['bp_pushes']-c['bp_pushes'])}% fewer) |
| BP repeats within an episode | {a['bp_repeat_pushes_within_episode']} | {b['bp_repeat_pushes_within_episode']} | {c['bp_repeat_pushes_within_episode']} |
| Elevated-BP episodes receiving >=1 alert | {a['bp_episodes_with_at_least_one_push']}/{a['bp_episodes']} | {b['bp_episodes_with_at_least_one_push']}/{b['bp_episodes']} | {c['bp_episodes_with_at_least_one_push']}/{c['bp_episodes']} |
| Total pushes (including fixed non-BP messages) | {a['total_pushes_including_fixed_nonbp']} | {b['total_pushes_including_fixed_nonbp']} | {c['total_pushes_including_fixed_nonbp']} |
| Median BP pushes per patient | {a['median_bp_pushes_per_patient']} | {b['median_bp_pushes_per_patient']} | {c['median_bp_pushes_per_patient']} |

## Notification-parameter sensitivity (unchanged synthetic inputs)

| Variation | BP pushes | Episodes receiving an alert |
|---|---:|---:|
{sens}

Other rule outputs and **{a['fixed_high_priority_glucose_or_symptom_alerts']} pre-existing high-priority glucose/symptom pushes** remain unchanged *by construction* in this shadow analysis. That is an implementation invariant, **not evidence of clinical safety**. Earlier M5 results are preserved as baseline; any eventual change to the live engine requires separate clinical review and integrated testing.

## Report-ready Results (draft)

Across 901 synthetic BP measurements, 634 exceeded their preconfigured BP target. The original rule issued 629 BP notifications over 30 days. With the same readings and BP targets, a 72-hour cooldown replay produced 247 notifications (60.7% fewer), while an episode-based policy produced 137 (78.2% fewer). Within-episode repeat messages declined from 568 to 186 and 76, respectively. All three strategies notified at least once for each of 61 algorithm-defined elevated-BP episodes, although longer alternative cooldowns of 96 and 168 hours left some episodes without a BP message. The number of non-BP messages remained fixed by design. These differences reflect simulated delivery policies, not independently adjudicated clinical appropriateness or patient outcomes.

## Report-ready Methods (draft)

We conducted a deterministic, within-cohort replay of three alternative BP notification strategies using 30 entirely synthetic adults, 30 days of observations and frozen rule-engine outputs. BP-01 eligibility continued to use the pre-existing individualized thresholds, with systolic or diastolic readings at or above the respective target boundary. The original strategy was compared with a 72-hour notification gap and a longitudinal episode-based strategy. The latter issued an initial alert for an eligible above-target measurement and allowed subsequent follow-up alerts only after three distinct high-measurement days within seven days and at least seven days after the preceding message. Episodes were reset after two consecutive measured days within target. Decisions suppressed by other immediate-priority rules and all non-BP decisions were kept unchanged. We compared BP-specific and total simulated message counts, repeats per episode, patient and subgroup alert burden, and coverage of observed elevated-BP episodes; these are software output metrics rather than clinical outcomes.

## Key caveats

Some longer fixed cooldown variants leave above-target event episodes without a message, illustrating that reducing push volume alone is not sufficient for selecting a strategy. The synthetic BP process has not been calibrated to clinical populations. No symptom-rich hypertensive crisis triage or independent clinical appropriateness adjudication is represented here. Fewer messages do not imply reduced cognitive burden, improved adherence, or maintained patient safety. The episode definitions, confirmation criteria and notification intervals were research assumptions. Results are sensitive to the number and scheduling of BP measurements and the 30-day follow-up period; varying cadence, thresholds and patient mix will require separate evaluation. Comparison outputs are preliminary and should not replace the existing M5 manuscript until the analysis has been reviewed.
'''


def prepare_export(m3_dir, m4_dir):
    data=evaluate_strategies(m3_dir,m4_dir)
    fields={
        'strategy_summary.csv':['policy','patients','patient_days','bp_measurements','above_target_measurements','bp_pushes','bp_logged','bp_priority_suppressed','bp_distinct_days_pushed','bp_episodes','bp_episodes_with_at_least_one_push','bp_repeat_pushes_within_episode','bp_unalerted_episodes','mean_first_alert_lag_days','bp_pushes_per_patient_day','total_pushes_including_fixed_nonbp','all_message_pushes_per_patient_day','nonbp_pushed_unchanged','median_bp_pushes_per_patient','max_bp_pushes_per_patient','patients_with_25_or_more_bp_pushes','patients_with_bp_elevation_but_no_push','days_with_any_message_push','baseline_priority_suppression_preserved','model_scope','fixed_high_priority_glucose_or_symptom_alerts'],
        'strategy_by_patient.csv':['policy','patient_id','health_group','bp_readings','above_target_readings','bp_pushes','days_with_bp_push','episode_count','episodes_notified'],
        'strategy_by_group.csv':['policy','health_group','patients','bp_measurements','above_target','bp_pushes','patient_days','bp_pushes_per_patient_day'],
        'strategy_sensitivity.csv':['variant','kind','min_hours','lookback_days','min_high_days','followup_days','reset_normal_days','bp_pushes','bp_episodes_notified','total_pushes'],
        'strategy_reading_audit.csv':['policy','reading_id','patient_id','health_group','timestamp','systolic','diastolic','above_target','episode_id','original_status','policy_status','reason_code','notification_type','distinct_high_days_7d'],
    }
    content={
        'comparison_summary.json':_json_bytes({'metadata':data['meta'],'strategies':data['summaries']}),
        'strategy_summary.csv':_csv_bytes(data['summaries'],fields['strategy_summary.csv']),
        'strategy_by_patient.csv':_csv_bytes(data['by_patient'],fields['strategy_by_patient.csv']),
        'strategy_by_group.csv':_csv_bytes(data['by_group'],fields['strategy_by_group.csv']),
        'strategy_reading_audit.csv':_csv_bytes(data['reading_audit'],fields['strategy_reading_audit.csv']),
        'strategy_sensitivity.csv':_csv_bytes(data['sensitivity'],fields['strategy_sensitivity.csv']),
        'REPORT_READY_FINDINGS.md':_make_report(data).encode('utf-8'),
    }
    return content,data


def export(m3_dir, m4_dir, out_dir):
    content,data=prepare_export(m3_dir,m4_dir)
    out=Path(out_dir)
    manifest={'version':VERSION,'files_sha256':{n:sha256(raw).hexdigest() for n,raw in sorted(content.items())},
              'method':'content SHA-256 hashes exclude figure rendering to ensure cross-machine text-output reproducibility'}
    content['manifest.json']=_json_bytes(manifest)
    # Refuse partial/differing outputs before writing anything; reproducible reruns are OK.
    if out.exists():
        existing={p.name for p in out.iterdir()}
        if existing!=set(content) or any((not (out/name).is_file() or (out/name).read_bytes()!=raw) for name,raw in content.items()):
            raise FileExistsError(f'Output dir differs; choose a new --out-dir: {out}')
        return data
    out.mkdir(parents=True,exist_ok=False)
    for name,raw in content.items():
        (out/name).write_bytes(raw)
    return data
