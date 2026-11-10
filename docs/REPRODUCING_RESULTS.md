# Reproducing the research results

## Environment

- Recommended: Python 3.11 or 3.12, from the repository root.
- The core generator, verification engine, and A/B/C policy replay use Python's standard library.
- Install `requirements.txt` to run Streamlit and generate optional reporting figures.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/verify_saved_results.py
```

The saved outputs are included in `outputs/` so the interface can launch without rerunning research scripts. The verifier performs an **independent file-level check** of the report's key summary counts; the unit tests exercise actual code.

## Complete reproduction with one command

After activating your existing Python/Conda environment and installing any missing dependencies, run:

```bash
python scripts/reproduce_all.py
```

This executes implementation tests, checks the frozen results, regenerates M3 and M4, creates M5 reports and the supplemental BP diagnostic, replays M6 policies, generates supplemental M6 figures, and **checks the newly generated report counts**. It writes only to `outputs/reproduced_*/`, leaving the archived study outputs unchanged.

For a complete file-by-file explanation, see [FILE_GUIDE.md](FILE_GUIDE.md).

## Rebuild into NEW directories (safe)

Do not overwrite the frozen outputs used in the paper. All commands below assume you have changed directory to the repository root:

```bash
# Synthetic profiles/readings, same n/d/seed (optional input export)
python run_synthetic_demo.py --output-dir outputs/reproduced_m3

# Rule verification, cohort evaluation, old-versus-new comparison, sensitivity analyses
python run_evaluation.py --output-dir outputs/reproduced_m4

# Descriptive tables and charts from the newly generated M4 files
python run_reporting.py --source-dir outputs/reproduced_m4 --out-dir outputs/reproduced_m5

# A/B/C offline policy replay using the regenerated M3 cohort + M4 audit
python run_alert_strategy_comparison.py --m3-dir outputs/reproduced_m3 --m4-dir outputs/reproduced_m4 --out-dir outputs/reproduced_m6

# Optional baseline BP diagnostic from the regenerated study files
python run_bp_diagnostic.py --m3-dir outputs/reproduced_m3 --m4-dir outputs/reproduced_m4 --out-dir outputs/reproduced_bp_diagnostic

# Optional M6 charts, requires matplotlib
python run_alert_strategy_figures.py --source-dir outputs/reproduced_m6 --out-dir outputs/reproduced_m6_figures
```

Files created under `outputs/reproduced_*` are ignored by Git; the frozen original outputs remain available to the read-only app. Figures can differ in image bytes across matplotlib versions even when numerical outputs agree.

## Study artifact map

| Research output | Location |
|---|---|
| 30 simulated patients and 2,700 readings | `outputs/m3_seed5632026_n30_d30/` |
| 32 expected-output tests, 1,248 decisions, full audit, legacy comparison, synthetic sensitivity | `outputs/m4_eval_seed5632026_n30_d30/` |
| Derived descriptive plots and tables | `outputs/m5_report_seed5632026_n30_d30/` |
| Blood pressure 901-measurement comparison and episode sensitivity | `outputs/m6_alert_strategy_seed5632026/` |
| Supplemental BP diagnostic | `outputs/bp01_diagnostic_seed5632026/` |
| Optional policy-comparison graphics | `outputs/m6_alert_figures/` |

The fixed seed is `5632026`, with default start date October 1, 2026. The program's operational classification and selected glucose/BP targets are research-specific implementations informed by ADA 2026, not clinically validated treatment recommendations.

## Interpretive boundaries

The 32 tests are **implementation verification**, not clinical validation. The 1,782-record old-versus-new subset is a descriptive software comparison using a compatibility adapter, not a matched trial or treatment effect. Episode coverage is computed from algorithm-defined BP episodes; the 61/61 value is not an independent medical safety measure. No patient outcomes were collected.
