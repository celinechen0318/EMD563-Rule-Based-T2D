# Source files and execution guide

This page provides a detailed, **code-grounded** map of the EMD 563 repository. Start with the [README](../README.md) for setup and one-command reproduction. All patient inputs and outputs in the repository are synthetic.

## Entry points (scripts someone actually runs)

| Path | Responsibility | Input → Output |
|---|---|---|
| `app.py` | Streamlit UI; Patient Demo, Researcher View, and saved M6 policy results | Committed frozen `outputs/` → local browser |
| `run_synthetic_demo.py` | M3 synthetic cohort generation, scenario injections, optional new v2 SQLite | Seed + configuration → M3 profiles/readings/labels |
| `run_evaluation.py` | M4 predefined verification cases, full cohort decisions, historical comparison, synthetic sensitivity runs | Seed/config + rule engine → M4 CSV/JSON/audit |
| `run_reporting.py` | M5 summary tables and figures; does not decide medical actions | M4 output → M5 tables/PNG |
| `run_bp_diagnostic.py` | Supplemental BP burden investigation | M3 + M4 → diagnostic CSV/JSON |
| `run_alert_strategy_comparison.py` | M6 offline A/B/C policy replay with fixed non-BP outputs | M3 + M4 → per-policy audit and sensitivity tables |
| `run_alert_strategy_figures.py` | Optional graphs from M6 policy results | M6 tables → supplementary PNGs |
| `run_core_example.py` | Minimal example of classification, rule evaluation, and fixed-text rendering | Hardcoded **synthetic example** → terminal |
| `run_storage_example.py` | Demonstrates v2 SQLite persistence and idempotence using a temporary database | Synthetic examples → terminal; temp DB removed |
| `scripts/verify_saved_results.py` | Checks that frozen output files match published headline counts | Frozen M4/M6 → PASS or exception |
| `scripts/reproduce_all.py` | Runs the independent tests, verifier, M3, M4, M5, BP diagnostic and M6 scripts; validates reproduced counts | Existing code → new `outputs/reproduced_*/` directories |

`python scripts/reproduce_all.py` is the simplest way to rerun all principal research outputs. `python -m streamlit run app.py` is just for opening the UI; it does not regenerate the study.

## `src/core/` — revised research rules

| Path | Role |
|---|---|
| `classification.py` | Assigns study-specific patient health-status groups from synthetic profile characteristics |
| `guidelines.py` | Holds study-programmed glucose and BP targets and low-glucose thresholds |
| `models.py` | Defines patient, reading, sent-event, and rule-decision data models |
| `engine.py` | Evaluates safety/glucose/medication/activity/BP rules, prioritization, cooldowns and pushed/suppressed/logged outcomes |
| `renderer.py` | Formats rule-selected actions as predefined patient messages; does not select new clinical actions |
| `storage.py` | SQLite persistence and reprocessing behavior for the revised v2 engine |
| `legacy_bridge.py` | Read-only inspection of an old database shape; does not convert/guess clinical patient categories |
| `__init__.py` | Package exports |

## `src/simulation/` — synthetic data

| Path | Role |
|---|---|
| `generator.py` | Creates deterministic synthetic patient profiles, three daily glucose readings, scheduled BP observations and inserted edge-case scenarios; exports M3 CSV/JSONL/manifest |
| `__init__.py` | Package exports |

## `src/evaluation/` — verification and research calculations

| Path | Role |
|---|---|
| `verification.py` | Evaluates independent case expectations in `evaluation/manual_cases.json` |
| `metrics.py` | Evaluates full cohort and computes descriptive statistics/decision audits |
| `legacy_logic.py` | Archived **earlier** rule behavior, used only for a retrospective software comparison |
| `legacy_compare.py` | Adapts comparable records and contrasts outputs of earlier vs revised engines |
| `report.py` | Exports the M4 summary, cohort audits, verification and sensitivity files |
| `bp_diagnostic.py` | Investigates blood pressure rule firing and reminder burden |
| `alert_strategies.py` | M6 offline cooldown and episode-based policy replay, audit export and sensitivity analysis |
| `__init__.py` | Package exports |

The historical comparator is **not** used for patient-facing advice in `app.py`.

## `src/reporting/` — M5 reporting

| Path | Role |
|---|---|
| `build.py` | Reads/checks M4 output data, calculates descriptive tables, and renders M5 plots |
| `__init__.py` | Package exports |

## `src/demo/` — Streamlit presentation support

| Path | Role |
|---|---|
| `research_data.py` | Loads frozen synthetic data and policy outputs; replays the verified engine for UI scenarios |
| `presentation.py` | Formats/relabels decisions for the Patient Demo without changing the underlying rule decisions |
| `__init__.py` | Package exports |

## Verification, documentation and outputs

| Path | Role |
|---|---|
| `tests/test_core.py` | Core rule engine tests |
| `tests/test_storage.py` | SQLite storage tests |
| `tests/test_synthetic.py` | Synthetic-data generator tests |
| `tests/test_evaluation.py` | Evaluation and verification tests |
| `tests/test_reporting.py` | M5 reporting tests |
| `tests/test_bp_diagnostic.py` | BP burden diagnostic tests |
| `tests/test_alert_strategies.py` | M6 policy replay tests |
| `tests/test_demo_integration.py` | UI data integration tests |
| `tests/test_demo_presentation.py` | UI display/formatting helper tests |
| `evaluation/manual_cases.json` | Input and expected outputs of independent predefined implementation scenarios |
| `outputs/m3_seed5632026_n30_d30/` | Frozen M3 synthetic inputs |
| `outputs/m4_eval_seed5632026_n30_d30/` | Frozen M4 rule/legacy/sensitivity outputs |
| `outputs/m5_report_seed5632026_n30_d30/` | Frozen M5 derived tables/figures |
| `outputs/bp01_diagnostic_seed5632026/` | Frozen BP-01 diagnostic |
| `outputs/m6_alert_strategy_seed5632026/` | Frozen M6 policy tables/audits |
| `outputs/m6_alert_figures/` | Supplemental M6 graphs |
| `paper/EMD563_ResearchReport.pdf` | Final independent-study research report |
| `docs/REPRODUCING_RESULTS.md` | Step-by-step research regeneration commands and caveats |
| `docs/RESULTS_AT_A_GLANCE.md` | Summary of key synthetic findings |
| `docs/DEMO_GUIDE.md` | How to use the Streamlit research UI |
| `docs/CODE_AUDIT.md` | Final-code audit and limitations |
| `.github/workflows/tests.yml` | Runs tests and archived-data checks on GitHub pushes/pull requests |
| `.gitignore` | Excludes temporary/secret/local files and rerun outputs |
| `requirements.txt` | Streamlit, pandas, matplotlib dependencies |

### Which file should I run?

- **Only want to see the interface?** `python -m streamlit run app.py`.
- **Only want to verify saved results?** `python scripts/verify_saved_results.py`.
- **Want automated software tests?** `python -m unittest discover -s tests -q`.
- **Want all study outputs reproduced?** `python scripts/reproduce_all.py`.
- **Want a particular stage?** Run its root `run_*.py` script, passing input/output directories as shown in the README.

Running every individual `src/*.py` module directly is **not necessary or intended**. These are reusable building blocks imported by the entry-point scripts.
