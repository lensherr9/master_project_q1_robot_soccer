# Pole-Weaving Stage 2 Robustness Stress Report

- **Seed**: `20261103`
- **Trials per (case, tier)**: `20`
- **Device**: `cpu`
- **Cases**: `nominal-01`, `eval-01`

## Checkpoints

- **official_demo**: `/home/ubuntu-user/robot football/q1/master_project_q1_robot_soccer/logs/q1-pole-weaving/pole-demo.pt`
- **fast_anchor_seed0**: `/home/ubuntu-user/robot football/q1/master_project_q1_robot_soccer/logs/q1-pole-weaving-s2-fast-anchor-seed0/run-20261128-175222/best.pt`
- **anti_drift_seed0**: `/home/ubuntu-user/robot football/q1/master_project_q1_robot_soccer/logs/q1-pole-weaving-s2-anti_drift-seed0/run-20261128-204528/best.pt`
- **anti_drift_seed1**: `/home/ubuntu-user/robot football/q1/master_project_q1_robot_soccer/logs/q1-pole-weaving-s2-anti_drift-seed1/run-20261128-204535/best.pt`
- **robust_push_seed0**: `/home/ubuntu-user/robot football/q1/master_project_q1_robot_soccer/logs/q1-pole-weaving-s2-robust_push-seed0/run-20261128-225844/best.pt`
- **robust_push_seed1**: `/home/ubuntu-user/robot football/q1/master_project_q1_robot_soccer/logs/q1-pole-weaving-s2-robust_push-seed1/run-20261128-220937/best.pt`

## Stress Comparison Table

