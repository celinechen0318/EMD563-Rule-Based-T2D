"""Deterministic, auditable rule engine for *synthetic* scenario testing.

Scope: preliminary implementation/edge-case verification, NOT clinical validation.
All outward-facing messages are fixed controlled text at this stage.
"""
from dataclasses import replace
from datetime import timedelta
from typing import Sequence

from .classification import classify_health
from .guidelines import (LOW_GLUCOSE, VERY_LOW_GLUCOSE,
                         HIGH_GLUCOSE_ESCALATION, glucose_goal, bp_goal)
from .models import Intervention, PatientProfile, Reading, SentEvent


def _rule(rule_id, kind, priority, action_key, text, evidence, *,
          safety=False, rewritable=False, triggers=None):
    return Intervention(rule_id, kind, priority, action_key, text, triggers or {},
                        evidence, safety, rewritable)


def _mark(rule: Intervention, status: str, reason: str, by: str | None = None):
    return replace(rule, status=status, reason_code=reason, suppressed_by=by)


def _cooldown(rule: Intervention, at, history: Sequence[SentEvent]) -> bool:
    intervals = {"GLU-03": timedelta(days=1),
                 "BP-01": timedelta(days=1)}
    period = intervals.get(rule.rule_id)
    if period is None:
        return False
    # GLU-03 permits at most 2 reminders in a rolling 24-hour window.
    allowed = 2 if rule.rule_id == "GLU-03" else 1
    n = sum(1 for event in history
            if event.rule_id == rule.rule_id and event.status == "pushed"
            and timedelta(0) <= at - event.timestamp < period)
    return n >= allowed


