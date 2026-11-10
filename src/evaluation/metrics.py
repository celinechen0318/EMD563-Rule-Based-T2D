"""Transparent denominators and descriptive measures for synthetic-software testing.

These metrics describe rule implementation under artificial input distributions.
They are NOT clinical sensitivity, specificity, treatment efficacy, or patient outcomes.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from math import ceil
from typing import Any

from src.core.classification import classify_health
from src.core.engine import evaluate
from src.core.models import Intervention, Reading, SentEvent
from src.simulation.generator import SyntheticCohort


@dataclass(frozen=True)
class EvaluatedReading:
    reading: Reading
    health_group: str
    decisions: tuple[Intervention, ...]

    @property
    def pushed(self) -> tuple[str, ...]:
        return tuple(d.rule_id for d in self.decisions if d.status == 'pushed')


def evaluate_cohort(cohort: SyntheticCohort) -> list[EvaluatedReading]:
    """Evaluate each patient chronologically with their own pushed-history only.

    Does not use scenario labels, does not access database, and does not derive
    its metric denominators from the rules' own classification outputs.
    """
    profiles = {p.patient_id: p for p in cohort.profiles}
    if len(profiles) != len(cohort.profiles):
        raise ValueError('duplicate patient ID')
    histories: dict[str, list[SentEvent]] = defaultdict(list)
    latest = {}
    seen_ids = set()
    rows = []
    for reading in sorted(cohort.readings, key=lambda x: (x.patient_id, x.timestamp, x.reading_id)):
        if reading.reading_id in seen_ids:
            raise ValueError('duplicate reading ID')
        seen_ids.add(reading.reading_id)
        if reading.patient_id not in profiles:
            raise ValueError('reading references unknown patient')
        if reading.patient_id in latest and reading.timestamp < latest[reading.patient_id]:
            raise ValueError('out-of-order record')
        latest[reading.patient_id] = reading.timestamp
        p = profiles[reading.patient_id]
        decisions = tuple(evaluate(p, reading, histories[reading.patient_id]))
        for decision in decisions:
            if decision.status == 'pushed':
                histories[reading.patient_id].append(SentEvent(decision.rule_id, reading.timestamp, 'pushed'))
        rows.append(EvaluatedReading(reading, classify_health(p), decisions))
    return rows


def p95(values: list[int]) -> int:
    if not values:
        return 0
    values = sorted(values)
    return values[ceil(0.95 * len(values))-1]


def summarise(cohort: SyntheticCohort, evaluated: list[EvaluatedReading]) -> dict[str, Any]:
    by_id = {e.reading.reading_id: e for e in evaluated}
    if len(by_id) != len(cohort.readings):
        raise ValueError('evaluation did not cover all readings')
    counts = Counter(decision.status for e in evaluated for decision in e.decisions)
    by_rule = defaultdict(Counter)
    for e in evaluated:
        for d in e.decisions:
            by_rule[d.rule_id][d.status] += 1

    low = [e for e in evaluated if e.reading.glucose_mg_dl is not None and e.reading.glucose_mg_dl < 70]
    low_with_alert = sum(bool({'SAF-01','SAF-02','SAF-03'} & set(e.pushed)) for e in low)
    # Rule-level anomaly indicator, not a clinical false-positive rate.
    inappropriate_low = sum(
        e.reading.glucose_mg_dl is not None and e.reading.glucose_mg_dl >= 70
        and bool({'SAF-02', 'SAF-03'} & set(e.pushed)) for e in evaluated)
    high = [e for e in evaluated if e.reading.glucose_mg_dl is not None and e.reading.glucose_mg_dl > 250]
    high_activity_prompt = sum('GLU-03' in e.pushed for e in high)
    low_and_med = sum(bool({'SAF-02','SAF-03'} & set(e.pushed)) and 'MED-01' in e.pushed
                      for e in evaluated)
    confused = [e for e in evaluated if {'confused','unable_to_self_treat'} & set(e.reading.symptoms)]
    confused_alerted = sum('SAF-01' in e.pushed for e in confused)
    missing_glucose = [e for e in evaluated if e.reading.glucose_mg_dl is None]
    missing_glucose_logged = sum(any(d.rule_id=='DATA-01' and d.status == 'logged' for d in e.decisions)
                                for e in missing_glucose)
    days = cohort.config.days
    from datetime import timedelta
    daily = Counter({(p.patient_id, cohort.config.start_date + timedelta(days=day)): 0
                     for p in cohort.profiles for day in range(days)})
    for e in evaluated:
        daily[(e.reading.patient_id, e.reading.timestamp.date())] += len(e.pushed)
    loads = list(daily.values())
    return {
        'scope': 'descriptive synthetic implementation evaluation, not clinical validation',
        'seed': cohort.config.seed, 'patients': len(cohort.profiles),
        'days': days, 'readings': len(evaluated), 'injected_scenario_labels': len(cohort.labels),
        'decision_records': sum(counts.values()), 'status_counts': dict(sorted(counts.items())),
        'pushed_messages': counts['pushed'],
        'readings_with_any_push': sum(bool(e.pushed) for e in evaluated),
        'patient_days': len(loads),
        'pushed_per_patient_day_mean': round(sum(loads)/len(loads), 4) if loads else None,
        'pushed_per_patient_day_p95': p95(loads),
        'low_glucose_readings_under_70': len(low),
        'low_glucose_readings_with_safety_push': low_with_alert,
        'low_glucose_rule_coverage_pct': round(100*low_with_alert/len(low), 2) if low else None,
        'nonlow_glucose_with_low_rule_push': inappropriate_low,
        'over_250_readings': len(high), 'over_250_with_exercise_push': high_activity_prompt,
        'low_and_missed_med_both_pushed': low_and_med,
        'emergency_symptom_readings': len(confused),
        'emergency_symptom_with_SAF01_push': confused_alerted,
        'missing_glucose_readings': len(missing_glucose),
        'missing_glucose_with_DATA01_log': missing_glucose_logged,
        'rules': {rule_id: dict(sorted(ct.items())) for rule_id, ct in sorted(by_rule.items())},
    }


def audit_rows(evaluated: list[EvaluatedReading]) -> list[dict[str, str | int | float | None]]:
    rows = []
    for e in evaluated:
        rows.append({
            'reading_id': e.reading.reading_id, 'patient_id': e.reading.patient_id,
            'timestamp': e.reading.timestamp.isoformat(), 'health_group': e.health_group,
            'glucose_mg_dl': e.reading.glucose_mg_dl, 'timing': e.reading.timing,
            'pushed_rule_ids': ';'.join(e.pushed),
            'suppressed_rule_ids': ';'.join(d.rule_id for d in e.decisions if d.status == 'suppressed'),
            'logged_rule_ids': ';'.join(d.rule_id for d in e.decisions if d.status == 'logged'),
            'pushed_count': len(e.pushed),
            'decision_count': len(e.decisions),
        })
    return rows
