# Stage 1 & Stage 2 Quantitative Summary Tables

- **Generated at**: 2026-12-03 09:36 UTC+08:00
- **Figures**: `fig1_soccer_orientation_and_updates.svg`, `fig2_pole_actor_drift_comparison.svg`, `fig3_pole_stress_bars.svg`

## 1. Football-Kicking (`q1_soccer`)

| Variant | Seeds | Iters | Orient <= 0.12 (post-warmup) | Min Orient RMSE | Final Orient RMSE | Final World RMSE | Final Ball RMSE | Accepted Updates | Verified Success |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Stage 1 Baseline | 1 | 1500 | 9.2% | 0.1156 | 0.1278 | 0.1404 | 0.0388 | 10.0 | 95.5% |
| Stage 2 Full Improved | 2 | 1500 ± 0 (n=2) | 100.0 ± 0.0 (n=2)% | 0.0995 ± 0.0008 (n=2) | 0.1028 ± 0.0023 (n=2) | 0.1444 ± 0.0086 (n=2) | 0.0393 ± 0.0021 (n=2) | 11.0 ± 1.4 (n=2) | 95.5 ± 0.0 (n=2)% |
| Stage 2 Orient+Cosine | 2 | 1500 ± 0 (n=2) | 100.0 ± 0.0 (n=2)% | 0.0986 ± 0.0037 (n=2) | 0.1042 ± 0.0032 (n=2) | 0.1408 ± 0.0045 (n=2) | 0.0390 ± 0.0006 (n=2) | 17.5 ± 12.0 (n=2) | 95.5 ± 0.0 (n=2)% |

## 2. Pole-Weaving (`pole_task`)

| Variant | Seeds | Acceptance (20 trials) | Best `nominal-01` RMSE | Best `eval-01` RMSE | Final `nominal-01` RMSE | Final `eval-01` RMSE | Held-Out Drift (`final/best`) | Stop Reason |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Stage 1 Baseline | 1 | 100.0% | 0.0232 | 0.0264 | 0.1242 | 0.4619 | 17.49x | `recipe_exhausted` |
| Stage 2 Anti-Drift | 2 | 100.0 ± 0.0 (n=2)% | 0.0251 ± 0.0039 (n=2) | 0.0258 ± 0.0051 (n=2) | 0.0295 ± 0.0024 (n=2) | 0.0290 ± 0.0016 (n=2) | 1.15 ± 0.29 (n=2)x | `recipe_exhausted` |
| Stage 2 Fast Anchor | 1 | 100.0% | 0.0325 | 0.0292 | 0.0322 | 0.0438 | 1.50x | `recipe_exhausted` |
| Stage 2 Robust-Push | 2 | 100.0 ± 0.0 (n=2)% | 0.0267 | 0.0217 | 0.0295 ± 0.0109 (n=2) | 0.0250 ± 0.0020 (n=2) | 1.21x | `recipe_exhausted` |

## 3. Pole-Weaving Stress Evaluation

| Model | tier0_clean | tier1_sensor_action_noise | tier2_domain_rand_push | tier3_extreme_stress |
| --- | ---: | ---: | ---: | ---: |
| official_demo | 100.0% | 100.0% | 97.5% | 92.5% |
| fast_anchor_seed0 | 100.0% | 92.5% | 87.5% | 95.0% |
| anti_drift_seed0 | 100.0% | 100.0% | 95.0% | 92.5% |
| anti_drift_seed1 | 100.0% | 95.0% | 97.5% | 100.0% |
| robust_push_seed0 | 100.0% | 100.0% | 100.0% | 100.0% |
| robust_push_seed1 | 100.0% | 85.0% | 100.0% | 100.0% |
