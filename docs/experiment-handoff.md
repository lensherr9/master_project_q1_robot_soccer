# 实验事实与素材交接说明（Stage 0 → Stage 3）

> 本文档仅列出我们实际完成的实验事实、核心数据、代码改动与配套图表/视频索引，供负责结题报告与 PPT 的组员直接取用。
> 学习率与超参数前后对照表见：[docs/hyperparams-summary.md](hyperparams-summary.md)。

---

## 一、我们做了什么（按阶段）

### Stage 0：环境与资产自检
- 机房无 root 容器环境对齐：`env_q1`（Python 3.11 + PyTorch 2.9+cu128 + MuJoCo 3.17 + Warp 1.18），CUDA 对齐 12.8；`3rdparty/SuperMimic` 改用稀疏检出（`.gitmodules` 已更新地址）；无 `--gui` 条件下用无头 `libEGL` 渲染 `.mp4`。
- 预检凭证：`experiments/stage0_env_check/`（绕杆 `training_ready: true`，踢球 `--check` 通过）。

### Stage 1：双任务官方基线复现与瓶颈诊断
- **S 型绕杆（`experiments/stage1_pole_baseline/`）**：官方 `acceptance` **20/20 全通过**（`nominal-01` RMSE 0.0232 m、`eval-01` 0.0264 m、0 撞杆 0 摔倒）。发现问题：Update 2025 → 2500 后期严重过拟合漂移，`eval-01` 恶化 **17.49×**（0.0264 m → 0.4619 m）；且冻结期前 2000 步重复评估浪费约 74 分钟。
- **足球踢球（`experiments/stage1_soccer_baseline/`）**：1500 轮达到 **95.5%（21/22 进门，0% 摔倒，1 超时）**。发现问题：后 1000 轮世界模型姿态门控 `base_orientation_rmse <= 0.12` 通过率仅 **9.2%（92/1000）**，导致 90.8% 迭代被拦截空转，1500 轮仅触发 66 次有效策略评估。

### Stage 2：针对性改进与双种子消融（共 9 组实验）
- **绕杆改进（5 组，100/100 官方验收全过，`experiments/stage2_pole/`）**：
  - `anti_drift`（2 seeds）：新增面向 500 步 Actor 阶段的余弦学习率衰减（`actor_stage_lr_cosine_floor: 0.1`，`5e-6 → 5e-7`）。留出集 `eval-01` 漂移倍率从 **17.49× 压平至 1.15 ± 0.29×**（0.0258 m → 0.0290 m），40/40 验收全过。
  - `robust_push`（2 seeds）：在 `anti_drift` 基础上叠加训练期 `action_noise: 0.03` 并提高每轮采集量，40/40 验收全过。
  - 工程提速：跳过冻结期无效评估 + 新增 4 核并行评估（`pole_task/parallel_eval.py`，提速 **3.04×**，数值误差 `< 1e-12`）。
- **踢球改进（4 组，2 方案 × 2 seeds，`experiments/stage2_soccer/`）**：
  - `orient_cosine` & `full_improved`：在 `shared/supermimic/q1_soccer/algorithm.py` 中对世界模型基座四元数姿态损失加权 **4×**（`orientation_loss_weight: 4.0`）+ 世界模型余弦学习率退火（`model_lr_cosine_floor: 0.2`），`full_improved` 额外叠加教师锚定衰减（`50 → 15`）。
  - 结果：`base_orientation_rmse <= 0.12` 门控通过率从 **9.2% 提升至 100.0% ± 0.0%**，1500 轮有效策略评估次数从 **66 次提升至 343~381 次（5.2×–5.8×）**，4 组 `best.pt` 均稳定保持 **95.5%（21/22，0% 摔倒）**。

