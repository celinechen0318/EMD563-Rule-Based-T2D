"""Write transparent, versioned Milestone 04 machine-readable outputs."""
from __future__ import annotations
from dataclasses import asdict
from datetime import date
from hashlib import sha256
import csv
import io
import json
from pathlib import Path
from typing import Any

from src.evaluation.verification import verify_cases
from src.evaluation.metrics import evaluate_cohort, summarise, audit_rows
from src.evaluation.legacy_compare import paired_comparison
from src.simulation.generator import SimulationConfig, generate_cohort, GENERATOR_VERSION
from src.core.storage import RULESET_VERSION

EVALUATION_VERSION = 'evaluation-m4-v1'


def _csv(items: list[dict]) -> bytes:
    if not items: return b''
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=list(items[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(items)
    return stream.getvalue().encode('utf-8')


def _json(d):
    return (json.dumps(d,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8')


def prepare_evaluation(base: SimulationConfig | None = None, *,
                       sensitivity: bool = True) -> dict[str, bytes]:
    cfg = base or SimulationConfig()
    cases = verify_cases()
    case_rows = [{'case_id':c.case_id, 'pass': int(c.passed),
                  'expected_pushed': ';'.join(c.expected['pushed']),
                  'observed_pushed': ';'.join(c.observed['pushed']),
                  'expected_suppressed': ';'.join(c.expected['suppressed']),
                  'observed_suppressed': ';'.join(c.observed['suppressed']),
                  'expected_logged': ';'.join(c.expected['logged']),
                  'observed_logged': ';'.join(c.observed['logged']),
                  'case_note':c.case_note} for c in cases]
    cohort = generate_cohort(cfg)
    evaluated = evaluate_cohort(cohort)
    overview = summarise(cohort,evaluated)
    comparison, rows = paired_comparison(cohort,evaluated)
    tags = {x.reading_id:x.scenario for x in cohort.labels}
    labeled = []
    for e in evaluated:
        if e.reading.reading_id in tags:
            labeled.append({'reading_id':e.reading.reading_id,
                'scenario_label_not_oracle':tags[e.reading.reading_id],
                'glucose_mg_dl':e.reading.glucose_mg_dl,
                'pushed_rule_ids':';'.join(e.pushed),
                'suppressed_rule_ids':';'.join(d.rule_id for d in e.decisions if d.status=='suppressed'),
                'logged_rule_ids':';'.join(d.rule_id for d in e.decisions if d.status=='logged')})
    configs = []
    if sensitivity:
        configs = [
            ('baseline', cfg),
            ('alternative_seed_21', SimulationConfig(patients=cfg.patients,days=cfg.days,seed=21,start_date=cfg.start_date,group_mix=cfg.group_mix,inject_scenarios=cfg.inject_scenarios,missing_glucose_probability=cfg.missing_glucose_probability,missing_timing_probability=cfg.missing_timing_probability)),
            ('alternative_seed_99', SimulationConfig(patients=cfg.patients,days=cfg.days,seed=99,start_date=cfg.start_date,group_mix=cfg.group_mix,inject_scenarios=cfg.inject_scenarios,missing_glucose_probability=cfg.missing_glucose_probability,missing_timing_probability=cfg.missing_timing_probability)),
            ('without_injected_cases', SimulationConfig(patients=cfg.patients,days=cfg.days,seed=cfg.seed,start_date=cfg.start_date,group_mix=cfg.group_mix,inject_scenarios=False,missing_glucose_probability=cfg.missing_glucose_probability,missing_timing_probability=cfg.missing_timing_probability)),
            ('higher_missingness', SimulationConfig(patients=cfg.patients,days=cfg.days,seed=cfg.seed,start_date=cfg.start_date,group_mix=cfg.group_mix,inject_scenarios=cfg.inject_scenarios,missing_glucose_probability=0.025,missing_timing_probability=0.012)),
            ('alternative_group_mix', SimulationConfig(patients=cfg.patients,days=cfg.days,seed=cfg.seed,start_date=cfg.start_date,group_mix=(0.05,0.15,0.35,0.45),inject_scenarios=cfg.inject_scenarios,missing_glucose_probability=cfg.missing_glucose_probability,missing_timing_probability=cfg.missing_timing_probability)),
        ]
    sensitivity_rows = []
    for name, config in configs:
        c = generate_cohort(config)
        s = summarise(c,evaluate_cohort(c))
        sensitivity_rows.append({
            'scenario': name, 'seed':config.seed, 'patients':config.patients,
            'readings':s['readings'], 'injected_labels':s['injected_scenario_labels'],
            'missing_glucose_probability':config.missing_glucose_probability,
            'missing_timing_probability':config.missing_timing_probability,
            'group_mix':';'.join(map(str,config.group_mix)),
            'decision_records':s['decision_records'], 'pushed_messages':s['pushed_messages'],
            'mean_pushed_per_patient_day':s['pushed_per_patient_day_mean'],
            'p95_pushed_per_patient_day':s['pushed_per_patient_day_p95'],
            'under70_readings':s['low_glucose_readings_under_70'],
            'under70_with_safety_push':s['low_glucose_readings_with_safety_push'],
            'nonlow_with_low_alert':s['nonlow_glucose_with_low_rule_push'],
            'over250_readings':s['over_250_readings'],
            'over250_with_exercise_prompt':s['over_250_with_exercise_push'],
        })
    meta = {
        'evaluation_version':EVALUATION_VERSION,
        'rule_version':RULESET_VERSION,
        'generator_version':GENERATOR_VERSION,
        'primary_config':{'seed':cfg.seed,'patients':cfg.patients,'days':cfg.days,
                          'start_date':cfg.start_date.isoformat(),
                          'group_mix':cfg.group_mix,
                          'inject_scenarios':cfg.inject_scenarios,
                          'missing_glucose_probability':cfg.missing_glucose_probability,
                          'missing_timing_probability':cfg.missing_timing_probability},
        'case_verification':{'cases':len(cases),'passed':sum(c.passed for c in cases),
                             'failed_case_ids':[c.case_id for c in cases if not c.passed]},
        'new_rule_summary':overview,
        'paired_legacy_comparison':comparison,
        'sensitivity_runs':len(configs),
        'limitations':[
            'Hand-authored expected rules test implementation against research specification, not external clinical correctness.',
            'Synthetic cohort is not empirically calibrated or representative. No clinical accuracy or causal effect can be inferred.',
            'Generator scenario labels are deliberately excluded from the hand-authored oracle.',
            'Legacy input requires an explicit lossy compatibility adapter; timing/feature omissions and action differences limit fair interpretation.',
            'Missing glucose and bedtime are excluded from paired comparison (but retained in full revised-system summary).',
            'Rules do not adjust medication, infer treatment effect, or issue clinical exercise clearance.',
            'Sensitivity configurations vary multiple synthetic assumptions only in named scenarios; shifts describe simulation dependence.',
        ]
    }
    files = {
        'summary.json':_json(meta),
        'independent_case_results.csv':_csv(case_rows),
        'revised_reading_audit.csv':_csv(audit_rows(evaluated)),
        'paired_legacy_comparison.csv':_csv(rows),
        'injected_scenario_audit.csv':_csv(labeled),
        'sensitivity_summary.csv':_csv(sensitivity_rows),
    }
    meta['output_file_sha256'] = {name:sha256(raw).hexdigest() for name,raw in files.items()}
    # Include a standalone manifest rather than hash recursively inside summary.json.
    files['manifest.json'] = _json({'evaluation_version':EVALUATION_VERSION,
                                   'files_sha256':meta['output_file_sha256']})
    return files


def export_evaluation(output: str | Path, base: SimulationConfig | None = None, *,
                      sensitivity: bool = True) -> dict[str, str]:
    folder = Path(output).expanduser().resolve()
    outputs = prepare_evaluation(base,sensitivity=sensitivity)
    for name,raw in outputs.items():
        dest=folder/name
        if dest.exists() and (not dest.is_file() or dest.read_bytes()!=raw):
            raise FileExistsError(f'Refusing to overwrite differing output: {dest}')
    folder.mkdir(parents=True,exist_ok=True)
    for name,raw in outputs.items():
        dest=folder/name
        if not dest.exists(): dest.write_bytes(raw)
    return {name:str(folder/name) for name in outputs}
