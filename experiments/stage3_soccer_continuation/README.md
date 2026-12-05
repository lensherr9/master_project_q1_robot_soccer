# Stage 3 · 踢球续训（1500 → 2000 轮）：零提升与归因

> 机房端 2026-11-29 实测归档（i7-14700 + RTX 4090，`aff0435`）。

## 1. 实验设置

| 项 | 值 |
| --- | --- |
| 起点 | Stage 2 `full_improved` seed0 的 `last.pt`（第 **1500** 轮） |
| 终点 | 第 **2000** 轮（+500） |
| 配置 | `courses/football-kicking/configs/soccer_stage2_full_improved.json` 原样，仅 `iterations: 1500 → 2000`、`reset_actor_optimizer_on_resume: false` |
| 关键超参 | `actor_learning_rate=1e-7`、`trust_action_rms=0.01`、`max_success_drop=0.0`、`evaluate_every=1`、22 局验证集 |
| 硬件 | RTX 4090，8 rollout worker，P-core 绑核，~13.3 秒/轮 |
| 耗时 | 1 小时 50 分 |

## 2. 结果：没有提升

| 指标 | 值 |
| --- | --- |
| 完成轮数 | 2000 / 2000 |
| 评估次数 | 474 |
| 末轮验证成功率 | **90.9%（20/22）** |
| 最高验证成功率 | **90.9%**（第 1501 轮，此后从未超越） |
| 被接受的策略更新 | **12 次**（与续训起点完全相同） |
| 连续被拒 | **588 次** |
| 成功率分布 | 90.9% × 448 次，86.4%（19/22）× 26 次 |

对照组：Stage 2 归档的 `logs/q1-robot-supermimic-20261128-170848/best.pt`（第 1386 轮）在 `baseline.json` 中为 **95.5%（21/22，0 摔倒）**。本次续训段**没有复现、也没有超越**该成绩。

## 3. 归因（代码层确认）

`shared/supermimic/q1_soccer/train.py` 的接受条件：

```python
accepted = (
    evaluation["verified_success_rate"] >= baseline["verified_success_rate"] - cfg.max_success_drop
    and evaluation["fall_rate"] <= baseline["fall_rate"] + cfg.max_fall_increase
)
```

- `max_success_drop` 默认 **0.0**，即"一局都不许丢"；
- 验证集只有 **22 局**，一局 = **4.5%**；
- `actor_lr=1e-7` + `trust_action_rms=0.01` 使每轮改动极小，候选评估结果在 20/22 与 19/22 之间抖动；
- 只要抖到 19/22 就判退步、整份 actor 权重回滚 → 588 次连续回滚，`accepted_policy_updates` 停在 12。

**结论**：平台期的主要约束不是"训练轮数不足"，而是 **零容差接受准则 + 小样本评估噪声**；单纯延长训练没有意义。若要突破，应先放宽 `max_success_drop`（或扩大验证集降低噪声），再考虑放大 `actor_lr` / `trust_action_rms`。

## 4. 复现要点（踩过的坑）

1. **输出目录必须**命名为 `logs/q1-robot-supermimic-<YYYYMMDD-HHMMSS>`，否则 `TrainConfig.load` 直接拒绝；
2. **checkpoint 内的 `config` 存的是绝对路径**（旧机 `Robot_soccer_pj/...`），续训前必须 rebase 到本机路径，否则 `Resume configuration differs: dataset`；
3. `online_archives` 指向的 `logs/<run>/online/` 若未随权重拷出，需要清空该字段（专家数据集不受影响）；
4. 命令：
   ```bash
   python scripts/run_pcore.py --slot 0 --total-slots 1 --threads 4 --include-smt -- \
     python -m q1_soccer.train \
       --config stage3/soccer_s3_continue.json \
       --resume <re-based-last.pt>
   ```

## 5. 文件清单

| 文件 | 说明 |
| --- | --- |
| `metrics.jsonl` | 500 轮逐轮指标 + 474 次 22 局评估明细 |
| `baseline.json` | 起点策略在 22 局验证集上的基线（20/22） |
| `status.json` | 完成状态 |
| `config.json` | 本次运行实际配置（含本机绝对路径） |
| `hardware.json` | 设备与显存快照 |
| `data_policy.json` | 数据策略标识 |

> 权重（`.pt`）按仓库红线未入库，留在机房 `logs/q1-robot-supermimic-20261129-181216/`。
