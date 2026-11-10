# Milestone 06: BP-01 notification strategy comparison (research-only)

## Design

Prespecified A/B/C notification policies were replayed on the **same frozen 30-person, 30-day, synthetic cohort**, with 901 BP measurements and 634 BP observations above the project's existing individualized targets. The clinical BP threshold and all non-BP outputs were held fixed. All four BP-01 opportunities originally suppressed by higher-priority low-glucose alerts remain suppressed in all scenarios.

- **A — Original:** mirror the previously validated rule-engine BP-01 delivery and 24h cooldown.
- **B — 72h cooldown:** evaluate every above-target BP measurement with a minimum 72-hour gap from the last delivered BP reminder (other-safety-suppressed observations remain suppressed).
- **C — Pattern-based:** initial reminder on the first eligible above-target observation of an episode. Further follow-ups require at least 3 distinct above-target measurement **dates** in the preceding 7 days and a minimum 7 days since the last delivered BP message. Two successive measured days in target reset the episode. These are research design assumptions, not clinical recommendations.

## Results from the fixed cohort

| Measure | A: Original | B: 72h | C: Pattern |
|---|---:|---:|---:|
| BP-01 pushes | 629 | 247 | 137 |
| Difference vs A | 0 | -382 (60.7% fewer) | -492 (78.2% fewer) |
| BP repeats within an episode | 568 | 186 | 76 |
| Elevated-BP episodes receiving >=1 alert | 61/61 | 61/61 | 61/61 |
| Total pushes (including fixed non-BP messages) | 841 | 459 | 349 |
| Median BP pushes per patient | 26.5 | 10.0 | 5.0 |

## Notification-parameter sensitivity (unchanged synthetic inputs)

| Variation | BP pushes | Episodes receiving an alert |
|---|---:|---:|
| B_48h | 347 | 61 |
| B_96h | 194 | 56 |
| B_168h | 124 | 49 |
| C_followup_5d | 163 | 61 |
| C_followup_10d | 102 | 61 |
| C_confirm_2of7 | 137 | 61 |
| C_confirm_4of7 | 137 | 61 |

Other rule outputs and **10 pre-existing high-priority glucose/symptom pushes** remain unchanged *by construction* in this shadow analysis. That is an implementation invariant, **not evidence of clinical safety**. Earlier M5 results are preserved as baseline; any eventual change to the live engine requires separate clinical review and integrated testing.

## Report-ready Results (draft)

Across 901 synthetic BP measurements, 634 exceeded their preconfigured BP target. The original rule issued 629 BP notifications over 30 days. With the same readings and BP targets, a 72-hour cooldown replay produced 247 notifications (60.7% fewer), while an episode-based policy produced 137 (78.2% fewer). Within-episode repeat messages declined from 568 to 186 and 76, respectively. All three strategies notified at least once for each of 61 algorithm-defined elevated-BP episodes, although longer alternative cooldowns of 96 and 168 hours left some episodes without a BP message. The number of non-BP messages remained fixed by design. These differences reflect simulated delivery policies, not independently adjudicated clinical appropriateness or patient outcomes.

## Report-ready Methods (draft)

We conducted a deterministic, within-cohort replay of three alternative BP notification strategies using 30 entirely synthetic adults, 30 days of observations and frozen rule-engine outputs. BP-01 eligibility continued to use the pre-existing individualized thresholds, with systolic or diastolic readings at or above the respective target boundary. The original strategy was compared with a 72-hour notification gap and a longitudinal episode-based strategy. The latter issued an initial alert for an eligible above-target measurement and allowed subsequent follow-up alerts only after three distinct high-measurement days within seven days and at least seven days after the preceding message. Episodes were reset after two consecutive measured days within target. Decisions suppressed by other immediate-priority rules and all non-BP decisions were kept unchanged. We compared BP-specific and total simulated message counts, repeats per episode, patient and subgroup alert burden, and coverage of observed elevated-BP episodes; these are software output metrics rather than clinical outcomes.

## Key caveats

Some longer fixed cooldown variants leave above-target event episodes without a message, illustrating that reducing push volume alone is not sufficient for selecting a strategy. The synthetic BP process has not been calibrated to clinical populations. No symptom-rich hypertensive crisis triage or independent clinical appropriateness adjudication is represented here. Fewer messages do not imply reduced cognitive burden, improved adherence, or maintained patient safety. The episode definitions, confirmation criteria and notification intervals were research assumptions. Results are sensitive to the number and scheduling of BP measurements and the 30-day follow-up period; varying cadence, thresholds and patient mix will require separate evaluation. Comparison outputs are preliminary and should not replace the existing M5 manuscript until the analysis has been reviewed.
