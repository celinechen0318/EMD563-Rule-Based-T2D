"""Hand-specified boundary expectations, not copied from engine internals.

Covers clinical rule IMPLEMENTATION and safety routing with synthetic inputs.
Passing these tests is NOT evidence of real-world clinical effectiveness.
"""
import unittest
from datetime import datetime, timedelta
from dataclasses import replace

from src.core import PatientProfile, Reading, SentEvent, classify_health, evaluate, render
from src.core.guidelines import glucose_goal

AT = datetime(2026, 10, 13, 9, 0, 0)


def p(group="healthy", **kw):
    basic = {"patient_id": "SYN-1", "age": 73}
    if group == "standard":
        basic["age"] = 50
    elif group == "complex":
        basic["chronic_conditions"] = 3
    elif group == "very_complex":
        basic["long_term_care"] = True
    basic.update(kw)
    return PatientProfile(**basic)


def r(g=120, timing="fasting", **kw):
    vals = {"reading_id": "READ-1", "patient_id": "SYN-1", "timestamp": AT,
            "glucose_mg_dl": g, "timing": timing}
    vals.update(kw)
    return Reading(**vals)


def output(profile, reading, history=()):
    rows = evaluate(profile, reading, history=history)
    pushed = {item.rule_id for item in rows if item.status == "pushed"}
    logged = {item.rule_id for item in rows if item.status == "logged"}
    suppressed = {item.rule_id for item in rows if item.status == "suppressed"}
    return pushed, logged, suppressed, rows


class BoundaryCases(unittest.TestCase):
    def test_01_healthy_69_low(self):
        self.assertEqual(output(p(), r(69))[0], {"SAF-03"})

    def test_02_healthy_70_below_target_not_hypo(self):
        self.assertEqual(output(p(), r(70))[0], {"GLU-01"})

    def test_03_healthy_80_in_range(self):
        self.assertEqual(output(p(), r(80))[0], set())

    def test_04_53_more_severe_low(self):
        self.assertEqual(output(p(), r(53))[0], {"SAF-02"})

    def test_05_54_is_level1_not_level2(self):
        self.assertEqual(output(p(), r(54))[0], {"SAF-03"})

    def test_06_complex_85_below_target_not_hypo(self):
        a, _, _, rows = output(p("complex"), r(85))
        self.assertEqual(a, {"GLU-01"})
        self.assertFalse(any(i.rule_id.startswith("SAF-") for i in rows))

    def test_07_very_complex_bedtime_105(self):
        self.assertEqual(output(p("very_complex"), r(105, "bedtime"))[0], {"GLU-01"})

    def test_08_hypo_and_missed_med(self):
        a, _, sup, rows = output(p("complex"), r(60, medication="missed"))
        self.assertEqual(a, {"SAF-03"})
        self.assertIn("MED-01", sup)
        med = next(x for x in rows if x.rule_id == "MED-01")
        self.assertEqual(med.suppressed_by, "SAF-03")

    def test_09_standard_postmeal_180_exclusive(self):
        a = output(p("standard", activity_cleared=True), r(180, "postprandial_2h", activity="sedentary"))[0]
        self.assertEqual(a, {"GLU-03"})

    def test_10_healthy_postmeal_180_inclusive_assumption(self):
        self.assertEqual(output(p(activity_cleared=True), r(180, "postprandial_2h", activity="sedentary"))[0], set())

    def test_11_very_complex_bedtime_195(self):
        self.assertEqual(output(p("very_complex"), r(195, "bedtime"))[0], set())

    def test_12_260_never_exercise(self):
        a, _, _, _ = output(p(activity_cleared=True), r(260, activity="sedentary"))
        self.assertEqual(a, {"GLU-02"})

    def test_13_confusion_even_if_glucose_normal(self):
        a, _, _, _ = output(p(), r(120, symptoms=frozenset({"confused"})))
        self.assertEqual(a, {"SAF-01"})

    def test_14_dizziness_at_100(self):
        self.assertEqual(output(p(), r(100, symptoms=frozenset({"dizzy"})))[0], {"SAF-04"})

    def test_15_complex_bp_130_78(self):
        self.assertEqual(output(p("complex"), r(120, bp_systolic=130, bp_diastolic=78))[0], {"BP-01"})

    def test_16_very_complex_bp_135_85(self):
        self.assertEqual(output(p("very_complex"), r(120, bp_systolic=135, bp_diastolic=85))[0], set())

    def test_17_bmi_not_repeated_every_reading(self):
        self.assertEqual(output(p("very_complex", bmi=32), r(120))[0], set())

    def test_18_missing_glucose_logged(self):
        pushed, logged, _, _ = output(p(), r(None))
        self.assertEqual(pushed, set())
        self.assertIn("DATA-01", logged)

    def test_19_missed_med_and_postmeal_high_no_bmi_push(self):
        pushed, _, _, _ = output(p("standard", bmi=32, activity_cleared=True),
                                 r(200, "postprandial_2h", activity="sedentary", medication="missed"))
        self.assertEqual(pushed, {"MED-01", "GLU-03"})


