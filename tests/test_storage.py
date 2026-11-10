"""Milestone 02: isolated synthetic SQLite persistence, not clinical validation."""
import sqlite3
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.core import PatientProfile, Reading
from src.core.legacy_bridge import inspect_legacy
from src.core.storage import SQLiteStore

AT = datetime(2026, 10, 14, 9, 0)


@contextmanager
def _test_connection(path):
    """Explicitly close temporary SQLite connections in tests."""
    conn = sqlite3.connect(path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def profile(pid="SYN-001", **kw):
    return PatientProfile(patient_id=pid, age=78, chronic_conditions=3, **kw)


def reading(rid="READ-001", pid="SYN-001", g=130, **kw):
    return Reading(reading_id=rid, patient_id=pid, timestamp=AT,
                   glucose_mg_dl=g, timing="fasting", **kw)


class SQLiteStorageCases(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "core_v2.db"
        self.store = SQLiteStore(self.path)
        self.store.register_patient(profile())

    def test_v2_empty_is_clean(self):
        self.assertEqual(self.store.stats(), {"patients": 1, "readings": 0, "decisions": 0})

    def test_profile_round_trip(self):
        self.assertEqual(self.store.get_patient("SYN-001"), profile())
        self.assertIsNone(self.store.get_patient("NOPE"))

    def test_registration_is_idempotent_but_different_profile_rejected(self):
        self.store.register_patient(profile())
        with self.assertRaisesRegex(ValueError, "different data"):
            self.store.register_patient(replace(profile(), age=79))
        self.assertEqual(self.store.stats()["patients"], 1)

    def test_reading_round_trip_and_audit(self):
        item = reading(g=60, medication="missed", symptoms=frozenset({"shaky"}))
        decisions = self.store.process(item)
        self.assertEqual(self.store.get_readings("SYN-001"), [item])
        self.assertEqual(self.store.get_decisions(reading_id=item.reading_id), decisions)
        self.assertEqual({x.rule_id:x.status for x in decisions},
                         {"SAF-03":"pushed", "MED-01":"suppressed"})

    def test_non_alert_still_persists_reading(self):
        item = reading(g=120)
        self.assertEqual(self.store.process(item), [])
        self.assertEqual(self.store.get_readings("SYN-001"), [item])

    def test_idempotent_rerun_avoids_double_count(self):
        item = reading(g=60)
        first = self.store.process(item)
        second = self.store.process(item)
        self.assertEqual(first, second)
        self.assertEqual(self.store.stats(), {"patients":1,"readings":1,"decisions":1})

    def test_duplicate_id_different_data_fails_without_mutation(self):
        self.store.process(reading(g=60))
        old = self.store.stats()
        with self.assertRaisesRegex(ValueError, "Duplicate reading ID"):
            self.store.process(reading(g=95))
        self.assertEqual(self.store.stats(), old)

    def test_unregistered_patient_cannot_be_fabricated(self):
        with self.assertRaisesRegex(ValueError, "not registered"):
            self.store.process(reading(pid="NOT-REGISTERED"))
        self.assertEqual(self.store.stats()["readings"], 0)

    def test_rolling_cooldown_reads_persisted_events(self):
        first = reading(rid="A", g=120, bp_systolic=145, bp_diastolic=82)
        later = replace(reading(rid="B", g=120, bp_systolic=145, bp_diastolic=82),
                        timestamp=AT + timedelta(hours=2))
        self.assertEqual([(d.rule_id,d.status) for d in self.store.process(first)],
                         [("BP-01", "pushed")])
        self.assertEqual([(d.rule_id,d.status,d.reason_code) for d in self.store.process(later)],
                         [("BP-01", "logged", "cooldown")])
        reopened = SQLiteStore(self.path)
        self.assertEqual(reopened.get_decisions(reading_id="B")[0].status, "logged")

    def test_no_data_borrowed_across_patients(self):
        self.store.register_patient(profile("SYN-002"))
        self.store.process(reading("A", g=120, bp_systolic=145, bp_diastolic=82))
        other = reading("B", pid="SYN-002", g=120, bp_systolic=145, bp_diastolic=82)
        self.assertEqual(self.store.process(other)[0].status, "pushed")

    def test_out_of_order_ingestion_rejected(self):
        self.store.process(replace(reading("A"), timestamp=AT + timedelta(hours=5)))
        with self.assertRaisesRegex(ValueError, "chronologically"):
            self.store.process(reading("B", g=60))
        self.assertEqual(self.store.stats()["readings"], 1)

    def test_unversioned_db_not_accepted(self):
        p = Path(self.temp.name) / "unversioned.db"
        with _test_connection(p) as c:
            c.execute("CREATE TABLE unrelated (x TEXT)")
        with self.assertRaisesRegex(ValueError, "unversioned"):
            SQLiteStore(p)

    def test_original_legacy_db_filename_refused(self):
        with self.assertRaisesRegex(ValueError, "legacy"):
            SQLiteStore(Path(self.temp.name) / "t2d_system.db")

    def test_invalid_schema_version_rejected(self):
        with _test_connection(self.path) as c:
            c.execute("UPDATE schema_meta SET value='0' WHERE key='schema_version'")
        with self.assertRaisesRegex(ValueError, "Incompatible"):
            SQLiteStore(self.path)

    def test_batch_processing_and_duplicate_batch_id(self):
        rows = [reading("A"), replace(reading("B", g=60), timestamp=AT+timedelta(hours=3))]
        out = self.store.process_many(rows)
        self.assertEqual(set(out), {"A", "B"})
        with self.assertRaisesRegex(ValueError, "duplicate reading_id in batch"):
            self.store.process_many([rows[0], rows[0]])

    def test_aware_timestamps_rejected_before_db_change(self):
        from datetime import timezone
        bad = replace(reading(), timestamp=AT.replace(tzinfo=timezone.utc))
        with self.assertRaisesRegex(ValueError, "naive synthetic"):
            self.store.process(bad)
        self.assertEqual(self.store.stats()["readings"], 0)


class LegacyInspectionCases(unittest.TestCase):
    def test_legacy_source_is_only_read_and_cannot_autoclassify(self):
        with TemporaryDirectory() as dirname:
            path = Path(dirname)/"legacy.db"
            with _test_connection(path) as c:
                c.executescript("""
                CREATE TABLE users (user_id INTEGER, age INTEGER, bmi REAL, health_status TEXT);
                CREATE TABLE readings (id INTEGER, user_id INTEGER);
                INSERT INTO users VALUES(1, 76, 28.1, 'Complex');
                INSERT INTO readings VALUES(1,1);
                """)
            before = path.read_bytes()
            report = inspect_legacy(path)
            self.assertEqual(before, path.read_bytes())
            self.assertFalse(report["can_auto_classify_v2"])
            self.assertEqual(report["legacy_readings"], 1)
            self.assertEqual(report["legacy_patients"][0]["health_status"], "Complex")


if __name__ == "__main__":
    unittest.main()
