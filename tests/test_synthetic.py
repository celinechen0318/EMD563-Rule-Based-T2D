"""Milestone 03: reproducibility, constraints and integration; NOT clinical validation."""
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import hashlib
import json
import random
import statistics
import unittest

from src.core.classification import classify_health
from src.core.models import PatientProfile, Reading
from datetime import datetime
from src.core.storage import SQLiteStore
from src.simulation import (SimulationConfig, build_export, export_cohort, generate_cohort)


class GeneratorCases(unittest.TestCase):
    def test_default_has_30_profiles_and_2700_readings(self):
        cohort = generate_cohort()
        self.assertEqual((len(cohort.profiles), len(cohort.readings)), (30, 2700))
        self.assertEqual(len({p.patient_id for p in cohort.profiles}), 30)
        self.assertEqual(len({r.reading_id for r in cohort.readings}), 2700)
        self.assertEqual(len(cohort.labels), 8)

    def test_profiles_classify_from_fields_not_status_label(self):
        cohort = generate_cohort()
        for profile in cohort.profiles:
            self.assertIn(classify_health(profile), ("standard", "healthy", "complex", "very_complex"))
            self.assertFalse(hasattr(profile, "health_status"))
            if classify_health(profile) == "standard":
                self.assertLess(profile.age, 65)
            else:
                self.assertGreaterEqual(profile.age, 65)

    def test_default_group_mix_is_reproducible_but_not_guaranteed_quota(self):
        mix = Counter(map(classify_health, generate_cohort().profiles))
        self.assertEqual(mix, {"standard": 3, "healthy": 10, "complex": 11, "very_complex": 6})

    def test_group_mix_can_force_any_supported_category(self):
        for i, name in enumerate(("standard", "healthy", "complex", "very_complex")):
            probs = tuple(float(j == i) for j in range(4))
            cohort = generate_cohort(SimulationConfig(patients=9, days=1, group_mix=probs))
            self.assertEqual({classify_health(p) for p in cohort.profiles}, {name})

    def test_expanding_patient_count_keeps_existing_patient_records_unchanged(self):
        # Crucial property for expanding n=30 to n=300 without rewriting core logic.
        small = generate_cohort(SimulationConfig(patients=30, days=30, seed=5632026))
        large = generate_cohort(SimulationConfig(patients=300, days=30, seed=5632026))
        self.assertEqual(small.profiles, large.profiles[:30])
        self.assertEqual(small.readings, large.readings[:2700])
        self.assertEqual(small.labels, large.labels)

    def test_same_seed_same_export_bytes(self):
        config = SimulationConfig(patients=12, days=30, seed=333)
        self.assertEqual(build_export(generate_cohort(config)), build_export(generate_cohort(config)))

    def test_different_seed_is_not_identical(self):
        a = generate_cohort(SimulationConfig(patients=4, days=8, seed=1))
        b = generate_cohort(SimulationConfig(patients=4, days=8, seed=2))
        self.assertNotEqual(build_export(a)["readings.csv"], build_export(b)["readings.csv"])

    def test_local_rng_does_not_advance_global_random(self):
        random.seed(71)
        first = random.random()
        generate_cohort(SimulationConfig(patients=3, days=3))
        second = random.random()
        random.seed(71)
        self.assertEqual((first, second), (random.random(), random.random()))

    def test_patient_readings_are_chronological_and_unique(self):
        cohort = generate_cohort(SimulationConfig(patients=11, days=10))
        each = {}
        for r in cohort.readings:
            each.setdefault(r.patient_id, []).append(r)
            self.assertTrue(r.timestamp.tzinfo is None)
        self.assertEqual({len(rows) for rows in each.values()}, {30})
        for rows in each.values():
            times = [r.timestamp for r in rows]
            self.assertEqual(times, sorted(times))
            self.assertEqual(len(set(times)), len(times))

    def test_missing_fields_use_none_not_fabricated_normals(self):
        cfg = SimulationConfig(patients=6, days=8, seed=86, inject_scenarios=False,
                               missing_glucose_probability=0.30, missing_timing_probability=0.20)
        cohort = generate_cohort(cfg)
        self.assertGreater(sum(r.glucose_mg_dl is None for r in cohort.readings), 0)
        self.assertGreater(sum(r.timing is None for r in cohort.readings), 0)
        self.assertTrue(all(r.glucose_mg_dl is None or 0 < r.glucose_mg_dl <= 1000 for r in cohort.readings))

    def test_deliberate_scenario_modifications_have_descriptive_labels(self):
        cohort = generate_cohort()
        by_id = {r.reading_id: r for r in cohort.readings}
        injected = {label.scenario: by_id[label.reading_id] for label in cohort.labels}
        self.assertEqual(injected["hypo_plus_missed"].glucose_mg_dl, 62)
        self.assertEqual(injected["hypo_plus_missed"].medication, "missed")
        self.assertEqual(injected["confusion_plus_low"].glucose_mg_dl, 49)
        self.assertIn("unable_to_self_treat", injected["confusion_plus_low"].symptoms)
        self.assertEqual(injected["marked_high_sedentary"].glucose_mg_dl, 280)
        self.assertIsNone(injected["missing_glucose"].glucose_mg_dl)
        self.assertGreater(injected["above_target_plus_high_bp"].bp_systolic, 140)
        self.assertEqual(injected["repeat_bp_am"].patient_id, injected["repeat_bp_pm"].patient_id)
        self.assertLess(injected["repeat_bp_am"].timestamp, injected["repeat_bp_pm"].timestamp)
        self.assertTrue(all(l.source == "deliberate_injection_not_gold_standard" for l in cohort.labels))

    def test_scenario_injection_does_not_change_cohort_size(self):
        on = generate_cohort(SimulationConfig(patients=30, days=30, seed=42))
        off = generate_cohort(SimulationConfig(patients=30, days=30, seed=42, inject_scenarios=False))
        self.assertEqual(len(on.readings), len(off.readings))
        self.assertEqual(len(on.profiles), len(off.profiles))
        self.assertEqual(on.profiles, off.profiles)
        self.assertEqual(off.labels, [])
        self.assertEqual(len(on.labels), 8)

    def test_short_runs_skip_unreachable_injections(self):
        cohort = generate_cohort(SimulationConfig(patients=1, days=3))
        self.assertEqual(len(cohort.readings), 9)
        self.assertEqual(cohort.labels, [])

    def test_synthetic_glucose_has_meal_variation_and_serial_structure(self):
        # Illustrates the *implemented generating mechanism* rather than validating physiology.
        cohort = generate_cohort(SimulationConfig(patients=25, days=30, seed=55, inject_scenarios=False,
                                                   missing_glucose_probability=0,
                                                   missing_timing_probability=0))
        fasting = [r.glucose_mg_dl for r in cohort.readings if r.timing == "fasting"]
        post = [r.glucose_mg_dl for r in cohort.readings if r.timing == "postprandial_2h"]
        self.assertGreater(statistics.mean(post) - statistics.mean(fasting), 25)
        # Individual daily means contain a patient-specific intercept and lagged process.
        p = cohort.profiles[0].patient_id
        daily = [r.glucose_mg_dl for r in cohort.readings if r.patient_id == p and r.timing == "fasting"]
        self.assertGreater(statistics.correlation(daily[:-1], daily[1:]), 0)

    def test_config_rejects_nonsensical_inputs(self):
        bad = [dict(patients=0), dict(days=0), dict(patients=-1),
               dict(group_mix=(0.5, 0.5, 0, 0.2)), dict(group_mix=(0.5, -0.5, 0.8, 0.2)),
               dict(missing_glucose_probability=-0.1), dict(missing_timing_probability=1.1),
               dict(missing_glucose_probability=0.8, missing_timing_probability=0.6)]
        for args in bad:
            with self.subTest(args=args), self.assertRaises(ValueError):
                SimulationConfig(**args)


