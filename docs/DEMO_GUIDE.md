# Research demonstration guide

The Streamlit interface is a **read-only demonstration** of a deterministic rule engine, using **synthetic** profiles and measurements. It is **not** a clinical tool and does not provide validated medical advice.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m streamlit run app.py
```

Run these commands from the repository root. Streamlit prints a local URL (usually `http://localhost:8501`). Stop with `Ctrl+C`.

## Suggested demonstration

1. Open **Patient Demo** to view an existing synthetic older-adult profile and the patient-facing fixed-template message.
2. Expand **Researcher View** to inspect the programmed targets and pushed, logged or suppressed rules. This does not change the decisions.
3. Select the predefined **confusion and very low glucose** scenario to show emergency-priority handling; alternatively, select **low glucose and missed medication** to show suppression of a lower-priority reminder.
4. Select the markedly elevated glucose scenario to illustrate the exercise guardrails.
5. Open **Simulation Results** to compare the saved BP strategy outputs: 629 (A, 24 h), 247 (B, 72 h), 137 (C, episode-based). All three notify 61/61 **algorithm-defined** episodes at least once.

## Data provenance and limitations

- The demo replays 2,700 frozen readings using `src/core/engine.py`, and `src/demo/research_data.py` checks decisions against the saved M4 audit.
- Policy B/C figures reflect **offline replays**, not deployed patient-facing policies.
- No real patient data, patient feedback, usability measurements, clinical validation, or clinical benefit evaluation are included.
- Messages come from predefined templates. An experimental language model is not required or integrated.
- The historical comparator in `src/evaluation/legacy_logic.py` is only for reproducing an earlier software version, not for use in the demo.
