"""Paired *software-behavior* comparison, NOT a clinical-accuracy benchmark.

The old and new systems accept different schemas and provide different actions.
We only compare the same synthetic fasting / two-hour postmeal observations with
present glucose. We describe all exclusions and unavailable legacy inputs.
"""
from __future__ import annotations
from collections import Counter
from datetime import timedelta
from typing import Any

from src.core.classification import classify_health
from src.core.guidelines import glucose_goal, bp_goal
from src.simulation.generator import SyntheticCohort
from src.evaluation.metrics import EvaluatedReading, p95
from src.evaluation.legacy_logic import analyze_health_status


LEGACY_GROUP = {'standard':'Standard','healthy':'Healthy','complex':'Complex',
                'very_complex':'PoorHealth'}


def legacy_inputs(profile, reading):
    """Explicit compatibility adapter for analyzable shared input features.

    Does not copy invented comorbidity values into the legacy format. Insulin
    and family-history missingness cannot be represented faithfully by legacy.
    """
    group = classify_health(profile)
    reading_dict = {
        'glucose_level': reading.glucose_mg_dl,
        'bp_systolic': reading.bp_systolic,  # legacy extracts it, does not use it
        'meal_tag': 'Before Breakfast' if reading.timing == 'fasting' else '2h After Lunch',
        'medication_taken': {'taken':'Yes','missed':'Missed','unknown':'Unknown'}[reading.medication],
        'activity_notes': {'sedentary':'Sedentary','active':'Active','unknown':'Unknown'}[reading.activity],
    }
    # Missing insulin is OMITTED; old implementation uses its own default zero.
    if reading.insulin_uiu_ml is not None:
        reading_dict['insulin_level'] = reading.insulin_uiu_ml
    profile_dict = {
        'health_status': LEGACY_GROUP[group],
        'target_fasting_max': glucose_goal(group, 'fasting').high,
        'target_postmeal_max': glucose_goal(group, 'postprandial_2h').high,
        'target_bp_systolic': bp_goal(group)[0],
    }
    if profile.bmi is not None:
        profile_dict['bmi'] = profile.bmi
    if profile.family_history is not None:
        profile_dict['family_history'] = 'Yes' if profile.family_history else 'No'
    return reading_dict, profile_dict


