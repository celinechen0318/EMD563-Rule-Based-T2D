# Rule-Based Digital Diabetes Intervention

**EMD 600 Independent Study · November 2026**

**Development and Simulation-Based Evaluation of a Rule-Based Digital Intervention Framework for Older Adults with Type 2 Diabetes**

[Research report (PDF)](paper/EMD600_ResearchReport.pdf) · [Video demonstration](demo/EMD563_demo.mp4) · [Reproduction details](docs/REPRODUCING_RESULTS.md) · [Demo guide](docs/DEMO_GUIDE.md) · [Results summary](docs/RESULTS_AT_A_GLANCE.md)

> **Research prototype — not for clinical use.** All patient profiles and measurements are synthetic. The rules and messages have not been independently clinically validated. No patient outcomes, cognitive-burden effects, or real-world safety outcomes were evaluated.

## 1. Project overview

This independent study develops and tests a **transparent Python rule engine** that turns simulated health measurements and patient characteristics into short, fixed-template messages. The system includes:

- Individualized glucose and blood pressure targets for programmed health-status groups.
- Priority rules for hypoglycemia, emergency situations, medication reminders, and guarded activity suggestions.
- Auditable outcomes for each rule: **pushed**, **suppressed**, or **logged**.
- A descriptive comparison with an earlier software engine.
- An **offline** comparison of three routine blood pressure notification strategies: **Policy A** (24-hour cooldown, baseline), **Policy B** (72-hour cooldown), and **Policy C** (episode-based follow-up).
- A Streamlit research demonstration that displays selected synthetic scenarios and saved simulation results.

The baseline study uses **30 synthetic patients × 30 days = 2,700 health records**, with seed `5632026`. There are **901 BP observations**. Policies B and C are **research-only replay analyses**, not active policies in the patient-facing demo. The evaluated system uses fixed message templates and does not implement an LLM or QLoRA fine-tuning.

### Clinical rationale and conservative rule design

The health-status grouping and selected glucose and blood pressure targets were **informed by the ADA Standards of Care in Diabetes—2026**. Published studies of health-status differences and glycemic variability in older adults with type 2 diabetes provide additional context for the synthetic scenarios. The program uses **simplified research rules** and study-defined assumptions; the synthetic measurements were **not calibrated to real patient trajectories**.

The engine gives higher priority to hypoglycemia and emergency-related messages than to routine reminders. Because the available simulated fields cannot support a full clinical exercise assessment, a gentle activity suggestion is considered only when glucose is **above the patient's programmed target but no higher than 250 mg/dL**, the patient is sedentary, no symptoms are recorded, and the synthetic activity eligibility flag is true. The **250 mg/dL limit is a precautionary condition for automated messaging**, not a claim that exercise is necessarily unsafe above that value or a universally prescribed clinical cutoff.

Blood pressure notification cooldowns and episode definitions are **experimental software settings** used to compare reminder frequency and algorithm-defined episode coverage. They are not clinical follow-up schedules.

## Video Demonstration

The video below demonstrates the Streamlit research prototype.

https://github.com/user-attachments/assets/b7567eee-bab2-4849-8a2f-77d4b9a44bbc

The video shows the patient-facing interface, selected synthetic patient scenarios, and the simulation results. This is a research prototype using synthetic data and is not intended for clinical use.

## 2. Main results

| Research output | Finding |
|---|---|
| Predefined rule verification | 32/32 expected outputs |
| Full synthetic evaluation | 1,248 decisions: 841 pushed, 401 logged, 6 suppressed |
| Baseline blood pressure reminders | 629 (74.8% of all 841 pushes) |
| Policy A / B / C BP reminders | 629 / 247 / 137 |
| Change from A | B: 60.7% fewer; C: 78.2% fewer |
| Algorithm-defined elevated-BP episodes with ≥1 notification | 61/61 under each main policy |

The episode definitions and notification coverage are **software-defined**; these numbers do **not** establish a clinically optimal strategy or patient benefit. See the [report](paper/EMD600_ResearchReport.pdf) for full methods, limitations, and figures.

## 3. Repository structure

The folders are organized by **research function**, not by the order in which someone needs to open files.

