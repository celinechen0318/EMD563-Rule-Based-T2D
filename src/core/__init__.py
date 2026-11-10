"""Independent, testable rule-based T2D intervention prototype core.

Research prototype only; never use for individual patient care.
"""
from .classification import classify_health
from .engine import evaluate
from .models import Intervention, PatientProfile, Reading, SentEvent
from .renderer import render

__all__ = ["classify_health", "evaluate", "Intervention", "PatientProfile", "Reading", "SentEvent", "render"]
