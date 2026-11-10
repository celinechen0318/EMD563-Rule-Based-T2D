# Code and publication audit

This snapshot was assembled from `EMD563_Project(2).zip` for public, research-only sharing.

## Findings and changes

- Removed the unreferenced pilot-era `src/llm_agent.py`, `src/generator.py`, `src/db_manager.py`, legacy SQLite database, early synthetic CSV, and older October manuscript-building material. These are **not** used by the revised core engine or current Streamlit demonstration.
- Preserved the historical comparison algorithm's **code body** as `src/evaluation/legacy_logic.py`; changed only its import location in `src/evaluation/legacy_compare.py`. It is required to recreate the study's early-versus-revised engine analysis and is **not** an active patient-facing decision algorithm.
- Preserved the revised `src/core/` algorithm, synthetic generator, statistical evaluation, offline BP strategies, research demo, tests, and original frozen outputs; did not change experimental thresholds or re-tune notifications.
- Replaced the original fully pinned environment export with minimal runtime requirements: Streamlit, pandas, and matplotlib. Unit-test and core evaluation logic use the standard library; reporting requires matplotlib.
- Added cross-platform setup/reproduction instructions, conservative `.gitignore`, a saved-results checker, PDF report, and GitHub Actions checks.
- The core `Intervention` model retains a legacy metadata attribute named `llm_rewritable` for historical test compatibility. It is **not** an LLM integration or runtime dependency; no model is installed or called.

## Local checks

- `python -m unittest discover -s tests -q`: **125 tests passed** before and after packaging (Python 3.13.5).
- `python scripts/verify_saved_results.py`: **passed** for baseline M4 totals and M6 policy counts.
- Full generation/evaluation/reporting/offline-policy pipeline: **ran successfully**. Six regenerated M4 core files matched the original output bytes exactly; M6 policy count/sensitivity/audit CSV files were also byte-identical. The M6 `comparison_summary.json` was not byte-identical solely because its `metadata.inputs.m4_dir` field named the new `outputs/reproduced_m4` folder.
- Verified active Python files contain no literal personal `/Users/...`, `/home/...`, `/mnt/...`, or Windows drive-absolute paths. The included scripts use repository-relative default output paths and **must be run from the repository root**, as the README specifies.
- No API keys, credentials, personal health records, or non-synthetic research inputs were identified in the files selected for release.
- **Limit of local verification:** the Streamlit package was not available in the inspection environment, so the interactive application was not opened in a live browser. Its data-loader and presentation integration tests passed. GitHub Actions is included but its remote execution is not yet verified.

## Before making the repository public

Review the included PDF for any information you do not want publicly indexed. Decide whether to keep the old, separate GitHub repository; changing the contents of an existing public repository does **not** remove historical commits. Consider creating a new repository for this final project and changing the old one to private or archiving it separately.

This audit is about software packaging and reproducibility, **not** clinical software validation.