```text
EMD563-Rule-Based-T2D/
├── app.py                          # Streamlit research demo (visualization only)
├── run_synthetic_demo.py           # M3: generate synthetic profiles and readings
├── run_evaluation.py               # M4: verification, full evaluation, legacy comparison
├── run_reporting.py                # M5: generate descriptive tables and figures
├── run_bp_diagnostic.py            # Supplemental: analyze baseline BP reminders
├── run_alert_strategy_comparison.py # M6: offline BP policy A/B/C replay
├── run_alert_strategy_figures.py   # Supplemental: M6 graphs
├── run_core_example.py             # Small standalone rule-engine example
├── run_storage_example.py          # Small temporary SQLite example
├── src/
│   ├── core/                       # Classification, target thresholds, engine and storage
│   ├── simulation/                 # Synthetic patient and measurement generator
│   ├── evaluation/                 # Verification, metrics, legacy comparison and BP replay
│   ├── reporting/                  # Tables and plotting functions
│   └── demo/                       # Read-only result loading and UI helpers
├── evaluation/manual_cases.json   # Independently specified rule-verification cases
├── scripts/
│   ├── reproduce_all.py            # Run the complete research pipeline in one command
│   └── verify_saved_results.py     # Check included, frozen result counts
├── tests/                          # Automated rule, simulation and interface tests
├── outputs/                        # Frozen synthetic inputs, data tables and plots
├── paper/                           # Final EMD600 research report (PDF)
├── demo/                           # Recorded Streamlit demonstration (demo.mp4)
├── docs/                            # File guide, results, reproducibility and demo notes
├── .github/workflows/tests.yml     # GitHub Actions test workflow
├── .gitignore                       # Excludes temporary files and regenerated output
└── requirements.txt                 # Required third-party Python packages
```

### What do the main Python files do?

| File | Role | Run it directly? |
|---|---|---|
| `app.py` | Opens the Streamlit Patient Demo, Researcher View, and Simulation Results pages | **Yes**, to view the interface |
| `run_synthetic_demo.py` | Builds synthetic profiles, readings and injected test scenarios; exports M3 files | **Yes**, for full reproduction |
| `run_evaluation.py` | Runs the 32 predefined cases, evaluates the synthetic cohort, compares earlier/revised engines and runs data sensitivities | **Yes**, for full reproduction |
| `run_reporting.py` | Converts M4 results into derived summary tables and figures | **Yes**, after M4 |
| `run_bp_diagnostic.py` | Investigates the high BP reminder volume in the baseline outputs | Optional analysis |
| `run_alert_strategy_comparison.py` | Replays A/B/C with the same synthetic BP inputs; writes M6 tables and audits | **Yes**, for policy reproduction |
| `run_alert_strategy_figures.py` | Creates additional figures from saved M6 result tables | Optional graphs |
| `run_core_example.py` | Shows one small fixed-template rule evaluation | Optional demonstration |
| `run_storage_example.py` | Shows how readings and rule decisions are stored in a **temporary** SQLite database | Optional demonstration |
| `scripts/verify_saved_results.py` | Confirms headline paper counts in the included archived output files | **Yes**, quick integrity check |
| `scripts/reproduce_all.py` | Calls the verification, M3/M4/M5, BP diagnostic, and M6 scripts in sequence | **Yes**, easiest full reproduction |

**The files in `src/` are imported by these scripts.** They are modules, not separate applications, so you do not need to manually execute each `.py` file. For a per-module description, see the [source file guide](docs/FILE_GUIDE.md).

## 4. Setup

**Requirements:** Python 3.11 or 3.12, with packages listed in `requirements.txt`. Python's standard library is sufficient for the core evaluation; `matplotlib` supports the report figures and `streamlit`/`pandas` support the UI.

You may use an **Conda environment**. For example, if your environment is already named `emd563`:

```bash
conda activate emd563
python --version
```

If your environment does not yet contain the required packages, run **from the repository root**:

```bash
python -m pip install -r requirements.txt
```

The repository does not require a model download, API key, real patient records, or an external database server. Avoid uploading `.env`, personal local databases, virtual environments, or machine-specific configuration to GitHub; `.gitignore` excludes common examples.

## 5. How to run the project

### A. Check that the code and saved data are usable

```bash
python -m unittest discover -s tests -q
python scripts/verify_saved_results.py
```

The repository has **125 automated tests**; they test implementation behavior, **not** clinical accuracy. `verify_saved_results.py` checks frozen outputs independently. The tests use the built-in `unittest` module; installing `pytest` is optional.

### B. Launch the Streamlit app (no simulation rerun necessary)

```bash
python -m streamlit run app.py
```

Open the local URL shown in the terminal, usually `http://localhost:8501`. The demo reads the **included, saved synthetic data and results**. It does **not** regenerate the 30-day cohort or recompute all M4/M6 analyses each time you open it. See [Demo guide](docs/DEMO_GUIDE.md).

### C. Reproduce the full study — one command

```bash
python scripts/reproduce_all.py
```