### Stage 3：机理排错、压测修复与性能剖析
- **踢球 21/22 平台期归因与探测（`experiments/stage3_soccer_continuation/` & `experiments/stage3_soccer_probe/`）**：
  - 原版超参续训 1500 → 2000 轮连续 588 轮 0 接受（零容忍门控 `max_success_drop=0.0` + `actor_lr=1e-7`）。
  - 150 轮放宽门控对照探测（`max_success_drop=0.05` + `actor_lr=3e-7`）：成功解除锁死（**138/150 接受，连续被拒 = 0**），但 `22/22` 出现 **0 次**（最高仍 21/22，末轮 20/22），证实 21/22 平台期瓶颈在离线数据集/难例本身，而非门控或学习率。
- **绕杆 4 档抗扰压测 Bug 修复与 960 局重测（`experiments/stage3_pole_stress/` & `experiments/stage2_pole_stress/`）**：
  - 初次压测 `tier2/tier3` 全员 0% 系 `pole_task/source_runtime.py` 将外力推击 `transition["pushed"]` 当作 `done=True` 在约第 138 步提前截断所致；新增向后兼容参数 `stop_on_push=False` 修复评测逻辑。
  - 修复后 960 局（6 模型 × 2 路线 × 4 档 × 20 trials）实测：`tier2/tier3` 通过率从 **0% → 85~100%**；**`robust_push` 双种子在 `tier2` 和 `tier3` 全部达到 40/40（100%，0 摔倒 0 撞杆）**，全面优于 `fast_anchor` 基线（35/40、38/40）和 `official_demo`（39/40、37/40）。注：`robust_push_seed0` 实测权重为 `update=2025`（early best），`robust_push_seed1` 为最终 20/20 best。
- **系统性能剖析与 5.76× 并行压测优化（`experiments/perf_profile/`）**：
  - 实测确认 GPU 利用率偏低源于 MuJoCo CPU 单线程物理步进的结构性瓶颈；为 `scripts/pole_stress_eval.py` 新增 `--workers` `spawn` 多进程分片 + worker 内单线程锁（`OMP/MKL/OPENBLAS=1`、`torch.set_num_threads(1)`），实测 4 核 **3.59×**、8 核 **5.76×**，数值误差精确为 **0.0**。

---

## 二、图表与汇总表索引（均在仓库内）

- 汇总数据表：`experiments/figures/summary_tables.md`
- 图 1（踢球世界模型姿态门控与有效评估通量对比）：`experiments/figures/fig1_soccer_orientation_and_updates.svg`
- 图 2（绕杆后期漂移对比）：`experiments/figures/fig2_pole_actor_drift_comparison.svg`
- 图 3（绕杆 4 档抗扰压测柱状图，已更新为修复后 960 局真实数据）：`experiments/figures/fig3_pole_stress_bars.svg`
- 绕杆 960 局完整压测明细表：`experiments/stage3_pole_stress/stress_table_fixed.md`

---

## 三、配套演示视频与代表权重包（不入 Git，随 Release / 网盘分发）

完整交付包 `final_deliverables_for_usb.tar.gz`（**643 MB**，SHA256: `f25e6817df27c92216e7a9a4fc57121d12dcf53f55f4a1e55238702ea37c9525`）包含 4 个代表 `best.pt`、4 份验收 JSON、校验清单以及以下 **4 段 720p@50fps 演示视频**：

| 视频文件 | 对应模型 | 演示场景 |
| --- | --- | --- |
| `pole_official_demo.mp4`（7.2 MB，676 帧） | `pole-demo.pt`（官方基准） | 绕杆官方演示对照 |
| `pole_anti_drift_eval01.mp4`（7.4 MB，672 帧） | `anti_drift_seed0` `best.pt` | 绕杆留出路线 `eval-01`（防漂移改进效果） |
| `pole_robust_push_disturbed.mp4`（7.2 MB，676 帧） | `robust_push_seed1` `best.pt` | 域随机化 + 传感/动作噪声 + 外力推击下完整恢复并跑完（`stop_on_push=False`） |
| `soccer_full_improved_goal.mp4`（4.2 MB，324 帧） | `full_improved_seed0` `best.pt` | 踢球 2 个完整进门回合 |
