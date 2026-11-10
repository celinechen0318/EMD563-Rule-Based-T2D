"""Read-only diagnostics for BP-01 in synthetic EMD563 study outputs.

No clinical rules or synthetic inputs are modified. Post-hoc frequency caps
illustrate notification burden, not clinical adequacy or real-world benefit.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
import csv
import io
import json
from statistics import mean, median

# Mirrored here explicitly to expose assumptions for the independent audit.
# Update deliberately if project guideline configuration is revised.
_BP_BOUNDS = {"standard": (130, 80), "healthy": (130, 80),
              "complex": (130, 80), "very_complex": (140, 90)}


def _rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _ids(raw):
    return set(filter(None, raw.split(";")))


def _csv_bytes(rows, columns):
    f = io.StringIO(newline="")
    writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue().encode("utf-8")


def diagnose(m3_dir, m4_dir):
    """Return results and per-patient CSV rows from existing published outputs."""
    m3, m4 = Path(m3_dir), Path(m4_dir)
    readings = _rows(m3 / "readings.csv")
    audits = _rows(m4 / "revised_reading_audit.csv")
    labels = _rows(m3 / "scenario_labels.csv")
    summary = json.loads((m4 / "summary.json").read_text(encoding="utf-8"))
    if len({r['reading_id'] for r in readings}) != len(readings):
        raise ValueError("Repeated reading_id in readings.csv")
    if len({r['reading_id'] for r in audits}) != len(audits):
        raise ValueError("Repeated reading_id in revised audit")
    if {r['reading_id'] for r in readings} != {r['reading_id'] for r in audits}:
        raise ValueError("Readings / audit missing IDs")
    by_id = {r['reading_id']:r for r in audits}
    injections = {r['reading_id']:r['scenario'] for r in labels}
    bp_rows = []
    for r in readings:
        a = by_id[r['reading_id']]
        if a['patient_id'] != r['patient_id']:
            raise ValueError("Patient ID mismatch")
        s, d = r['bp_systolic'], r['bp_diastolic']
        if bool(s) != bool(d):
            raise ValueError("One BP component is missing")
        if not s:
            if 'BP-01' in (_ids(a['pushed_rule_ids'])|_ids(a['suppressed_rule_ids'])|_ids(a['logged_rule_ids'])):
                raise ValueError("BP rule present without blood pressure")
            continue
        group = a['health_group']
        target_s, target_d = _BP_BOUNDS[group]
        s, d = int(s), int(d)
        high_s, high_d = s >= target_s, d >= target_d
        status = ('pushed' if 'BP-01' in _ids(a['pushed_rule_ids']) else
                  'logged' if 'BP-01' in _ids(a['logged_rule_ids']) else
                  'suppressed' if 'BP-01' in _ids(a['suppressed_rule_ids']) else 'not_triggered')
        if (high_s or high_d) != (status != 'not_triggered'):
            raise ValueError(f"BP threshold/status mismatch: {r['reading_id']}")
        bp_rows.append(dict(reading_id=r['reading_id'], patient_id=r['patient_id'],
                            health_group=group, timestamp=r['timestamp'],
                            systolic=s, diastolic=d, systolic_target=target_s,
                            diastolic_target=target_d, above_target=high_s or high_d,
                            trigger_channel=('both' if high_s and high_d else
                                             'systolic_only' if high_s else
                                             'diastolic_only' if high_d else 'none'),
                            bp01_status=status, injected_scenario=injections.get(r['reading_id'],'')))
    counts = Counter(x['bp01_status'] for x in bp_rows)
    triggered = sum(x['above_target'] for x in bp_rows)
    if sum(counts[x] for x in ('pushed','suppressed','logged')) != triggered:
        raise ValueError("Trigger/status counts do not match")
    if counts['pushed'] != summary['new_rule_summary']['rules']['BP-01']['pushed']:
        raise ValueError("BP-01 push count differs from M4 summary")
    if sum(int(x['bp01_status']=='pushed') for x in bp_rows) > summary['new_rule_summary']['pushed_messages']:
        raise ValueError("BP pushes exceed all pushes")
    group_rows = []
    patient_groups = defaultdict(list)
    for row in bp_rows:
        patient_groups[row['patient_id']].append(row)
    for group in _BP_BOUNDS:
        rs = [x for x in bp_rows if x['health_group']==group]
        group_rows.append(dict(health_group=group,
                              patients=len({x['patient_id'] for x in rs}),
                              bp_measurements=len(rs), above_target=sum(x['above_target'] for x in rs),
                              pushed=sum(x['bp01_status']=='pushed' for x in rs),
                              mean_systolic=round(mean(x['systolic'] for x in rs),2) if rs else None,
                              mean_diastolic=round(mean(x['diastolic'] for x in rs),2) if rs else None))
    patients = []
    for pid, rs in sorted(patient_groups.items()):
        rs.sort(key=lambda x: (x['timestamp'], x['reading_id']))
        pushes=[x for x in rs if x['bp01_status']=='pushed']
        patients.append(dict(patient_id=pid,health_group=rs[0]['health_group'],
                             bp_measurements=len(rs),above_target=sum(x['above_target'] for x in rs),
                             bp01_pushes=len(pushes),mean_systolic=round(mean(x['systolic'] for x in rs),2),
                             mean_diastolic=round(mean(x['diastolic'] for x in rs),2)))
    # Post-hoc thinning of *previously pushed* BP notifications. Does not
    # re-run decision engine and does not represent a clinical safety policy.
    shadow={}
    for hours, name in ((72, '3_day_cap'),(168,'7_day_cap')):
        kept=0
        per_group=Counter()
        for rs in patient_groups.values():
            last=None
            for r in sorted(rs,key=lambda x:(x['timestamp'],x['reading_id'])):
                if r['bp01_status']!='pushed':
                    continue
                t=datetime.fromisoformat(r['timestamp'])
                if last is None or t-last >= timedelta(hours=hours):
                    kept+=1
                    last=t
                    per_group[r['health_group']]+=1
        shadow[name]=dict(remaining_notifications=kept,
                          fewer_notifications=counts['pushed']-kept,
                          proportion_fewer_pct=round(100*(counts['pushed']-kept)/counts['pushed'],1),
                          group_counts=dict(sorted(per_group.items())),
                          interpretation='post-hoc frequency thinning only; neither a validated clinical protocol nor independently adjudicated necessity')
    per_patient=[x['bp01_pushes'] for x in patients]
    grouped_channels=Counter(x['trigger_channel'] for x in bp_rows if x['above_target'])
    result={
        'scope':'descriptive diagnosis of BP-01 alert burden in synthetic simulations',
        'source':'M3 readings.csv joined by reading_id to M4 revised_reading_audit.csv',
        'source_files_sha256':{name:sha256(path.read_bytes()).hexdigest() for name,path in
            [('m3_readings_csv',m3/'readings.csv'),('m4_audit_csv',m4/'revised_reading_audit.csv'),('m4_summary_json',m4/'summary.json')]},
        'bp_measurements':len(bp_rows),'bp_over_target_measurements':triggered,
        'above_target_pct':round(100*triggered/len(bp_rows),2),
        'status_counts':dict(sorted(counts.items())),
        'trigger_channels':dict(sorted(grouped_channels.items())),
        'bp01_share_of_all_pushed_pct':round(100*counts['pushed']/summary['new_rule_summary']['pushed_messages'],2),
        'patient_push_distribution':{'patient_count':len(patients),'mean':round(mean(per_patient),2),
                                     'median':median(per_patient),
                                     'min':min(per_patient),'max':max(per_patient),
                                     'patients_with_30':sum(x==30 for x in per_patient),
                                     'patients_with_at_least_25':sum(x>=25 for x in per_patient)},
        'group_summary':group_rows,'hypothetical_notification_caps':shadow,
        'interpretation_limits':[
            'The BP generator assumes a per-patient BP baseline and random variation; it is not calibrated to clinical data.',
            'The standard and group-specific BP targets are software parameters, not individualized BP goals validated for these simulated profiles.',
            'BP is measured almost exclusively once per morning. A rolling 24h cooldown cannot reduce once-daily pushes.',
            'Post-hoc frequency thinning does not establish clinical safety; real-world monitoring, confirmation readings, and urgent exceptions require clinical review.',
            'Retain original 629 baseline events and avoid interpreting fewer pushes as improved patient outcomes.'
        ]
    }
    return result, patients, bp_rows


def export_diagnostic(m3_dir, m4_dir, output_dir):
    result, patients, rows = diagnose(m3_dir,m4_dir)
    payloads={
        'bp01_summary.json':(json.dumps(result,indent=2,ensure_ascii=False,sort_keys=True)+'\n').encode('utf-8'),
        'bp01_by_patient.csv':_csv_bytes(patients,['patient_id','health_group','bp_measurements','above_target','bp01_pushes','mean_systolic','mean_diastolic']),
        'bp01_reading_audit.csv':_csv_bytes(rows,['reading_id','patient_id','health_group','timestamp','systolic','diastolic','systolic_target','diastolic_target','above_target','trigger_channel','bp01_status','injected_scenario'])
    }
    out=Path(output_dir)
    for name,raw in payloads.items():
        dest=out/name
        if dest.exists() and (not dest.is_file() or dest.read_bytes()!=raw):
            raise FileExistsError(f'Refusing to overwrite differing output: {dest}')
    out.mkdir(parents=True,exist_ok=True)
    for name,raw in payloads.items():
        dest=out/name
        if not dest.exists():dest.write_bytes(raw)
    return result