| Case | Tier | Checkpoint | Pass Rate | Route Done | Fall Rate | Collision Rate | RMSE (m) | Endpoint Dist (m) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `nominal-01` | `tier0_clean` | `official_demo` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0418 ± 0.0000 | 0.0609 ± 0.0000 |
| `nominal-01` | `tier0_clean` | `fast_anchor_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0325 ± 0.0000 | 0.0294 ± 0.0000 |
| `nominal-01` | `tier0_clean` | `anti_drift_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0278 ± 0.0000 | 0.0194 ± 0.0000 |
| `nominal-01` | `tier0_clean` | `anti_drift_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0223 ± 0.0000 | 0.0376 ± 0.0000 |
| `nominal-01` | `tier0_clean` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0381 ± 0.0000 | 0.0620 ± 0.0000 |
| `nominal-01` | `tier0_clean` | `robust_push_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0267 ± 0.0000 | 0.0310 ± 0.0000 |
| `nominal-01` | `tier1_sensor_action_noise` | `official_demo` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0400 ± 0.0029 | 0.0575 ± 0.0087 |
| `nominal-01` | `tier1_sensor_action_noise` | `fast_anchor_seed0` | 90.0% (18/20) | 90.0% | 10.0% | 0.0% | 0.0378 ± 0.0159 | 0.1136 ± 0.2430 |
| `nominal-01` | `tier1_sensor_action_noise` | `anti_drift_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0314 ± 0.0063 | 0.0207 ± 0.0052 |
| `nominal-01` | `tier1_sensor_action_noise` | `anti_drift_seed1` | 95.0% (19/20) | 95.0% | 5.0% | 0.0% | 0.0266 ± 0.0059 | 0.0762 ± 0.1643 |
| `nominal-01` | `tier1_sensor_action_noise` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0366 ± 0.0025 | 0.0539 ± 0.0059 |
| `nominal-01` | `tier1_sensor_action_noise` | `robust_push_seed1` | 85.0% (17/20) | 85.0% | 15.0% | 0.0% | 0.0371 ± 0.0183 | 0.1536 ± 0.2922 |
| `nominal-01` | `tier2_domain_rand_push` | `official_demo` | 95.0% (19/20) | 95.0% | 0.0% | 5.0% | 0.0409 ± 0.0120 | 0.0964 ± 0.2445 |
| `nominal-01` | `tier2_domain_rand_push` | `fast_anchor_seed0` | 85.0% (17/20) | 85.0% | 0.0% | 15.0% | 0.0358 ± 0.0086 | 0.4818 ± 1.0519 |
| `nominal-01` | `tier2_domain_rand_push` | `anti_drift_seed0` | 90.0% (18/20) | 90.0% | 0.0% | 10.0% | 0.0391 ± 0.0101 | 0.3351 ± 0.8804 |
| `nominal-01` | `tier2_domain_rand_push` | `anti_drift_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0367 ± 0.0105 | 0.0349 ± 0.0300 |
| `nominal-01` | `tier2_domain_rand_push` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0407 ± 0.0127 | 0.0452 ± 0.0306 |
| `nominal-01` | `tier2_domain_rand_push` | `robust_push_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0388 ± 0.0166 | 0.0473 ± 0.0365 |
| `nominal-01` | `tier3_extreme_stress` | `official_demo` | 90.0% (18/20) | 90.0% | 0.0% | 10.0% | 0.0410 ± 0.0136 | 0.4376 ± 1.2100 |
| `nominal-01` | `tier3_extreme_stress` | `fast_anchor_seed0` | 90.0% (18/20) | 90.0% | 0.0% | 10.0% | 0.0392 ± 0.0085 | 0.3344 ± 0.8850 |
| `nominal-01` | `tier3_extreme_stress` | `anti_drift_seed0` | 90.0% (18/20) | 90.0% | 5.0% | 5.0% | 0.0403 ± 0.0087 | 0.2271 ± 0.6526 |
| `nominal-01` | `tier3_extreme_stress` | `anti_drift_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0379 ± 0.0091 | 0.0372 ± 0.0313 |
| `nominal-01` | `tier3_extreme_stress` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0397 ± 0.0093 | 0.0408 ± 0.0278 |
| `nominal-01` | `tier3_extreme_stress` | `robust_push_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0391 ± 0.0102 | 0.0423 ± 0.0329 |
| `eval-01` | `tier0_clean` | `official_demo` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0408 ± 0.0000 | 0.0644 ± 0.0000 |
| `eval-01` | `tier0_clean` | `fast_anchor_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0292 ± 0.0000 | 0.0334 ± 0.0000 |
| `eval-01` | `tier0_clean` | `anti_drift_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0222 ± 0.0000 | 0.0234 ± 0.0000 |
| `eval-01` | `tier0_clean` | `anti_drift_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0294 ± 0.0000 | 0.0333 ± 0.0000 |
| `eval-01` | `tier0_clean` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0378 ± 0.0000 | 0.0496 ± 0.0000 |
| `eval-01` | `tier0_clean` | `robust_push_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0217 ± 0.0000 | 0.0369 ± 0.0000 |
| `eval-01` | `tier1_sensor_action_noise` | `official_demo` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0383 ± 0.0023 | 0.0600 ± 0.0063 |
| `eval-01` | `tier1_sensor_action_noise` | `fast_anchor_seed0` | 95.0% (19/20) | 95.0% | 5.0% | 0.0% | 0.0379 ± 0.0109 | 0.0711 ± 0.1642 |
| `eval-01` | `tier1_sensor_action_noise` | `anti_drift_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0322 ± 0.0050 | 0.0260 ± 0.0208 |
| `eval-01` | `tier1_sensor_action_noise` | `anti_drift_seed1` | 95.0% (19/20) | 95.0% | 5.0% | 0.0% | 0.0305 ± 0.0102 | 0.0731 ± 0.1566 |
| `eval-01` | `tier1_sensor_action_noise` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0364 ± 0.0021 | 0.0510 ± 0.0047 |
| `eval-01` | `tier1_sensor_action_noise` | `robust_push_seed1` | 85.0% (17/20) | 85.0% | 15.0% | 0.0% | 0.0340 ± 0.0140 | 0.1657 ± 0.3165 |
| `eval-01` | `tier2_domain_rand_push` | `official_demo` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0415 ± 0.0141 | 0.0488 ± 0.0322 |
| `eval-01` | `tier2_domain_rand_push` | `fast_anchor_seed0` | 90.0% (18/20) | 90.0% | 5.0% | 5.0% | 0.0357 ± 0.0073 | 0.3073 ± 1.0651 |
| `eval-01` | `tier2_domain_rand_push` | `anti_drift_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0396 ± 0.0101 | 0.0425 ± 0.0244 |
| `eval-01` | `tier2_domain_rand_push` | `anti_drift_seed1` | 95.0% (19/20) | 95.0% | 5.0% | 0.0% | 0.0351 ± 0.0083 | 0.0621 ± 0.0985 |
| `eval-01` | `tier2_domain_rand_push` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0386 ± 0.0108 | 0.0445 ± 0.0322 |
| `eval-01` | `tier2_domain_rand_push` | `robust_push_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0367 ± 0.0091 | 0.0449 ± 0.0329 |
| `eval-01` | `tier3_extreme_stress` | `official_demo` | 95.0% (19/20) | 95.0% | 5.0% | 0.0% | 0.0427 ± 0.0113 | 0.0796 ± 0.1204 |
| `eval-01` | `tier3_extreme_stress` | `fast_anchor_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0393 ± 0.0092 | 0.0446 ± 0.0326 |
| `eval-01` | `tier3_extreme_stress` | `anti_drift_seed0` | 95.0% (19/20) | 95.0% | 5.0% | 0.0% | 0.0422 ± 0.0130 | 0.2612 ± 0.9607 |
| `eval-01` | `tier3_extreme_stress` | `anti_drift_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0372 ± 0.0091 | 0.0398 ± 0.0314 |
| `eval-01` | `tier3_extreme_stress` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0421 ± 0.0113 | 0.0461 ± 0.0276 |
| `eval-01` | `tier3_extreme_stress` | `robust_push_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0393 ± 0.0094 | 0.0459 ± 0.0306 |
