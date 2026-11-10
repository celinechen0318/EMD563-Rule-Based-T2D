"""Generate v2 synthetic inputs, optionally run the existing v2 SQLite engine.

This script never accesses or modifies the legacy project database/CSV.
"""
import argparse
from datetime import date
from pathlib import Path
import json

from src.simulation import SimulationConfig, export_cohort, generate_cohort


def main() -> None:
    parser = argparse.ArgumentParser(description="Milestone 03 synthetic cohort (research-only)")
    parser.add_argument("--patients", type=int, default=30)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--seed", type=int, default=5632026)
    parser.add_argument("--start-date", type=date.fromisoformat, default=date(2026, 10, 1))
    parser.add_argument("--no-injections", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--db", type=Path, default=None,
                        help="Optional NEW v2 database. Existing legacy DB is forbidden.")
    args = parser.parse_args()
    config = SimulationConfig(patients=args.patients, days=args.days,
                              seed=args.seed, start_date=args.start_date,
                              inject_scenarios=not args.no_injections)
    cohort = generate_cohort(config)
    output = args.output_dir or Path("outputs") / f"m3_seed{config.seed}_n{config.patients}_d{config.days}"
    exported = export_cohort(cohort, output)
    print("Generated synthetic cohort:")
    print(json.dumps(cohort.report(), indent=2, ensure_ascii=False))
    print("Files:", *exported.values(), sep="\n  ")
    if args.db is not None:
        from src.core.storage import SQLiteStore
        store = SQLiteStore(args.db)
        for p in cohort.profiles:
            store.register_patient(p)
        for item in cohort.readings:
            store.process(item)
        print("Processed using v2 engine; stored counts:", store.stats())
        print("NOTE: These are implementation outputs, not clinical performance results.")


if __name__ == "__main__":
    main()