class ExportCases(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.cohort = generate_cohort(SimulationConfig(patients=7, days=30, seed=22))

    def test_export_schema_and_integrity_hashes(self):
        paths = export_cohort(self.cohort, self.base / "new")
        manifest = json.loads(Path(paths["manifest.json"]).read_text())
        self.assertEqual(manifest["patients"], 7)
        self.assertEqual(manifest["readings"], 630)
        self.assertEqual(len(manifest["injected_scenarios"]), 8)
        for name, checksum in manifest["files_sha256"].items():
            self.assertEqual(hashlib.sha256(Path(paths[name]).read_bytes()).hexdigest(), checksum)
        with open(paths["scenario_labels.csv"], encoding="utf-8", newline="") as f:
            labels = list(csv.DictReader(f))
        self.assertEqual(len(labels), 8)
        with open(paths["readings.csv"], encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 630)
        self.assertIn("glucose_mg_dl", rows[0])
        # JSONL records round-trip into the public core input types.
        with open(paths["profiles.jsonl"], encoding="utf-8") as f:
            profiles = [PatientProfile(**json.loads(line)) for line in f]
        self.assertEqual(profiles, self.cohort.profiles)
        with open(paths["readings.jsonl"], encoding="utf-8") as f:
            raw_readings = [json.loads(line) for line in f]
        for obj in raw_readings:
            obj["timestamp"] = datetime.fromisoformat(obj["timestamp"])
            obj["symptoms"] = frozenset(obj["symptoms"])
        self.assertEqual([Reading(**obj) for obj in raw_readings], self.cohort.readings)

    def test_rerun_exact_seed_is_idempotent(self):
        folder = self.base / "cohort"
        first = export_cohort(self.cohort, folder)
        second = export_cohort(generate_cohort(self.cohort.config), folder)
        self.assertEqual(first, second)

    def test_collisions_refused_before_writing(self):
        folder = self.base / "cohort"
        folder.mkdir()
        (folder / "readings.csv").write_text("old\n")
        with self.assertRaisesRegex(FileExistsError, "Refusing to overwrite"):
            export_cohort(self.cohort, folder)
        self.assertFalse((folder / "profiles.jsonl").exists())
        self.assertEqual((folder / "readings.csv").read_text(), "old\n")

    def test_no_unrelated_file_wiped(self):
        folder = self.base / "cohort"
        folder.mkdir()
        note = folder / "my_notes.txt"
        note.write_text("do not delete")
        export_cohort(self.cohort, folder)
        self.assertEqual(note.read_text(), "do not delete")

    def test_no_outputs_write_to_original_legacy_paths(self):
        folder = self.base / "project"
        (folder / "database").mkdir(parents=True)
        (folder / "data").mkdir()
        old_db = folder / "database" / "t2d_system.db"
        old_csv = folder / "data" / "simulation_data.csv"
        old_db.write_bytes(b"legacy snapshot untouched")
        old_csv.write_bytes(b"old,contents\n")
        export_cohort(self.cohort, folder / "outputs" / "new")
        self.assertEqual(old_db.read_bytes(), b"legacy snapshot untouched")
        self.assertEqual(old_csv.read_bytes(), b"old,contents\n")


class IntegrationCases(unittest.TestCase):
    def test_cohort_processes_through_unchanged_v2_db(self):
        cohort = generate_cohort(SimulationConfig(patients=8, days=30, seed=5632026))
        with TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "v2.db")
            for p in cohort.profiles:
                store.register_patient(p)
            for row in cohort.readings:
                store.process(row)
            self.assertEqual(store.stats()["patients"], 8)
            self.assertEqual(store.stats()["readings"], 720)
            self.assertGreater(store.stats()["decisions"], 0)
            repeat = cohort.readings[-1]
            self.assertEqual(store.process(repeat), store.get_decisions(reading_id=repeat.reading_id))
            by_label = {label.scenario: label.reading_id for label in cohort.labels}
            for scenario in ("hypo_plus_missed", "confusion_plus_low", "marked_high_sedentary"):
                self.assertIn(scenario, by_label)
            hypo = {d.rule_id:d.status for d in store.get_decisions(reading_id=by_label["hypo_plus_missed"])}
            self.assertEqual(hypo["SAF-03"], "pushed")
            self.assertEqual(hypo["MED-01"], "suppressed")
            confused = {d.rule_id:d.status for d in store.get_decisions(reading_id=by_label["confusion_plus_low"])}
            self.assertEqual(confused["SAF-01"], "pushed")
            self.assertEqual(confused["SAF-02"], "suppressed")
            high = {d.rule_id:d.status for d in store.get_decisions(reading_id=by_label["marked_high_sedentary"])}
            self.assertEqual(high["GLU-02"], "pushed")
            self.assertNotIn("GLU-03", [k for k,v in high.items() if v == "pushed"])


if __name__ == "__main__":
    unittest.main()
