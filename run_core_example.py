"""Quick runnable check: python run_core_example.py (no dependencies)."""
from datetime import datetime
from src.core import PatientProfile, Reading, evaluate, render

patient = PatientProfile(patient_id="SYN-001", age=76, chronic_conditions=3)
reading = Reading(reading_id="READ-001", patient_id="SYN-001",
                  timestamp=datetime(2026, 10, 13, 12), glucose_mg_dl=85,
                  timing="fasting", medication="unknown")
print("RESEARCH SYNTHETIC DATA ONLY - NOT FOR CLINICAL CARE")
for item in evaluate(patient, reading, history=[]):
    print(f"{item.rule_id}: {item.status} | {item.evidence}")
    if item.status == "pushed":
        print(render(item))
