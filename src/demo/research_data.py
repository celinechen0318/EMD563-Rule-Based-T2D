"""Load frozen synthetic study inputs and replay the *existing* verified engine.

The dashboard is read-only: no clinical rules, thresholds, or study artifacts are
modified. An audit check prevents the UI from silently diverging from the M4
results on which the October 2026 manuscript is based.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
import csv
import json

from src.core.models import PatientProfile, Reading
from src.evaluation.metrics import EvaluatedReading, evaluate_cohort
from src.simulation.generator import SimulationConfig, SyntheticCohort

ROOT = Path(__file__).resolve().parents[2]
M3_DIR = Path('outputs/m3_seed5632026_n30_d30')
M4_DIR = Path('outputs/m4_eval_seed5632026_n30_d30')
M6_DIR = Path('outputs/m6_alert_strategy_seed5632026')


@dataclass(frozen=True)
class ResearchData:
    profiles: dict[str, PatientProfile]
    readings: dict[str, Reading]
    decisions: dict[str, EvaluatedReading]
    patient_readings: dict[str, tuple[str, ...]]
    scenario_readings: dict[str, str]


def _jsonl(path: Path) -> list[dict]:
    with path.open(encoding='utf-8') as file:
        return [json.loads(line) for line in file if line.strip()]


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding='utf-8', newline='') as file:
        return list(csv.DictReader(file))


@lru_cache(maxsize=2)
def load_research_data(root: Path = ROOT) -> ResearchData:
    """Replay all 2,700 readings in patient/time order and compare every M4 audit row."""
    root = Path(root)
    folder = root / M3_DIR
    profiles_list = [PatientProfile(**d) for d in _jsonl(folder / 'profiles.jsonl')]
    readings_list = []
    for data in _jsonl(folder / 'readings.jsonl'):
        data['timestamp'] = datetime.fromisoformat(data['timestamp'])
        data['symptoms'] = frozenset(data['symptoms'])
        readings_list.append(Reading(**data))
    profiles = {p.patient_id: p for p in profiles_list}
    readings = {r.reading_id: r for r in readings_list}
    if len(profiles) != len(profiles_list) or len(readings) != len(readings_list):
        raise ValueError('Duplicate synthetic patient/reading ID')

    # The cohort object reuses the existing metrics.evaluate_cohort() path.
    cohort = SyntheticCohort(SimulationConfig(), profiles_list, readings_list, [])
    evaluated = evaluate_cohort(cohort)
    decisions = {e.reading.reading_id: e for e in evaluated}
    audit = _read_csv(root / M4_DIR / 'revised_reading_audit.csv')
    if len(audit) != len(readings):
        raise ValueError('M4 audit is not the same size as the synthetic cohort')
    for row in audit:
        observed = decisions.get(row['reading_id'])
        if observed is None:
            raise ValueError(f"Unknown reading in M4 audit: {row['reading_id']}")
        for status, col in (('pushed', 'pushed_rule_ids'),
                            ('suppressed', 'suppressed_rule_ids'),
                            ('logged', 'logged_rule_ids')):
            actual = ';'.join(d.rule_id for d in observed.decisions if d.status == status)
            if actual != row[col]:
                raise ValueError(f"M4 audit mismatch at {row['reading_id']}: {status}")

    by_patient: dict[str, list[str]] = {pid: [] for pid in profiles}
    for r in sorted(readings_list, key=lambda r: (r.patient_id, r.timestamp, r.reading_id)):
        by_patient[r.patient_id].append(r.reading_id)
    labels = _read_csv(folder / 'scenario_labels.csv')
    scenarios = {r['scenario']: r['reading_id'] for r in labels}
    if len(scenarios) != len(labels):
        raise ValueError('Expected unique illustrative scenario names')
    return ResearchData(profiles, readings, decisions,
                        {pid: tuple(rids) for pid, rids in by_patient.items()}, scenarios)


@lru_cache(maxsize=2)
def load_policy_results(root: Path = ROOT) -> tuple[dict, ...]:
    """Use measured M6 shadow-replay results, not estimated or live policy outputs."""
    rows = _read_csv(Path(root) / M6_DIR / 'strategy_summary.csv')
    expected = ('A_original', 'B_72h', 'C_pattern')
    if tuple(row['policy'] for row in rows) != expected:
        raise ValueError('Unexpected M6 strategy rows')
    count_cols = ('bp_pushes', 'bp_episodes', 'bp_episodes_with_at_least_one_push',
                  'bp_repeat_pushes_within_episode', 'total_pushes_including_fixed_nonbp',
                  'nonbp_pushed_unchanged', 'bp_measurements', 'bp_priority_suppressed')
    converted = []
    for row in rows:
        converted.append({**row, **{name: int(row[name]) for name in count_cols}})
    if any(r['bp_episodes'] != converted[0]['bp_episodes'] for r in converted):
        raise ValueError('Expected the same episodes across M6 scenarios')
    return tuple(converted)


@lru_cache(maxsize=2)
def load_sensitivity_results(root: Path = ROOT) -> tuple[dict, ...]:
    return tuple(_read_csv(Path(root) / M6_DIR / 'strategy_sensitivity.csv'))
