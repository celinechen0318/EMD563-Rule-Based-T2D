"""Small reproducible, ephemeral end-to-end example of milestone 02.

Does NOT write to original database and does NOT represent real patients.
"""
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from pathlib import Path

from src.core import PatientProfile, Reading
from src.core.storage import SQLiteStore
from src.core.legacy_bridge import inspect_legacy


def main():
    with TemporaryDirectory() as folder:
        store = SQLiteStore(Path(folder) / "synthetic_v2.db")
        profile = PatientProfile(patient_id="DEMO-01", age=76,
                                 chronic_conditions=3, activity_cleared=False)
        store.register_patient(profile)
        when = datetime(2026, 10, 14, 9, 0)
        items = [
            Reading("DEMO-R01", "DEMO-01", when, 60, "fasting", medication="missed"),
            Reading("DEMO-R02", "DEMO-01", when + timedelta(hours=4), 135, "postprandial_2h",
                    bp_systolic=140, bp_diastolic=85),
            Reading("DEMO-R03", "DEMO-01", when + timedelta(hours=5), 125, "fasting",
                    bp_systolic=140, bp_diastolic=85),
        ]
        for reading in items:
            decisions = store.process(reading)
            print(reading.reading_id, [(d.rule_id, d.status, d.reason_code) for d in decisions])
        print("v2 counts:", store.stats())
        print("Repeat same reading (idempotent):", len(store.process(items[-1])))
    legacy = Path(__file__).parent / 'database' / 't2d_system.db'
    if legacy.exists():
        info = inspect_legacy(legacy)
        print("Read-only legacy inventory: users=", len(info['legacy_patients']),
              "readings=", info['legacy_readings'])
        print("Legacy automatic medical profile conversion: DISABLED (missing clinical variables)")


if __name__ == '__main__':
    main()
