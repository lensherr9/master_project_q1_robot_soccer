# 实验结果同步目录（仅限轻量纯文本）

本目录通过 Git 在 **Mac（研发/画图/写报告）** 与 **机房 3090（跑训练/做验收）** 之间同步实验指标。

## 目录规范

| 子目录名 | 用途 |
| --- | --- |
| `stage0_env_check/` | 首次机房环境、显卡驱动与双任务预检结果 |
| `stage1_pole_baseline/` | S 型绕杆基线训练与 `acceptance` 验收 JSON（由 `scripts/run_stage1_baselines.sh` 自动生成） |
| `stage1_soccer_baseline/` | 足球踢球基线训练指标与验证结果（由 `scripts/run_stage1_baselines.sh` 自动生成） |
| `stage2_<实验名>/` | 第二阶段冲高分改进实验与消融对比结果 |
| `stage3_soccer_continuation/` | 踢球续训 1500→2000 轮（零提升负结果与归因，2026-11-29） |
| `stage3_pole_stress/` | `robust_push` 压测 CUDA 复核 + tier2/3 不可达证据（2026-11-29） |

## 提交红线

- **允许提交**：`.json`、`.jsonl`、`.md`、`.txt`（注意：仓库 `.gitignore` 默认忽略 `*.log`，纯文本日志请用 `.txt` 后缀）。
- **严禁提交**：模型权重（`.pt` / `.pth`）、轨迹数据（`.npz`）、演示视频（`.mp4`）或整个 `logs/` 目录。大文件如需带回 Mac，请用 U 盘拷贝。
