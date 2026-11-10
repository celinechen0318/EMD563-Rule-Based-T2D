# Results at a glance (frozen synthetic evaluation)

These are precomputed research-program outputs, **not** estimates of clinical efficacy.

| Metric | Recorded result |
|---|---:|
| Synthetic profiles / older adults (65+) | 30 / 27 |
| Days / health records | 30 / 2,700 |
| Prespecified software verification cases passed | 32 / 32 |
| Rule decisions / pushed / logged / suppressed | 1,248 / 841 / 401 / 6 |
| BP measurements / above programmed target | 901 / 634 |
| BP pushes in revised baseline / fixed non-BP pushes | 629 / 212 |
| Glucose readings below 70 mg/dL with safety push | 5 / 5 |
| Comparable old-versus-new records | 1,782 |
| Pushed notifications, earlier vs revised (comparable subset) | 887 vs 779 |
| BP pushes A, B, C | 629, 247, 137 |
| Reduction B, C vs A | 60.7%, 78.2% |
| Algorithm-defined BP episodes with ≥1 reminder (A/B/C) | 61/61 for each |

**Sources of record:** `outputs/m4_eval_seed5632026_n30_d30/summary.json`, `outputs/m6_alert_strategy_seed5632026/strategy_summary.csv`, `paper/EMD563_ResearchReport.pdf`. These results are tied to the included synthetic inputs and software rules. They do not demonstrate clinical validity, usability, or safe deployment.