def evaluate(profile: PatientProfile, reading: Reading,
             history: Sequence[SentEvent]) -> list[Intervention]:
    """Evaluate every applicable rule then record suppression/cooldown decisions.

    `history=[]` explicitly represents a new record with no prior pushes.
    A missing/unavailable history must NOT be silently treated as empty.
    Caller stores *all* output statuses; only pushed are shown to a user.
    """
    if history is None:
        raise ValueError("history unavailable: provide [] for confirmed first reading")
    if profile.patient_id != reading.patient_id:
        raise ValueError("profile/reading patient ID mismatch")

    results: list[Intervention] = []
    status = classify_health(profile)
    g = reading.glucose_mg_dl
    symptoms = reading.symptoms

    emergency = bool(symptoms & {"confused", "unable_to_self_treat"})
    if emergency:
        results.append(_rule(
            "SAF-01", "safety", 0, "emergency_assistance",
            "Emergency: get immediate help from a caregiver or emergency services. "
            "Do not give anything by mouth if the person cannot safely swallow.",
            "ADA2026 Table 6.4 (severe hypoglycemia definition); emergency escalation is a safety-design choice",
            safety=True, triggers={"symptoms": sorted(symptoms)}))

    # Glucose hypoglycemia alerts apply regardless of time of day. Even if
    # `timing` is missing, the absolute safety threshold is still evaluated.
    if g is not None and g < VERY_LOW_GLUCOSE:
        results.append(_rule(
            "SAF-02", "safety", 0, "severe_low_glucose",
            "Low glucose (<54 mg/dL). If conscious and able to swallow safely, "
            "follow the glucose treatment instructions in the clinical care plan "
            "and recheck after 15 minutes. Seek prompt clinical assistance.",
            "ADA2026 Table 6.4; Recommendation 6.15; clinician-specific plan needed",
            safety=True, triggers={"glucose_mg_dl": g, "threshold": VERY_LOW_GLUCOSE}))
    elif g is not None and g < LOW_GLUCOSE:
        results.append(_rule(
            "SAF-03", "safety", 0, "low_glucose",
            "Low glucose (<70 mg/dL). If conscious and able to swallow safely, "
            "follow the glucose treatment instructions in the clinical care plan "
            "and recheck after 15 minutes.",
            "ADA2026 Table 6.4; Recommendation 6.15; clinician-specific plan needed",
            safety=True, triggers={"glucose_mg_dl": g, "threshold": LOW_GLUCOSE}))

    # Symptoms do not prove hypoglycemia and may need further evaluation.
    if not emergency and (g is None or g >= LOW_GLUCOSE) and symptoms & {"dizzy", "shaky", "sweating"}:
        results.append(_rule(
            "SAF-04", "safety", 1, "symptoms_review",
            "Symptoms reported. Pause activity, check the reading, and follow "
            "your care team's symptom plan. Seek medical advice if symptoms persist or worsen.",
            "RESEARCH SAFETY RULE; requires clinical review", safety=True,
            triggers={"symptoms": sorted(symptoms), "glucose_mg_dl": g}))

    if g is None:
        results.append(_rule("DATA-01", "data_quality", 4, "missing_glucose",
                             "Glucose reading missing; glucose-dependent advice was not evaluated.",
                             "RESEARCH DATA QUALITY RULE"))
    elif reading.timing is None:
        results.append(_rule("DATA-01", "data_quality", 4, "missing_timing",
                             "Meal timing missing; personalized glucose target comparison was not evaluated.",
                             "RESEARCH DATA QUALITY RULE"))

    # Markedly high glucose is handled without requiring meal timing;
    # the threshold is a RESEARCH ASSUMPTION, not an ADA clinical protocol.
    if g is not None and g > HIGH_GLUCOSE_ESCALATION:
        results.append(_rule(
            "GLU-02", "safety", 1, "marked_high_glucose",
            "Glucose is markedly elevated. Recheck as directed by the clinical "
            "care plan and contact the care team for guidance. Seek urgent "
            "assessment for concerning symptoms. Do not start an exercise "
            "prompt based on this reading.",
            "RESEARCH single-reading escalation threshold (>250); ADA2026 Table 6.2 is CGM TAR, not an action protocol",
            safety=True, triggers={"glucose_mg_dl": g, "project_threshold": HIGH_GLUCOSE_ESCALATION}))

    # Remaining glucose-target comparisons need timing and no absolute hypo.
    if (g is not None and reading.timing is not None
            and LOW_GLUCOSE <= g <= HIGH_GLUCOSE_ESCALATION):
        goal = glucose_goal(status, reading.timing)
        if goal.below(g):
            results.append(_rule(
                "GLU-01", "glucose", 2, "below_individual_target",
                "Glucose is below this profile's individualized target but is not "
                "classified as hypoglycemia solely from this value. Record it "
                "and discuss repeated readings with the care team.",
                goal.evidence, triggers={"glucose_mg_dl": g, "target_low": goal.low,
                                         "assumed_goal": goal.is_assumption}))
        elif goal.above(g):
            if reading.activity == "sedentary" and not symptoms and profile.activity_cleared is True:
                results.append(_rule(
                    "GLU-03", "lifestyle", 3, "consider_gentle_activity",
                    "This reading is above the selected target. If your "
                    "personal care plan allows it, consider gentle activity.",
                    "RESEARCH ACTION (not a prescribed intervention); ADA2026 Section 5 discusses physical activity",
                    rewritable=True, triggers={"glucose_mg_dl": g, "upper": goal.high,
                                                "upper_inclusive": goal.upper_inclusive,
                                                "activity_cleared": True}))
            else:
                results.append(_rule(
                    "GLU-04", "glucose", 4, "record_above_target",
                    "Above-target reading recorded; no automatic exercise advice because activity safety/eligibility is unknown or unconfirmed.",
                    "RESEARCH ACTION", triggers={"glucose_mg_dl": g, "upper": goal.high,
                                                  "activity_cleared": profile.activity_cleared}))

    if reading.medication == "missed":
        results.append(_rule(
            "MED-01", "medication", 2, "missed_medication",
            "Missed medication recorded. Follow the medication-specific missed-dose "
            "instructions from your prescribing clinician or pharmacist; do not "
            "double a dose unless they have specifically directed it.",
            "RESEARCH SAFETY TEMPLATE; medication-specific directions not evaluated",
            safety=True, triggers={"medication": "missed"}))

    if reading.bp_systolic is not None and reading.bp_diastolic is not None:
        s_target, d_target, evidence = bp_goal(status)
        if reading.bp_systolic >= s_target or reading.bp_diastolic >= d_target:
            results.append(_rule(
                "BP-01", "blood_pressure", 3, "bp_above_target",
                "This blood-pressure reading is above the selected target. "
                "Record and recheck it according to the care plan; discuss repeated elevations with the care team.",
                evidence, safety=False, triggers={"systolic": reading.bp_systolic,
                                                  "diastolic": reading.bp_diastolic,
                                                  "upper_exclusive": [s_target, d_target]}))

    # Priority and suppression: clinical-safety overrides first, only then
    # cooldown and at-most-two non-emergency messages per reading.
    active_ids = {r.rule_id for r in results}
    ranked = sorted(results, key=lambda r: (r.priority, r.rule_id))
    emergencies = [r for r in ranked if r.rule_id == "SAF-01"]
    immediate = [r for r in ranked if r.priority == 0]
    output = []
    pushed_count = 0
    for rule in ranked:
        if rule.intervention_type == "data_quality":
            # Record missing fields even when a safety event takes precedence.
            output.append(_mark(rule, "logged", "record_only"))
        elif rule.rule_id == "SAF-01":
            output.append(rule)
        elif emergencies:
            output.append(_mark(rule, "suppressed", "emergency_overrides_other_advice", "SAF-01"))
        elif immediate:
            if rule.priority == 0:
                output.append(rule)
            else:
                output.append(_mark(rule, "suppressed", "immediate_safety_priority", immediate[0].rule_id))
        elif rule.rule_id == "GLU-04" or rule.intervention_type == "data_quality":
            output.append(_mark(rule, "logged", "record_only"))
        elif "SAF-04" in active_ids and rule.rule_id == "GLU-03":
            output.append(_mark(rule, "suppressed", "symptoms_preclude_exercise", "SAF-04"))
        elif _cooldown(rule, reading.timestamp, history):
            output.append(_mark(rule, "logged", "cooldown"))
        elif pushed_count >= 2:
            output.append(_mark(rule, "logged", "max_messages_per_reading"))
        else:
            output.append(rule)
            pushed_count += 1
    return output
