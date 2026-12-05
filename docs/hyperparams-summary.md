# Q1 Robot Soccer 学习率与超参数调整汇总（Stage 1 → Stage 3）

> 本文档整理了 **S 型绕杆（Pole-Weaving）** 与 **足球踢球（Football-Kicking）** 两个任务中，我们相对于官方原版配置所做的全部学习率与超参数调整及对应效果（未列出的其余参数均与官方原版保持一致）。

---

## 一、S 型绕杆（Pole-Weaving）

对比官方原版配置 `courses/pole-weaving/pole_task/config.json`：

| 参数 | 原版 | `anti_drift`（防漂移） | `robust_push`（抗扰增强） | 调整原因与效果 |
| --- | --- | --- | --- | --- |
| `actor_learning_rate` | `1e-5` | **`5e-6`** | **`5e-6`** | 降低 Actor 阶段初始步长，避免后期过拟合 |
| `actor_stage_lr_cosine_floor` | 无（原 25 万步周期内几乎不衰减） | **`0.1`**（500 步内余弦衰减至 `5e-7`） | **`0.1`**（衰减至 `5e-7`） | 留出集 `eval-01` 后期漂移倍率从 **17.49× 压平至 1.15 ± 0.29×** |
| `action_noise` | `0.0` | `0.0` | **`0.03`** | 训练期注入动作噪声，`tier2/tier3` 外推压测达 **40/40（100%）** |
| `collection_episodes` / `retention_collection_episodes` | `4` / `2` | `4` / `2` | **`6` / `3`** | 增大每轮带噪交互采样量 |
| `skip_frozen_warmup_eval` | `false` | **`true`** | **`true`** | 跳过前 2000 步冻结期无效评估，节省约 74 分钟 |
| `eval_workers` | `0`（串行） | **`4`** | **`4`** | 4 核并行评估，评估提速 **3.04×**（数值误差 `< 1e-12`） |
| `stop_on_push`（仅压测/录屏） | `true`（第 138 步截断） | 压测设为 **`false`** | 压测设为 **`false`** | 修复外力推击提前终止评测的 Bug，使 `tier2/tier3` 恢复真实测量 |

- **未改动项**：World Model 与 Critic 学习率均维持原版 `1e-4` 不变；`imagination_horizon` 维持 `32`。
- **配置文件位置**：
  - `courses/pole-weaving/configs/pole_stage2_fast_anchor.json`（同超参基线对照，仅开启 `skip_frozen_warmup_eval` 与 `eval_workers: 4`）
  - `courses/pole-weaving/configs/pole_stage2_anti_drift.json`
  - `courses/pole-weaving/configs/pole_stage2_robust_push.json`

---

## 二、足球踢球（Football-Kicking）

对比官方原版配置 `courses/football-kicking/configs/soccer.json`：

| 参数 | 原版 | Stage 2 `orient_cosine` | Stage 2 `full_improved` | Stage 3 放宽门控探测（150 轮） | 调整原因与效果 |
| --- | --- | --- | --- | --- | --- |
| `orientation_loss_weight` | `1.0` | **`4.0`** | **`4.0`** | `4.0` | 对世界模型基座四元数姿态损失 4× 加权，门控通过率从 **9.2% 提升至 100.0%** |
| `model_lr_cosine_floor` | `1.0`（不衰减） | **`0.2`** | **`0.2`** | `0.2` | 世界模型学习率余弦退火至 0.2×，1500 轮有效策略评估次数提升 **5.2×–5.8×**（66 → 343~381 次） |
| `anchor_weight` → `anchor_weight_final` | 固定 `50.0` | 固定 `50.0` | **`50.0 → 15.0`**（线性衰减） | `50.0 → 15.0` | 后期适度放松对专家教师动作的锚定约束 |
| `smooth_weight` / `progress_weight` | 默认 | 默认 | **`0.08` / `3.3`** | `0.08` / `3.3` | 微调动作平滑与推进奖励权重 |
| `actor_learning_rate` | `1e-7` | `1e-7` | `1e-7` | **`3e-7`** | Stage 3 对照探测放大 3× 更新步长 |
| `max_success_drop` | `0.0`（零容忍） | `0.0` | `0.0` | **`0.05`** | Stage 3 探测允许单局波动，解除 588 轮零接受锁死（138/150 接受），验证 21/22 平台期瓶颈在数据集而非门控 |
| `iterations` | `10000` | `1500` | `1500` | `1500 → 1650` | 统一消融预算（4 组 Stage 2 `best.pt` 均稳定保持 **21/22 = 95.5%**，0 摔倒） |

- **配置文件位置**：
  - `courses/football-kicking/configs/soccer_stage2_orient_cosine.json`
  - `courses/football-kicking/configs/soccer_stage2_full_improved.json`