This is a **convenience runner for multiple existing scripts**, not a replacement for the methods. It runs tests; checks archived results; regenerates the M3 cohort; runs M4 evaluation/verification and sensitivities; creates M5 tables; runs the supplementary BP diagnostic; replays M6 policies; and writes supplementary M6 charts. It then checks newly generated headline counts against the research report.

**Important:** The runner writes to `outputs/reproduced_*/` and leaves all frozen files in `outputs/m3_*`, `outputs/m4_*`, `outputs/m5_*`, and `outputs/m6_*` untouched. Regenerated folders are Git-ignored.

### D. Reproduce step by step (same underlying research scripts)

Run these from the repository root, in this order:

```bash
# M3 — synthetic patients and 30-day measurements
python run_synthetic_demo.py --output-dir outputs/reproduced_m3

# M4 — rule verification, evaluation, legacy comparison, sensitivities
python run_evaluation.py --output-dir outputs/reproduced_m4

# M5 — descriptive reporting from M4
python run_reporting.py --source-dir outputs/reproduced_m4 --out-dir outputs/reproduced_m5

# Supplemental — read-only BP-01 diagnostic, uses M3 and M4
python run_bp_diagnostic.py --m3-dir outputs/reproduced_m3 --m4-dir outputs/reproduced_m4 --out-dir outputs/reproduced_bp_diagnostic

# M6 — offline policy A/B/C comparison, uses M3 and M4
python run_alert_strategy_comparison.py --m3-dir outputs/reproduced_m3 --m4-dir outputs/reproduced_m4 --out-dir outputs/reproduced_m6

# Supplemental — M6 visualizations
python run_alert_strategy_figures.py --source-dir outputs/reproduced_m6 --out-dir outputs/reproduced_m6_figures
```

M4 independently regenerates the cohort with the same default seed and assumptions. The reproduced M3 files are passed explicitly to the BP diagnostic and M6 replay. If you want just the demo, **only step B is needed**. If you want just to verify the saved paper results, **step A is sufficient**. For reproducibility, use **C** or **D**. More methodology and output details: [REPRODUCING_RESULTS.md](docs/REPRODUCING_RESULTS.md).

## 6. Output folders and their meaning

| Frozen directory | What it contains |
|---|---|
| `outputs/m3_seed5632026_n30_d30/` | Synthetic patient profiles, 2,700 measurements, scenario labels, generation manifest |
| `outputs/m4_eval_seed5632026_n30_d30/` | Verification results, all-rule decision audit, legacy comparison, synthetic sensitivity results |
| `outputs/m5_report_seed5632026_n30_d30/` | M4-based summary tables and descriptive plots |
| `outputs/bp01_diagnostic_seed5632026/` | Supplemental investigation of BP reminders |
| `outputs/m6_alert_strategy_seed5632026/` | Policy A/B/C counts, individual-reading audits, sensitivity tables, research summary |
| `outputs/m6_alert_figures/` | Supplemental plots derived from the M6 tables |

The exact figures shown in the **research report PDF** are part of the report. Additional figures in `outputs/` are supplementary generated analysis assets; do not assume their filenames match the paper's Figure 1/2 numbering.

## 7. Interpretation and limitations

- Targets and classification criteria are **simplified research implementations** informed by ADA 2026, not complete medical instructions.
- The 32 verification cases confirm matching **predefined software outputs**, not independent clinical safety.
- The 1,782-record earlier/revised comparison is descriptive; the engines do not share identical rule sets or input fields.
- Episode coverage is algorithm-defined; 61/61 notified episodes does not mean that every clinically important event is captured.
- No real patients, usability study, or clinical outcome evaluation were included. The intervention is **rule-based**, with fixed text templates and **no implemented LLM**.
- The conservative activity conditions and notification schedules were **not independently reviewed for clinical appropriateness** and should not be used to guide patient care.

## 8. Research report and citation

For the full study, including the ADA references, Methods, Results, Discussion, and limitations, see [EMD600_ResearchReport.pdf](paper/EMD600_ResearchReport.pdf).

Suggested reference until a publication record is available: *Development and Simulation-Based Evaluation of a Rule-Based Digital Intervention Framework for Older Adults with Type 2 Diabetes* (2026), EMD 600 independent-study research report. No journal acceptance or DOI is claimed.


## 9. AI use disclosure

ChatGPT (OpenAI) was used as an assistive tool for Python code development and debugging, project documentation, and drafting and revising parts of the research report. The author reviewed the implemented rules, simulation results, and references and is responsible for the final research content.

**No large language model (LLM) or QLoRA fine-tuning was implemented in the evaluated intervention.** All patient-facing messages in this study were produced from predefined Python rules and fixed text templates. AI-assisted research development should not be confused with an AI-driven patient intervention.
