"""Pre-specified scenario assertions kept independent of generator scenario tags.

The expected statuses live in evaluation/manual_cases.json and were authored
from the documented rule specification, never copied from evaluate() outputs.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path

from src.core.engine import evaluate
from src.core.models import PatientProfile, Reading, SentEvent

DEFAULT_FIXTURE = Path(__file__).resolve().parents[2] / 'evaluation' / 'manual_cases.json'


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    passed: bool
    expected: dict[str, list[str]]
    observed: dict[str, list[str]]
    case_note: str


def load_cases(path: str | Path = DEFAULT_FIXTURE) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    ids = [case['case_id'] for case in data]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate hand-authored case IDs')
    for case in data:
        if set(case['expected']) != {'pushed','suppressed','logged'}:
            raise ValueError(f"Missing expected status in {case['case_id']}")
        for group in case['expected'].values():
            if len(group) != len(set(group)):
                raise ValueError('Duplicate expected rule ID')
    return data


def verify_cases(path: str | Path = DEFAULT_FIXTURE) -> list[CaseResult]:
    results = []
    for case in load_cases(path):
        profile = PatientProfile(**{'patient_id': case['case_id'], **case.get('profile', {})})
        sample = case['reading']
        reading = Reading(
            **{'reading_id': f"{case['case_id']}-R1", 'patient_id': profile.patient_id,
               'timestamp': datetime.fromisoformat(case.get('timestamp', '2026-10-01T07:00:00')),
               **{k: (frozenset(v) if k == 'symptoms' else v) for k,v in sample.items()}}
        )
        history = [SentEvent(item['rule_id'], datetime.fromisoformat(item['timestamp']), 'pushed')
                   for item in case.get('history', [])]
        decisions = evaluate(profile, reading, history)
        observed = {key: sorted(d.rule_id for d in decisions if d.status == key)
                    for key in ('pushed', 'suppressed', 'logged')}
        expected = {key: sorted(case['expected'][key]) for key in ('pushed','suppressed','logged')}
        results.append(CaseResult(case['case_id'], observed == expected,
                                  expected, observed, case.get('note', '')))
    return results
