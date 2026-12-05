# Stage 3 · `robust_push` 压测补跑（CUDA）与 tier2/3 不可达证据

> ⚠️ **2026-12-02 修正（覆盖下方 2026-11-29 旧结论）**：本文第 1~6 节写于修复前，其中“tier2/tier3 不可达 / 0%”已被 `stop_on_push=False` 修复后的 960 局重测**彻底推翻**；下方旧文保留作为历史记录。最新结论见本节与 `stress_report_fixed.json` / `stress_table_fixed.md` / `[L-017]`。

## 0. 修复后重测（2026-12-02 22:22，960 局）

### 0.1 根因：不是协议不可达，是评测在第一次推击就提前截断

- 旧版 `run_source_episode()` 在第一次 `pushed` 时直接返回 `done=True`（约第 138 步，距终点 ~5.1 m），tier2/tier3 的 0% 是**截断**造成的假阴性，不是模型走不到。
- 修复：`courses/pole-weaving/pole_task/source_runtime.py:258-260`
  `terminated = bool(transition["pushed"]) if stop_on_push else False`；`scripts/pole_stress_eval.py` 与 `scripts/render_videos.py` 均显式传 `stop_on_push=False`。
- 修复后单局可跑满 675 步（nominal）/ 671 步（eval），endpoint ≈ 0.02~0.09 m。

### 0.2 新结果（6 ckpt × 2 case × 4 tier × 20 trials = 960 局，`--device cpu`，seed 20261103）

两 case 合计（x/40）：

| checkpoint | tier0 干净 | tier1 噪声 | tier2 域随机+推 | tier3 极端 |
| --- | ---: | ---: | ---: | ---: |
| `official_demo`（教师） | 40/40 | 40/40 | **39/40（97.5%）** | **37/40（92.5%）** |
| `fast_anchor_seed0` | 40/40 | 37/40（92.5%） | **35/40（87.5%）** | **38/40（95.0%）** |
| `anti_drift_seed0` | 40/40 | 40/40 | **38/40（95.0%）** | **37/40（92.5%）** |
| `anti_drift_seed1` | 40/40 | 38/40（95.0%） | **39/40（97.5%）** | **40/40** |
| `robust_push_seed0`（update 2025, sha 58dd73, **early best**） | 40/40 | 40/40 | **40/40** | **40/40** |
| `robust_push_seed1`（update 2225, 20/20 归档版） | 40/40 | **34/40（85.0%）** | **40/40** | **40/40** |

对照修复前：tier2 = **0%**、tier3 = **0%**，且每局在第 ~138 步被截断。

### 0.3 修正后的结论

1. **旧“tier2/tier3 不可达”是评测协议 bug，不是模型缺陷**：修复后同批权重在最强干扰下仍有 **85~100%** 通过率。
2. **`robust_push` 系列确实是抗扰最强的一组**：seed0 四档全 40/40（但它是 update 2025 的 early best，不等于归档 20/20 的终版）；seed1 在 tier2/tier3 也是 40/40。
3. **baseline 的抗扰被严重低估**：`official_demo` tier2 97.5%、tier3 92.5%，与训练模型差距很小。
4. **最弱项是 tier1 小噪声而非极端干扰**：`robust_push_seed1` 34/40、`fast_anchor` 37/40；与 `[L-016]` “轻噪声反而更致命”一致，值得单独讨论。
5. 本次 960 局用旧版单进程跑了 115 分钟；按 `[L-016]` 基准，`--workers 8` 约 15 分钟（5.76×）。

### 0.4 产物与复现

- 数据：`experiments/stage3_pole_stress/stress_report_fixed.json`（每局明细）、`stress_table_fixed.md`；
- 已同步覆盖 `experiments/stage2_pole_stress/stress_report.json`（旧文件备份为同目录 `*.pre_fix.bak`，不入库），`fig3_pole_stress_bars.svg` 已用新数据重绘；
- 复现：`python scripts/pole_stress_eval.py --workers 8 --trials 20 --checkpoints ...`。

---

## 旧文（2026-11-29，已被上方修正推翻，保留作历史）

> 机房端 2026-11-29 实测归档（i7-14700 + RTX 4090，`aff0435`）。**结论先说：`robust_push` 没有带来抗扰优势，且 tier2/tier3 的 0% 是压测协议问题，不是模型问题。**

