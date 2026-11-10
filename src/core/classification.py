"""Operational (not clinically validated) categorization for synthetic scenarios."""
from .models import PatientProfile


def classify_health(profile: PatientProfile) -> str:
    if profile.age < 65:
        return "standard"
    if (profile.long_term_care or profile.end_stage_illness
            or profile.cognitive_status == "moderate_severe"
            or profile.adl_impairments >= 2):
        return "very_complex"
    if (profile.chronic_conditions >= 3
            or profile.cognitive_status == "mild_moderate"
            or profile.iadl_impairments >= 2):
        return "complex"
    return "healthy"


CLASSIFICATION_LIMITATION = (
    "Research simplification of ADA 2026 Table 13.2. For complex/very-complex "
    "patients the table's ADL criteria overlap; precedence and >=2 IADL "
    "criteria here are operational project choices, not ADA's exact validated classifier."
)