def paired_comparison(cohort: SyntheticCohort, evaluated: list[EvaluatedReading]) -> tuple[dict[str, Any],list[dict]]:
    profiles = {p.patient_id: p for p in cohort.profiles}
    exclusions = Counter()
    old_alert_count = Counter()
    new_alert_count = Counter()
    old_by_day = Counter()
    new_by_day = Counter()
    matched_patient_days = set()
    old_low_false = new_low_false = 0
    old_high_activity = new_high_activity = 0
    low_records = old_low_detected = new_low_detected = 0
    matched = []
    for e in evaluated:
        r = e.reading
        if r.glucose_mg_dl is None:
            exclusions['missing_glucose'] += 1
            continue
        if r.timing not in {'fasting', 'postprandial_2h'}:
            exclusions['timing_unavailable_or_outside_common_scope'] += 1
            continue
        old_input, old_profile = legacy_inputs(profiles[r.patient_id], r)
        old = analyze_health_status(old_input, old_profile)
        new = [d for d in e.decisions if d.status == 'pushed']
        old_count = len(old)
        new_count = len(new)
        old_low = any('Hypoglycemia Alert' in d['title'] for d in old)
        new_low = any(d.rule_id in {'SAF-02','SAF-03'} for d in new)
        new_emergency = any(d.rule_id == 'SAF-01' for d in new)
        old_walk = any('15-min walk' in d['message'] for d in old)
        new_walk = any(d.rule_id == 'GLU-03' for d in new)
        if r.glucose_mg_dl >= 70:
            old_low_false += int(old_low)
            new_low_false += int(new_low)
        else:
            low_records += 1
            old_low_detected += int(old_low)
            new_low_detected += int(new_low or new_emergency)
        if r.glucose_mg_dl > 250:
            old_high_activity += int(old_walk)
            new_high_activity += int(new_walk)
        key=(r.patient_id,r.timestamp.date())
        matched_patient_days.add(key)
        old_by_day[key] += old_count
        new_by_day[key] += new_count
        old_alert_count['alerts'] += old_count
        new_alert_count['pushed'] += new_count
        old_alert_count['any'] += bool(old_count)
        new_alert_count['any'] += bool(new_count)
        old_alert_count['weight_prompts'] += sum('Weight Goal' in d['title'] for d in old)
        old_alert_count['streak_medication_messages'] += sum('Streak Risk' in d['title'] for d in old)
        matched.append({
            'reading_id': r.reading_id,'patient_id':r.patient_id,
            'timestamp': r.timestamp.isoformat(), 'timing':r.timing, 'glucose_mg_dl':r.glucose_mg_dl,
            'legacy_alert_count':old_count, 'revised_pushed_count':new_count,
            'legacy_low_glucose_alert':int(old_low), 'revised_low_glucose_alert':int(new_low),
            'revised_emergency_alert':int(new_emergency),
            'legacy_exercise_prompt':int(old_walk), 'revised_exercise_prompt':int(new_walk),
            'legacy_titles':';'.join(d['title'].strip() for d in old),
            'revised_pushed_rules':';'.join(d.rule_id for d in new),
        })
    n = len(matched)
    if not n:
        raise ValueError('No overlapping observations to compare')
    days = sorted(matched_patient_days)
    old_loads = [old_by_day[d] for d in days]
    new_loads = [new_by_day[d] for d in days]
    return {
        'comparison_type': 'paired software-output behavior, NOT clinical safety/accuracy',
        'eligibility': 'nonmissing glucose AND timing in {fasting, postprandial_2h}',
        'not_compared': ['bedtime target logic','missing glucose/time handling',
            'true clinician-confirmed activity eligibility', 'symptoms absent from legacy input',
            'serum insulin when missing (legacy internal default 0)',
            'real medication doses/adherence and clinical outcomes'],
        'all_input_readings': len(evaluated), 'matched_readings': n,
        'excluded_readings': dict(sorted(exclusions.items())),
        'matched_patient_days': len(days),
        'legacy_messages': old_alert_count['alerts'],
        'revised_pushed_messages': new_alert_count['pushed'],
        'legacy_readings_with_message': old_alert_count['any'],
        'revised_readings_with_push': new_alert_count['any'],
        'legacy_messages_per_100_readings': round(100*old_alert_count['alerts']/n,2),
        'revised_messages_per_100_readings': round(100*new_alert_count['pushed']/n,2),
        'legacy_messages_per_patient_day_mean': round(sum(old_loads)/len(days),4),
        'revised_messages_per_patient_day_mean': round(sum(new_loads)/len(days),4),
        'legacy_messages_per_patient_day_p95': p95(old_loads),
        'revised_messages_per_patient_day_p95': p95(new_loads),
        'glucose_at_least_70_count': sum(r['glucose_mg_dl'] >= 70 for r in matched),
        'legacy_low_alert_with_glucose_at_least_70': old_low_false,
        'revised_low_alert_with_glucose_at_least_70': new_low_false,
        'low_glucose_under_70_count': low_records,
        'legacy_under70_with_low_alert': old_low_detected,
        'revised_under70_with_low_or_emergency_alert': new_low_detected,
        'over250_count': sum(r['glucose_mg_dl'] > 250 for r in matched),
        'legacy_over250_with_walk_prompt': old_high_activity,
        'revised_over250_with_exercise_prompt': new_high_activity,
        'legacy_weight_goal_messages': old_alert_count['weight_prompts'],
        'legacy_streak_medication_messages': old_alert_count['streak_medication_messages'],
    }, matched
