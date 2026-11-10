"""Reproducible, RESEARCH-ONLY synthetic longitudinal data for EMD 563.

No records are real patients and no distribution is estimated from clinical data.
Every numerical pattern/probability below is a declared simulation assumption.
The generator NEVER calls or derives expected decisions from the rule engine.
Scenario labels describe deliberate injections, not independent clinical truth.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time, timedelta
from hashlib import sha256
import csv
import io
import json
import math
from pathlib import Path
import random
from typing import Any

from src.core.classification import classify_health
from src.core.guidelines import glucose_goal
from src.core.models import PatientProfile, Reading

GENERATOR_VERSION = "synthetic-m3-v1"
GROUPS = ("standard", "healthy", "complex", "very_complex")
DEFAULT_MIX = (0.10, 0.35, 0.35, 0.20)
TIMING_SCHEDULE = (
    ("fasting", time(7, 0)),
    ("postprandial_2h", time(14, 0)),
    ("bedtime", time(21, 0)),
)
# Deliberate scenario injections, independent from evaluate() and actual rule outputs.
# Each scenario changes exactly one preexisting reading (except the paired BP episode).
INJECTION_PLAN = (
    ("hypo_plus_missed", 4, "fasting", 0),
    ("confusion_plus_low", 8, "bedtime", 1),
    ("marked_high_sedentary", 12, "postprandial_2h", 2),
    ("above_target_plus_high_bp", 16, "fasting", 3),
    ("below_target_not_hypo", 19, "fasting", 4),
    ("missing_glucose", 22, "postprandial_2h", 5),
    ("repeat_bp_am", 25, "fasting", 6),
    ("repeat_bp_pm", 25, "postprandial_2h", 6),
)


@dataclass(frozen=True)
class SimulationConfig:
    patients: int = 30
    days: int = 30
    seed: int = 5632026
    start_date: date = date(2026, 10, 1)
    group_mix: tuple[float, float, float, float] = DEFAULT_MIX
    inject_scenarios: bool = True
    missing_glucose_probability: float = 0.008
    missing_timing_probability: float = 0.004

    def __post_init__(self) -> None:
        if not 1 <= self.patients <= 100_000 or not 1 <= self.days <= 366:
            raise ValueError("patients must be 1..100000 and days 1..366")
        if not isinstance(self.seed, int) or not isinstance(self.start_date, date):
            raise ValueError("seed must be int, start_date must be date")
        if len(self.group_mix) != len(GROUPS) or any(
            not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 for x in self.group_mix
        ) or not math.isclose(sum(self.group_mix), 1.0, abs_tol=1e-9):
            raise ValueError("group_mix must be 4 nonnegative proportions summing to one")
        for value in (self.missing_glucose_probability, self.missing_timing_probability):
            if not isinstance(value, (float, int)) or not 0 <= value <= 1:
                raise ValueError("missingness probabilities must be in [0,1]")
        if self.missing_glucose_probability + self.missing_timing_probability > 1:
            raise ValueError("missing glucose and missing timing probabilities must sum to <=1")


@dataclass(frozen=True)
class ScenarioLabel:
    reading_id: str
    patient_id: str
    scenario: str
    source: str = "deliberate_injection_not_gold_standard"


@dataclass
class SyntheticCohort:
    config: SimulationConfig
    profiles: list[PatientProfile]
    readings: list[Reading]
    labels: list[ScenarioLabel]

    def report(self) -> dict[str, Any]:
        """Descriptive *generation* stats, not clinical-accuracy metrics."""
        group_counts = Counter(classify_health(p) for p in self.profiles)
        injected = Counter(x.scenario for x in self.labels)
        return {
            "generator_version": GENERATOR_VERSION,
            "research_only": True,
            "seed": self.config.seed,
            "patients": len(self.profiles),
            "readings": len(self.readings),
            "days": self.config.days,
            "readings_per_patient_per_day": len(TIMING_SCHEDULE),
            "start_date": self.config.start_date.isoformat(),
            "groups": {name: group_counts[name] for name in GROUPS},
            "injected_scenarios": dict(sorted(injected.items())),
            "missing_glucose": sum(r.glucose_mg_dl is None for r in self.readings),
            "missing_timing": sum(r.timing is None for r in self.readings),
            "assumptions": [
                "All participants, disease severities and values are synthetic, not empirically calibrated.",
                "Health-status group is derived from synthetic functional, cognitive and comorbidity fields.",
                "Patient intercept, daily AR(1) residual and meal-time effects generate correlated readings.",
                "The AR coefficient (0.72), means, spreads and event probabilities are project assumptions.",
                "Individual action eligibility is simulated and is not a clinical exercise clearance.",
                "Labels only identify deliberate generator modifications; they are not clinical ground truth.",
                "The generator does not incorporate rule-engine outputs or validate intervention safety.",
            ],
            "generation_settings": {
                "group_mix": list(self.config.group_mix),
                "inject_scenarios": self.config.inject_scenarios,
                "missing_glucose_probability": self.config.missing_glucose_probability,
                "missing_timing_probability": self.config.missing_timing_probability,
            },
        }


def _draw_group(rng: random.Random, mix: tuple[float, ...]) -> str:
    value = rng.random()
    running = 0.0
    for group, probability in zip(GROUPS, mix):
        running += probability
        if value < running:
            return group
    return GROUPS[-1]


def _profile(rng: random.Random, patient_id: str, group: str) -> PatientProfile:
    # A selected archetype determines *underlying synthetic attributes*, not a
    # preassigned clinical label. We then check classification for consistency.
    common: dict[str, Any] = {
        "patient_id": patient_id,
        "bmi": round(min(43.0, max(18.0, rng.gauss(28.2, 4.4))), 1),
        "family_history": rng.random() < 0.38,
    }
    if group == "standard":
        common.update(age=rng.randint(40, 64), chronic_conditions=rng.randint(0, 2),
                      on_hypo_risk_meds=rng.random() < 0.20,
                      activity_cleared=(rng.random() < 0.50))
    elif group == "healthy":
        common.update(age=rng.randint(65, 88), chronic_conditions=rng.randint(0, 2),
                      on_hypo_risk_meds=rng.random() < 0.26,
                      activity_cleared=(rng.random() < 0.42))
    elif group == "complex":
        complexity = rng.choice(("conditions", "cognition", "iadl"))
        common.update(age=rng.randint(65, 92),
                      chronic_conditions=(rng.randint(3, 5) if complexity == "conditions" else rng.randint(1, 2)),
                      cognitive_status="mild_moderate" if complexity == "cognition" else "intact",
                      iadl_impairments=2 if complexity == "iadl" else rng.randint(0, 1),
                      on_hypo_risk_meds=rng.random() < 0.43,
                      activity_cleared=(rng.random() < 0.18))
    else:
        reason = rng.choice(("adl", "cognition", "end_stage", "long_term_care"))
        common.update(age=rng.randint(70, 96), chronic_conditions=rng.randint(1, 5),
                      adl_impairments=2 if reason == "adl" else rng.randint(0, 1),
                      cognitive_status="moderate_severe" if reason == "cognition" else "intact",
                      end_stage_illness=(reason == "end_stage"),
                      long_term_care=(reason == "long_term_care"),
                      on_hypo_risk_meds=rng.random() < 0.55,
                      activity_cleared=False)
    profile = PatientProfile(**common)
    if classify_health(profile) != group:
        raise RuntimeError(f"Generated profile does not classify consistently: {patient_id}")
    return profile


def _bounded_glucose(value: float) -> float:
    # Valid-range clipping is an explicit simulation assumption, not physiology.
    return round(max(40.0, min(value, 390.0)), 1)


def _bounded_bp(value: float, lo: int, hi: int) -> int:
    return round(max(lo, min(hi, value)))


def _daily_readings(rng: random.Random, profile: PatientProfile, cfg: SimulationConfig) -> list[Reading]:
    status = classify_health(profile)
    baseline_means = {"standard": 108, "healthy": 114, "complex": 133, "very_complex": 151}
    baseline = rng.gauss(baseline_means[status], 16)
    patient_bp = rng.gauss(124 if status in ("standard", "healthy") else 134, 12)
    patient_variation = {"standard": 8, "healthy": 10, "complex": 13, "very_complex": 16}[status]
    ar = rng.gauss(0, patient_variation)
    rows: list[Reading] = []
    for day_index in range(cfg.days):
        # Positive day-to-day serial dependence (project assumption).
        ar = 0.72 * ar + math.sqrt(1 - 0.72 ** 2) * rng.gauss(0, patient_variation)
        day = cfg.start_date + timedelta(days=day_index)
        for index, (timing, clock) in enumerate(TIMING_SCHEDULE):
            meal_effect = {"fasting": 0, "postprandial_2h": 45, "bedtime": 20}[timing]
            g = _bounded_glucose(baseline + ar + meal_effect + rng.gauss(0, patient_variation * 0.7))
            missing_draw = rng.random()
            if missing_draw < cfg.missing_glucose_probability:
                g = None
            elif missing_draw < cfg.missing_glucose_probability + cfg.missing_timing_probability:
                timing = None
            # Generic self-reported behavior; not necessarily causally linked to glucose.
            med_draw = rng.random()
            medication = "missed" if med_draw < 0.035 else ("unknown" if med_draw < 0.065 else "taken")
            activity = "sedentary" if rng.random() < 0.60 else "active"
            systolic = (_bounded_bp(patient_bp + rng.gauss(0, 7), 75, 220)
                        if index == 0 else None)
            diastolic = (_bounded_bp((patient_bp * 0.54 + 12) + rng.gauss(0, 5), 40, 140)
                         if index == 0 else None)
            symptoms = frozenset({"shaky"}) if g is not None and g < 70 and rng.random() < 0.30 else frozenset()
            rows.append(Reading(
                reading_id=f"{profile.patient_id}-D{day_index+1:03d}-R{index+1}",
                patient_id=profile.patient_id,
                timestamp=datetime.combine(day, clock),
                glucose_mg_dl=g,
                timing=timing,
                medication=medication,
                activity=activity,
                symptoms=symptoms,
                bp_systolic=systolic,
                bp_diastolic=diastolic,
            ))
    return rows


def _with_injections(profiles: list[PatientProfile], readings: list[Reading],
                     cfg: SimulationConfig) -> tuple[list[Reading], list[ScenarioLabel]]:
    if not cfg.inject_scenarios:
        return readings, []
    index_by_id = {r.reading_id: i for i, r in enumerate(readings)}
    labels = []
    for scenario, day, timing, patient_index in INJECTION_PLAN:
        if day >= cfg.days:
            continue  # Short runs are valid; skipped injections are disclosed in manifest.
        profile = profiles[patient_index % len(profiles)]
        position = next(i for i, (kind, _) in enumerate(TIMING_SCHEDULE) if kind == timing)
        rid = f"{profile.patient_id}-D{day+1:03d}-R{position+1}"
        i = index_by_id[rid]
        old = readings[i]
        changes: dict[str, Any] = {"timing": timing, "symptoms": frozenset(), "medication": "taken"}
        if scenario == "hypo_plus_missed":
            changes.update(glucose_mg_dl=62.0, medication="missed", activity="sedentary")
        elif scenario == "confusion_plus_low":
            changes.update(glucose_mg_dl=49.0,
                           symptoms=frozenset({"confused", "unable_to_self_treat"}))
        elif scenario == "marked_high_sedentary":
            changes.update(glucose_mg_dl=280.0, activity="sedentary")
        elif scenario == "above_target_plus_high_bp":
            goal = glucose_goal(classify_health(profile), timing)
            changes.update(glucose_mg_dl=float(min(goal.high + 25, 240)),
                           bp_systolic=148, bp_diastolic=94, activity="sedentary")
        elif scenario == "below_target_not_hypo":
            goal = glucose_goal(classify_health(profile), timing)
            assert goal.low is not None
            changes.update(glucose_mg_dl=float(max(72, goal.low - 6)))
        elif scenario == "missing_glucose":
            changes.update(glucose_mg_dl=None)
        elif scenario in ("repeat_bp_am", "repeat_bp_pm"):
            changes.update(glucose_mg_dl=120.0, bp_systolic=149, bp_diastolic=94,
                           activity="active")
        else:
            raise AssertionError(f"unknown injection {scenario}")
        readings[i] = replace(old, **changes)
        labels.append(ScenarioLabel(rid, profile.patient_id, scenario))
    return readings, labels


def generate_cohort(cfg: SimulationConfig | None = None) -> SyntheticCohort:
    cfg = cfg or SimulationConfig()
    rng = random.Random(cfg.seed)  # local RNG: no interference with global random state
    profiles: list[PatientProfile] = []
    readings: list[Reading] = []
    for patient_number in range(cfg.patients):
        group = _draw_group(rng, cfg.group_mix)
        profile = _profile(rng, f"SYN-{patient_number+1:05d}", group)
        profiles.append(profile)
        readings.extend(_daily_readings(rng, profile, cfg))
    readings, labels = _with_injections(profiles, readings, cfg)
    return SyntheticCohort(cfg, profiles, readings, labels)


def _json_line(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"


def _csv_payload(headers: list[str], rows: list[list[Any]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def build_export(cohort: SyntheticCohort) -> dict[str, bytes]:
    """Pure export; no calls to a clinical rule engine or disk writes."""
    p_lines = []
    for p in cohort.profiles:
        # Keep persisted input schema exactly aligned with PatientProfile.
        # Group is derived by classification.py, never a field fed into the engine.
        p_lines.append(_json_line(asdict(p)))
    profiles_bytes = "".join(p_lines).encode("utf-8")
    reading_headers = ["reading_id", "patient_id", "timestamp", "glucose_mg_dl", "timing",
                       "medication", "activity", "symptoms", "bp_systolic", "bp_diastolic", "insulin_uiu_ml"]
    read_rows = []
    read_lines = []
    for r in cohort.readings:
        typed_row = asdict(r)
        typed_row["timestamp"] = r.timestamp.isoformat()
        typed_row["symptoms"] = sorted(r.symptoms)
        read_lines.append(_json_line(typed_row))
        read_rows.append([r.reading_id, r.patient_id, r.timestamp.isoformat(),
                          "" if r.glucose_mg_dl is None else r.glucose_mg_dl,
                          "" if r.timing is None else r.timing, r.medication, r.activity,
                          ";".join(sorted(r.symptoms)),
                          "" if r.bp_systolic is None else r.bp_systolic,
                          "" if r.bp_diastolic is None else r.bp_diastolic,
                          "" if r.insulin_uiu_ml is None else r.insulin_uiu_ml])
    labels_bytes = _csv_payload(["reading_id", "patient_id", "scenario", "source"],
                                [[l.reading_id, l.patient_id, l.scenario, l.source] for l in cohort.labels])
    outputs = {
        "profiles.jsonl": profiles_bytes,
        "readings.jsonl": "".join(read_lines).encode("utf-8"),
        "readings.csv": _csv_payload(reading_headers, read_rows),
        "scenario_labels.csv": labels_bytes,
    }
    manifest = cohort.report()
    manifest["files_sha256"] = {name: sha256(raw).hexdigest() for name, raw in outputs.items()}
    manifest["expected_injections_if_days_ge_26"] = len(INJECTION_PLAN)
    outputs["manifest.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False,
                                           sort_keys=True) + "\n").encode("utf-8")
    return outputs


def export_cohort(cohort: SyntheticCohort, directory: str | Path) -> dict[str, str]:
    """Writes known generated files only. Exact re-runs are idempotent.

    Existing files with different content are NEVER silently overwritten.
    Original legacy database and legacy CSV are not touched.
    """
    folder = Path(directory).expanduser().resolve()
    payloads = build_export(cohort)
    # Validate collisions *before* writing anything, preventing partial overwrite.
    for name, raw in payloads.items():
        path = folder / name
        if path.exists() and (not path.is_file() or path.read_bytes() != raw):
            raise FileExistsError(f"Refusing to overwrite differing output: {path}")
    folder.mkdir(parents=True, exist_ok=True)
    for name, raw in payloads.items():
        dest = folder / name
        if not dest.exists():
            dest.write_bytes(raw)
    return {name: str(folder / name) for name in payloads}
