"""Read-only legacy data inspection. NO silent legacy patient categorization.

Old users contain a descriptive health_status label but not the comorbidity,
ADL/IADL or cognition variables needed by the v2 rules. Converting that label
into a fully populated PatientProfile would fabricate clinical input data.
"""
from pathlib import Path
import sqlite3


def inspect_legacy(path: str | Path) -> dict:
    """Return a minimal factual inventory without changing the original DB."""
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    # SQLite URI read-only mode: this tool does not modify the old database.
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'users', 'readings'}.issubset(tables):
            raise ValueError("Not a legacy T2D SQLite database")
        patients = [dict(zip([c[0] for c in cur.description], row))
                    for cur in [conn.execute("SELECT user_id, age, bmi, health_status FROM users ORDER BY user_id")]
                    for row in cur.fetchall()]
        num_readings = conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
        return {
            "legacy_patients": patients,
            "legacy_readings": num_readings,
            "can_auto_classify_v2": False,
            "reason": "Missing source clinical variables (comorbidities, ADL/IADL, cognition); cannot auto-convert legacy label into verified v2 profile.",
        }
    finally:
        conn.close()
