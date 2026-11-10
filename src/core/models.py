"""Stable interface among data generation, storage, rules, and text rendering.

Clinical and demographic values are synthetic. Fields without observed values must
not be invented. Existing 2026-02 legacy database format will be migrated later.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

VALID_TIMINGS = frozenset({"fasting", "preprandial", "postprandial_2h", "bedtime"})
VALID_COGNITION = frozenset({"intact", "mild_moderate", "moderate_severe"})
VALID_MEDICATION = frozenset({"taken", "missed", "unknown"})
VALID_ACTIVITY = frozenset({"sedentary", "active", "unknown"})
VALID_SYMPTOMS = frozenset({"dizzy", "shaky", "sweating", "confused", "unable_to_self_treat"})


@dataclass(frozen=True)
class PatientProfile:
    patient_id: str
    age: int
    chronic_conditions: int = 0
    iadl_impairments: int = 0  # research-specific operational choice, NOT direct ADA definition
    adl_impairments: int = 0
    cognitive_status: str = "intact"
    end_stage_illness: bool = False
    long_term_care: bool = False
    on_hypo_risk_meds: bool = False
    bmi: float | None = None
    family_history: bool | None = None
    # True means manually indicated as eligible for gentle exercise *for the demo*;
    # unknown/False will NEVER cause automatic exercise recommendation.
    activity_cleared: bool | None = None

    def __post_init__(self):
        if not self.patient_id or not 18 <= self.age <= 110:
            raise ValueError("patient_id required, age must be 18-110")
        if min(self.chronic_conditions, self.iadl_impairments, self.adl_impairments) < 0:
            raise ValueError("impairment and chronic-condition counts must be nonnegative")
        if self.cognitive_status not in VALID_COGNITION:
            raise ValueError("invalid cognitive_status")
        if self.bmi is not None and not 10 <= self.bmi <= 90:
            raise ValueError("invalid BMI")


@dataclass(frozen=True)
class Reading:
    reading_id: str
    patient_id: str
    timestamp: datetime
    glucose_mg_dl: float | None
    timing: str | None
    medication: str = "unknown"
    activity: str = "unknown"
    symptoms: frozenset[str] = field(default_factory=frozenset)
    bp_systolic: int | None = None
    bp_diastolic: int | None = None
    # Insulin is not used for intervention decisions (research-only variable).
    insulin_uiu_ml: float | None = None

    def __post_init__(self):
        if not self.reading_id or not self.patient_id:
            raise ValueError("reading_id and patient_id required")
        if not isinstance(self.timestamp, datetime):
            raise ValueError("timestamp must be datetime")
        if self.timing is not None and self.timing not in VALID_TIMINGS:
            raise ValueError("unknown timing code")
        if self.medication not in VALID_MEDICATION or self.activity not in VALID_ACTIVITY:
            raise ValueError("invalid activity or medication enum")
        # Avoid false normal conditions from silently accepted misspelled symptoms.
        if not set(self.symptoms).issubset(VALID_SYMPTOMS):
            raise ValueError("unrecognized symptoms")
        if self.glucose_mg_dl is not None and not 0 < self.glucose_mg_dl <= 1000:
            raise ValueError("glucose outside validation range; review data quality")
        if self.bp_systolic is not None and not 40 <= self.bp_systolic <= 300:
            raise ValueError("invalid systolic pressure")
        if self.bp_diastolic is not None and not 20 <= self.bp_diastolic <= 220:
            raise ValueError("invalid diastolic pressure")


@dataclass(frozen=True)
class SentEvent:
    """An immutable historical record; `pushed` messages alone count for cooldown."""
    rule_id: str
    timestamp: datetime
    status: str


@dataclass(frozen=True)
class Intervention:
    rule_id: str
    intervention_type: str
    priority: int
    action_key: str
    action_text: str
    trigger_values: dict[str, Any]
    evidence: str
    safety_flag: bool
    llm_rewritable: bool
    status: str = "pushed"  # pushed | suppressed | logged
    reason_code: str | None = None
    suppressed_by: str | None = None

    def __post_init__(self):
        if self.safety_flag and self.llm_rewritable:
            raise ValueError("Safety text must not be rewritable")
        if self.status not in {"pushed", "suppressed", "logged"}:
            raise ValueError("invalid rule status")