## 1. 为什么要重跑

`[L-003]` 里"第二组（`robust_push` seed0/1）待补跑"是当时的待办；本次在 CUDA 上补跑一遍，同时验证与仓库已有 CPU 报告的**跨设备一致性**。

## 2. 结果（20 trials / case）

| checkpoint | case | tier0 干净 | tier1 噪声 | tier2 域随机+推 | tier3 极端 |
| --- | --- | ---: | ---: | ---: | ---: |
| `robust_push_seed0` | nominal-01 | 100% | **100%** | 0% | 0% |
| `robust_push_seed0` | eval-01 | 100% | **100%** | 0% | 0% |
| `robust_push_seed1` | nominal-01 | 100% | **85%（摔倒 15%）** | 0% | 0% |
| `robust_push_seed1` | eval-01 | 100% | **85%（摔倒 15%）** | 0% | 0% |

与仓库已有 6-ckpt 表对照（同一 seed `20261103`、同一 22 局判定）：

| checkpoint | tier1 nominal / eval | 说明 |
| --- | --- | --- |
| `official_demo`（教师） | 100% / 100% | 上限参照 |
| `anti_drift_seed0` | 100% / 100% | 当前最优 |
| **`robust_push_seed0`** | **100% / 100%** | **仅打平，未超越** |
| `anti_drift_seed1` | 95% / 95% | — |
| `fast_anchor`（基线） | 90% / 95% | — |
| **`robust_push_seed1`** | **85% / 85%** | **全部 checkpoint 中最差** |

## 3. 两条硬结论

**（1）`robust_push` 的训练目标没有转化成可测收益**：seed0 只是追平 `anti_drift_seed0` 与教师，seed1 在 tier1 掉到 85% 且出现 15% 摔倒。

**（2）tier2/tier3 的 0% 不是策略问题，是协议不可达**：

| 指标 | tier2 / tier3 实测 |
| --- | --- |
| 通过率 | 0%（含教师 `official_demo` 在内，6/6 checkpoint 全 0） |
| **endpoint 距离** | **5.13 ~ 5.25 m** |
| RMSE | 仅 0.012 ~ 0.018 m |

机器人**严格贴着参考轨迹走**（RMSE 极小），但终点在 5 米开外 → 随机化把起点/参考推到了不可达位置。因此"抗推搡能力"至今**没有被真正测量过**，0% 这个数字没有区分度。

## 4. 跨设备一致性（CPU vs CUDA）

| 项 | 结果 |
| --- | --- |
| `pass_rate` / `fall_rate` | **逐项完全一致** |
| `rmse_mean` / `endpoint_mean` | 差 **0.001 ~ 0.01 m**（同引擎不同设备路径的数值噪声） |

→ 仓库已有的 CPU 版判定结果可信；但连续指标（RMSE/endpoint）**不要跨设备直接比较**。

## 5. 建议

1. `robust_push` 这条线可以收束：不再追加 seed；
2. 真正该做的是**修 tier2/tier3 协议**：把"扰动幅度"与"参考轨迹可达性"解耦，先要求随机化后起点仍可达（用 `official_demo` 做可达性探针），再谈鲁棒性；
3. 修好后 `robust_push_seed0` 才值得重测（它目前 tier1 已打平最优）。

## 6. 复现命令

```bash
python scripts/pole_stress_eval.py \
  --checkpoints \
    robust_push_seed0=logs/q1-pole-weaving-s2-robust_push-seed0/run-20261128-225844/best.pt \
    robust_push_seed1=logs/q1-pole-weaving-s2-robust_push-seed1/run-20261128-220937/best.pt \
  --trials 20 --device cuda:0 \
  --output logs/stress_parts/robust_push.json \
  --markdown logs/stress_parts/robust_push_table.md
```

> ⚠️ 必须显式传 `--markdown`，否则会默认覆盖 `experiments/stage2_pole_stress/stress_table.md`（本次踩过）。

## 7. 文件清单

| 文件 | 说明 |
| --- | --- |
| `stress_summary_cuda.json` | 汇总（已裁掉 320 局逐 trial 明细） |
| `stress_table_cuda.md` | 本次 CUDA 跑出的原始 markdown 表 |