class SafetyAndSchemaCases(unittest.TestCase):
    def test_20_emergency_overrides_oral_instructions(self):
        pushed, _, suppressed, rows = output(p(), r(48, symptoms=frozenset({"confused", "unable_to_self_treat"})))
        self.assertEqual(pushed, {"SAF-01"})
        self.assertIn("SAF-02", suppressed)
        self.assertIn("Do not give anything by mouth", render(next(x for x in rows if x.rule_id == "SAF-01")))

    def test_21_missing_timing_still_checks_true_low(self):
        pushed, logged, _, _ = output(p(), r(60, timing=None))
        self.assertEqual(pushed, {"SAF-03"})
        self.assertIn("DATA-01", logged)

    def test_21b_missing_timing_still_flags_marked_high(self):
        pushed, logged, _, _ = output(p(), r(275, timing=None))
        self.assertIn("GLU-02", pushed)
        self.assertIn("DATA-01", logged)

    def test_21c_missing_glucose_with_symptoms_has_safety_warning(self):
        pushed, logged, _, _ = output(p(), r(None, symptoms=frozenset({"shaky"})))
        self.assertIn("SAF-04", pushed)
        self.assertIn("DATA-01", logged)

    def test_22_medication_not_rewritten(self):
        pushed, _, _, rows = output(p(), r(120, medication="missed"))
        self.assertIn("MED-01", pushed)
        item = next(x for x in rows if x.rule_id == "MED-01")
        self.assertTrue(item.safety_flag)
        self.assertFalse(item.llm_rewritable)

    def test_23_unknown_exercise_safety_no_walk_prompt(self):
        pushed, logged, _, _ = output(p(activity_cleared=None), r(170, activity="sedentary"))
        self.assertNotIn("GLU-03", pushed)
        self.assertIn("GLU-04", logged)

    def test_24_bp_cooldown(self):
        profile = p()
        reading = r(120, bp_systolic=135, bp_diastolic=82)
        event = SentEvent(rule_id="BP-01", timestamp=AT-timedelta(hours=5), status="pushed")
        pushed, logged, _, _ = output(profile, reading, history=[event])
        self.assertNotIn("BP-01", pushed)
        self.assertIn("BP-01", logged)

    def test_25_glucose_activity_2_per_day(self):
        profile = p(activity_cleared=True)
        reading = r(170, activity="sedentary")
        one = SentEvent(rule_id="GLU-03", timestamp=AT-timedelta(hours=5), status="pushed")
        two = SentEvent(rule_id="GLU-03", timestamp=AT-timedelta(hours=3), status="pushed")
        self.assertIn("GLU-03", output(profile, reading, history=[one])[0])
        self.assertIn("GLU-03", output(profile, reading, history=[one,two])[1])

    def test_26_missing_history_is_error(self):
        with self.assertRaises(ValueError):
            evaluate(p(), r(), history=None)

    def test_27_wrong_patient_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(p(), replace(r(), patient_id="OTHER"), history=[])

    def test_28_classifier_and_boundary_sources(self):
        self.assertEqual(classify_health(p("standard")), "standard")
        self.assertEqual(classify_health(p()), "healthy")
        self.assertEqual(classify_health(p("complex")), "complex")
        self.assertEqual(classify_health(p("very_complex")), "very_complex")
        self.assertFalse(glucose_goal("standard", "postprandial_2h").upper_inclusive)
        self.assertTrue(glucose_goal("healthy", "postprandial_2h").is_assumption)

    def test_29_invalid_symptom_not_accepted(self):
        with self.assertRaises(ValueError):
            r(100, symptoms=frozenset({"sleepyish"}))

    def test_30_same_input_yields_identical_results(self):
        self.assertEqual(output(p(), r(120))[3], output(p(), r(120))[3])


if __name__ == "__main__":
    unittest.main()
