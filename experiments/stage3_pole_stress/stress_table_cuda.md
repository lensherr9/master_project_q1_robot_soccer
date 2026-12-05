# Pole-Weaving Stage 2 Robustness Stress Report

- **Seed**: `20261103`
- **Trials per (case, tier)**: `20`
- **Device**: `cuda:0`
- **Cases**: `nominal-01`, `eval-01`

## Checkpoints

- **robust_push_seed0**: `/home/ubuntu-user/robot soccer/master_project_q1_robot_soccer/logs/q1-pole-weaving-s2-robust_push-seed0/run-20261128-225844/best.pt`
- **robust_push_seed1**: `/home/ubuntu-user/robot soccer/master_project_q1_robot_soccer/logs/q1-pole-weaving-s2-robust_push-seed1/run-20261128-220937/best.pt`

## Stress Comparison Table

| Case | Tier | Checkpoint | Pass Rate | Route Done | Fall Rate | Collision Rate | RMSE (m) | Endpoint Dist (m) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `nominal-01` | `tier0_clean` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0360 ± 0.0000 | 0.0559 ± 0.0000 |
| `nominal-01` | `tier0_clean` | `robust_push_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0252 ± 0.0000 | 0.0266 ± 0.0000 |
| `nominal-01` | `tier1_sensor_action_noise` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0374 ± 0.0036 | 0.0548 ± 0.0062 |
| `nominal-01` | `tier1_sensor_action_noise` | `robust_push_seed1` | 85.0% (17/20) | 85.0% | 15.0% | 0.0% | 0.0350 ± 0.0127 | 0.7105 ± 1.6176 |
| `nominal-01` | `tier2_domain_rand_push` | `robust_push_seed0` | 0.0% (0/20) | 0.0% | 0.0% | 0.0% | 0.0118 ± 0.0031 | 5.1480 ± 0.2943 |
| `nominal-01` | `tier2_domain_rand_push` | `robust_push_seed1` | 0.0% (0/20) | 0.0% | 0.0% | 0.0% | 0.0170 ± 0.0056 | 5.1364 ± 0.3017 |
| `nominal-01` | `tier3_extreme_stress` | `robust_push_seed0` | 0.0% (0/20) | 0.0% | 0.0% | 0.0% | 0.0136 ± 0.0042 | 5.1531 ± 0.2911 |
| `nominal-01` | `tier3_extreme_stress` | `robust_push_seed1` | 0.0% (0/20) | 0.0% | 0.0% | 0.0% | 0.0170 ± 0.0057 | 5.1396 ± 0.2990 |
| `eval-01` | `tier0_clean` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0385 ± 0.0000 | 0.0518 ± 0.0000 |
| `eval-01` | `tier0_clean` | `robust_push_seed1` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0218 ± 0.0000 | 0.0408 ± 0.0000 |
| `eval-01` | `tier1_sensor_action_noise` | `robust_push_seed0` | 100.0% (20/20) | 100.0% | 0.0% | 0.0% | 0.0373 ± 0.0020 | 0.0485 ± 0.0061 |
| `eval-01` | `tier1_sensor_action_noise` | `robust_push_seed1` | 85.0% (17/20) | 85.0% | 15.0% | 0.0% | 0.0379 ± 0.0186 | 0.1422 ± 0.2522 |
| `eval-01` | `tier2_domain_rand_push` | `robust_push_seed0` | 0.0% (0/20) | 0.0% | 0.0% | 0.0% | 0.0121 ± 0.0032 | 5.2464 ± 0.2988 |
| `eval-01` | `tier2_domain_rand_push` | `robust_push_seed1` | 0.0% (0/20) | 0.0% | 0.0% | 0.0% | 0.0161 ± 0.0050 | 5.2345 ± 0.3063 |
| `eval-01` | `tier3_extreme_stress` | `robust_push_seed0` | 0.0% (0/20) | 0.0% | 0.0% | 0.0% | 0.0130 ± 0.0038 | 5.2436 ± 0.3003 |
| `eval-01` | `tier3_extreme_stress` | `robust_push_seed1` | 0.0% (0/20) | 0.0% | 0.0% | 0.0% | 0.0172 ± 0.0057 | 5.2365 ± 0.3067 |
