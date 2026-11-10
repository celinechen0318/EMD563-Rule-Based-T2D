"""Presentation-only helpers for the synthetic EMD 563 Streamlit demonstration.

No medical thresholds, rule ordering, inputs, or study results are changed here.
All patient-facing text must still come from src.core.render().
"""
from __future__ import annotations

GUIDED_READING_ID = 'SYN-00009-D005-R2'

SHORT_POLICY_LABELS = {
    'A_original': 'A · 24h',
    'B_72h': 'B · 72h',
    'C_pattern': 'C · Episode',
}


def guided_reading_id(data) -> str:
    """Choose a reproducible real row from the original 30-person cohort."""
    reading = data.readings[GUIDED_READING_ID]
    profile = data.profiles[reading.patient_id]
    outputs = data.decisions[GUIDED_READING_ID].decisions
    if profile.age < 65 or not any(
        d.rule_id == 'GLU-03' and d.status == 'pushed' for d in outputs
    ):
        raise ValueError('Expected guided older-adult scenario is unavailable')
    return GUIDED_READING_ID


def message_heading(intervention) -> str:
    """Non-clinical labels; never modify intervention.action_text."""
    if intervention.safety_flag:
        return 'Important safety message'
    return {
        'blood_pressure': 'Blood-pressure reminder',
        'medication': 'Medication reminder',
        'glucose': 'Glucose guidance',
        'activity': 'Activity suggestion',
        'lifestyle': 'Gentle activity suggestion',
    }.get(intervention.intervention_type, 'Your next step')


def message_style(intervention) -> str:
    """One of three visual themes, independent of decision logic."""
    if intervention.safety_flag:
        return 'safety'
    if intervention.intervention_type == 'blood_pressure':
        return 'bp'
    return 'routine'
