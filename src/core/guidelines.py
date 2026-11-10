"""Single source of thresholds for this RESEARCH DEMONSTRATION.

Only explicitly labelled values come from ADA 2026. Non-guideline thresholds,
behavioral actions, and meal-type extrapolations are marked RESEARCH ASSUMPTION.
Do not describe this module as an approved clinical decision support system.
"""
from dataclasses import dataclass

LOW_GLUCOSE = 70.0  # ADA 2026 Table 6.4: level 1 is <70 and >=54 mg/dL
VERY_LOW_GLUCOSE = 54.0  # ADA 2026 Table 6.4: level 2 is <54 mg/dL
HIGH_GLUCOSE_ESCALATION = 250.0  # RESEARCH ASSUMPTION for single reading; NOT ADA CGM TAR metric


@dataclass(frozen=True)
class Goal:
    low: int | None
    high: int
    upper_inclusive: bool
    evidence: str
    is_assumption: bool = False

    def above(self, glucose: float) -> bool:
        return glucose > self.high if self.upper_inclusive else glucose >= self.high

    def below(self, glucose: float) -> bool:
        return self.low is not None and glucose < self.low


# ADA 2026 Table 13.2 fasting/preprandial and bedtime goals for older adults.
# ADA Table 6.3 for nonpregnant adults generic preprandial / postprandial goals.
# Postprandial older goals are deliberately labelled *assumptions*; not ADA 13.2.
_GOALS = {
    "standard": {
        "fasting": Goal(80, 130, True, "ADA2026 Table 6.3"),
        "preprandial": Goal(80, 130, True, "ADA2026 Table 6.3"),
        "bedtime": Goal(80, 180, True, "RESEARCH ASSUMPTION (healthy older bedtime goal)", True),
        "postprandial_2h": Goal(None, 180, False, "ADA2026 Table 6.3 (<180 mg/dL)"),
    },
    "healthy": {
        "fasting": Goal(80, 130, True, "ADA2026 Table 13.2"),
        "preprandial": Goal(80, 130, True, "ADA2026 Table 13.2"),
        "bedtime": Goal(80, 180, True, "ADA2026 Table 13.2"),
        "postprandial_2h": Goal(None, 180, True, "RESEARCH ASSUMPTION (postmeal <=180)", True),
    },
    "complex": {
        "fasting": Goal(90, 150, True, "ADA2026 Table 13.2"),
        "preprandial": Goal(90, 150, True, "ADA2026 Table 13.2"),
        "bedtime": Goal(100, 180, True, "ADA2026 Table 13.2"),
        "postprandial_2h": Goal(None, 180, True, "RESEARCH ASSUMPTION (postmeal <=180)", True),
    },
    "very_complex": {
        "fasting": Goal(100, 180, True, "ADA2026 Table 13.2"),
        "preprandial": Goal(100, 180, True, "ADA2026 Table 13.2"),
        "bedtime": Goal(110, 200, True, "ADA2026 Table 13.2"),
        "postprandial_2h": Goal(None, 200, True, "RESEARCH ASSUMPTION (postmeal <=200)", True),
    },
}

# High BP threshold is evaluated as systolic >= target OR diastolic >= target;
# no treatment is prescribed by the prototype.
_BP_UPPER_EXCLUSIVE = {
    "standard": (130, 80, "ADA2026 section 10; person-specific considerations"),
    "healthy": (130, 80, "ADA2026 Table 13.2"),
    "complex": (130, 80, "ADA2026 Table 13.2"),
    "very_complex": (140, 90, "ADA2026 Table 13.2"),
}


def glucose_goal(status: str, timing: str) -> Goal:
    return _GOALS[status][timing]


def bp_goal(status: str) -> tuple[int, int, str]:
    return _BP_UPPER_EXCLUSIVE[status]
