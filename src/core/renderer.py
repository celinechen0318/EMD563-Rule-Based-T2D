"""Stable patient text rendering; never silently changes clinical actions.

Future Mistral adapters may modify only non-safety copy and must have a verified
fallback. Until such a verifier exists, render() returns the audited template.
"""
from .models import Intervention


def render(intervention: Intervention, context: dict | None = None) -> str:
    if intervention.status != "pushed":
        raise ValueError("Only pushed messages may be displayed")
    # No model is loaded or claimed to be integrated in this milestone.
    return intervention.action_text
