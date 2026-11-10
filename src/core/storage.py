"""Isolated v2 SQLite storage for the synthetic T2D rule-engine prototype.

No clinical assumptions are inferred by persistence; the stored PatientProfile
must be supplied explicitly. All evaluations are atomic and independently
traceable. Never point this store at the legacy t2d_system.db file.
"""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from typing import Iterable

from .engine import evaluate
from .models import Intervention, PatientProfile, Reading, SentEvent

STORAGE_SCHEMA_VERSION = "2"
# Increment if the meaning/implementation of the rules changes; v2 stores a snapshot.
RULESET_VERSION = "core-m1-2026-10-13"


def _dumps(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _profile_json(profile: PatientProfile) -> str:
    return _dumps(asdict(profile))


def _reading_json(reading: Reading) -> str:
    obj = asdict(reading)
    obj["timestamp"] = reading.timestamp.isoformat(timespec="microseconds")
    obj["symptoms"] = sorted(reading.symptoms)
    return _dumps(obj)


def _intervention_json(rule: Intervention) -> str:
    return _dumps(asdict(rule))


def _reading_from_json(raw: str) -> Reading:
    obj = json.loads(raw)
    obj["timestamp"] = datetime.fromisoformat(obj["timestamp"])
    obj["symptoms"] = frozenset(obj["symptoms"])
    return Reading(**obj)


def _rule_from_json(raw: str) -> Intervention:
    return Intervention(**json.loads(raw))


class SQLiteStore:
    """A new, standalone v2 DB. Never overwrites, deletes or upgrades legacy DBs."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        if self.path.name == "t2d_system.db":
            raise ValueError("Refusing to open the original legacy database as a v2 store")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _initialize(self):
        with self._connect() as conn:
            old_tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if old_tables and "schema_meta" not in old_tables:
                raise ValueError("Nonempty, unversioned DB encountered. Use a NEW file for v2 storage.")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS patients (
                    patient_id TEXT PRIMARY KEY, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS readings (
                    reading_id TEXT PRIMARY KEY,
                    patient_id TEXT NOT NULL REFERENCES patients(patient_id),
                    recorded_at TEXT NOT NULL,
                    ruleset_version TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_readings_patient_time
                    ON readings(patient_id, recorded_at, reading_id);
                CREATE TABLE IF NOT EXISTS decisions (
                    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reading_id TEXT NOT NULL REFERENCES readings(reading_id),
                    patient_id TEXT NOT NULL REFERENCES patients(patient_id),
                    evaluated_at TEXT NOT NULL,
                    rule_id TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('pushed','logged','suppressed')),
                    ruleset_version TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    UNIQUE(reading_id, rule_id)
                );
                CREATE INDEX IF NOT EXISTS idx_decisions_patient_time
                    ON decisions(patient_id, evaluated_at, status);
            """)
            current = conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
            if current and current["value"] != STORAGE_SCHEMA_VERSION:
                raise ValueError("Incompatible SQLiteStore schema version: " + current["value"])
            conn.execute("INSERT OR IGNORE INTO schema_meta(key,value) VALUES('schema_version', ?)",
                         (STORAGE_SCHEMA_VERSION,))

    def register_patient(self, profile: PatientProfile) -> None:
        """Profiles immutable within one evaluation run: update needs a new run/version."""
        payload = _profile_json(profile)
        with self._connect() as conn:
            prior = conn.execute("SELECT payload FROM patients WHERE patient_id = ?",
                                 (profile.patient_id,)).fetchone()
            if prior:
                if prior["payload"] != payload:
                    raise ValueError("Patient profile already exists with different data")
                return
            conn.execute("INSERT INTO patients(patient_id,payload) VALUES(?, ?)",
                         (profile.patient_id, payload))

    def get_patient(self, patient_id: str) -> PatientProfile | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM patients WHERE patient_id=?", (patient_id,)).fetchone()
        return PatientProfile(**json.loads(row["payload"])) if row else None

    def get_readings(self, patient_id: str) -> list[Reading]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM readings WHERE patient_id=? "
                                "ORDER BY recorded_at, reading_id", (patient_id,)).fetchall()
        return [_reading_from_json(row["payload"]) for row in rows]

    def get_decisions(self, *, patient_id: str | None = None,
                      reading_id: str | None = None) -> list[Intervention]:
        clauses, args = [], []
        if patient_id is not None:
            clauses.append("patient_id=?")
            args.append(patient_id)
        if reading_id is not None:
            clauses.append("reading_id=?")
            args.append(reading_id)
        query = "SELECT payload FROM decisions"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY evaluated_at, decision_id"
        with self._connect() as conn:
            rows = conn.execute(query, args).fetchall()
        return [_rule_from_json(row["payload"]) for row in rows]

    def process(self, reading: Reading) -> list[Intervention]:
        """Atomic and idempotent ingest -> historical lookup -> evaluate -> audit.

        Requires a previously registered patient, increasing timestamps for each
        patient, and an unaltered ruleset. Reprocessing the identical reading
        returns saved decisions (it does not consume cooldown again).
        """
        # datetime without timezone is intentional only for the SYNTHETIC prototype.
        if reading.timestamp.tzinfo is not None:
            raise ValueError("Use naive synthetic timestamps consistently in v2")
        payload = _reading_json(reading)
        at = reading.timestamp.isoformat(timespec="microseconds")
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            profile_row = conn.execute("SELECT payload FROM patients WHERE patient_id=?",
                                       (reading.patient_id,)).fetchone()
            if profile_row is None:
                raise ValueError("Patient not registered; refusing to infer missing profile fields")
            previous = conn.execute("SELECT payload, ruleset_version FROM readings WHERE reading_id=?",
                                    (reading.reading_id,)).fetchone()
            if previous is not None:
                if previous["payload"] != payload:
                    raise ValueError("Duplicate reading ID with different contents")
                if previous["ruleset_version"] != RULESET_VERSION:
                    raise ValueError("Previously evaluated with another ruleset version")
                prior_rules = conn.execute("SELECT payload, ruleset_version FROM decisions WHERE reading_id=? "
                                           "ORDER BY decision_id", (reading.reading_id,)).fetchall()
                if any(row["ruleset_version"] != RULESET_VERSION for row in prior_rules):
                    raise ValueError("Previously evaluated with another ruleset version")
                return [_rule_from_json(row["payload"]) for row in prior_rules]

            newest = conn.execute("SELECT MAX(recorded_at) AS dt FROM readings WHERE patient_id=?",
                                  (reading.patient_id,)).fetchone()["dt"]
            if newest is not None and at < newest:
                raise ValueError("Readings must be processed chronologically per patient")
            profile = PatientProfile(**json.loads(profile_row["payload"]))
            past = conn.execute("SELECT d.rule_id, d.evaluated_at, d.status FROM decisions d "
                                "WHERE d.patient_id=? AND d.status='pushed' "
                                "ORDER BY d.evaluated_at", (reading.patient_id,)).fetchall()
            history = [SentEvent(row["rule_id"], datetime.fromisoformat(row["evaluated_at"]),
                                 row["status"]) for row in past]
            decisions = evaluate(profile, reading, history)
            conn.execute("INSERT INTO readings(reading_id,patient_id,recorded_at,ruleset_version,payload) "
                         "VALUES (?,?,?,?,?)", (reading.reading_id, reading.patient_id, at,
                                                RULESET_VERSION, payload))
            conn.executemany(
                "INSERT INTO decisions(reading_id,patient_id,evaluated_at,rule_id,status,ruleset_version,payload) "
                "VALUES (?,?,?,?,?,?,?)",
                [(reading.reading_id, reading.patient_id, at, d.rule_id, d.status,
                  RULESET_VERSION, _intervention_json(d)) for d in decisions]
            )
            return decisions

    def process_many(self, readings: Iterable[Reading]) -> dict[str, list[Intervention]]:
        """Convenience batch; each reading is an atomic transaction."""
        out = {}
        for item in readings:
            if item.reading_id in out:
                raise ValueError("duplicate reading_id in batch")
            out[item.reading_id] = self.process(item)
        return out

    def stats(self) -> dict[str, int]:
        with self._connect() as conn:
            return {k: conn.execute(f"SELECT COUNT(*) FROM {k}").fetchone()[0]
                    for k in ("patients", "readings", "decisions")}
