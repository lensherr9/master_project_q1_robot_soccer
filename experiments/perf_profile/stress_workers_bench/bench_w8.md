# Pole-Weaving Stage 2 Robustness Stress Report

- **Seed**: `20261103`
- **Trials per (case, tier)**: `4`
- **Device**: `cpu`
- **Cases**: `nominal-01`, `eval-01`

## Checkpoints

- **official_demo**: `/home/ubuntu-user/soccer_robot/master_project_q1_robot_soccer/logs/q1-pole-weaving/pole-demo.pt`

## Stress Comparison Table

| Case | Tier | Checkpoint | Pass Rate | Route Done | Fall Rate | Collision Rate | RMSE (m) | Endpoint Dist (m) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `nominal-01` | `tier0_clean` | `official_demo` | 100.0% (4/4) | 100.0% | 0.0% | 0.0% | 0.0418 ± 0.0000 | 0.0609 ± 0.0000 |
| `nominal-01` | `tier1_sensor_action_noise` | `official_demo` | 100.0% (4/4) | 100.0% | 0.0% | 0.0% | 0.0423 ± 0.0017 | 0.0583 ± 0.0093 |
| `nominal-01` | `tier2_domain_rand_push` | `official_demo` | 100.0% (4/4) | 100.0% | 0.0% | 0.0% | 0.0337 ± 0.0054 | 0.0329 ± 0.0195 |
| `nominal-01` | `tier3_extreme_stress` | `official_demo` | 100.0% (4/4) | 100.0% | 0.0% | 0.0% | 0.0343 ± 0.0046 | 0.0289 ± 0.0211 |
| `eval-01` | `tier0_clean` | `official_demo` | 100.0% (4/4) | 100.0% | 0.0% | 0.0% | 0.0408 ± 0.0000 | 0.0644 ± 0.0000 |
| `eval-01` | `tier1_sensor_action_noise` | `official_demo` | 100.0% (4/4) | 100.0% | 0.0% | 0.0% | 0.0401 ± 0.0014 | 0.0635 ± 0.0051 |
| `eval-01` | `tier2_domain_rand_push` | `official_demo` | 100.0% (4/4) | 100.0% | 0.0% | 0.0% | 0.0313 ± 0.0051 | 0.0325 ± 0.0060 |
| `eval-01` | `tier3_extreme_stress` | `official_demo` | 100.0% (4/4) | 100.0% | 0.0% | 0.0% | 0.0329 ± 0.0030 | 0.0346 ± 0.0126 |
