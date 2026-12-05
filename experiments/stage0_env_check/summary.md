# Stage 0 环境自检报告（机房端）

- **日期**：2026-11-26 20:55（Asia/Macau）
- **主机**：Ubuntu 24.04.5 LTS / 20 核 / 62 GB RAM / 1.2 TB 可用磁盘
- **GPU**：NVIDIA GeForce RTX 3090 24 GB（驱动 580.173.02，CUDA runtime 13.0）
- **结论**：`Task #0` 全部通过，`training_ready: true`，可以进入 `Task #1`。

## 一、环境版本

| 组件 | 版本 / 路径 |
| --- | --- |
| Python | 3.11.17（`env_q1`） |
| PyTorch | 2.9.0+cu128 |
| MuJoCo | 3.17.0 |
| mujoco-warp | 3.17.0 |
| warp-lang | 1.18.0 |
| numpy | 2.4.6 |
| 系统 CUDA toolkit | **12.8**（`~/cuda/current -> cuda-12.8`，已从默认 13.2 切换以对齐 cu128） |
| 项目安装方式 | `pip install --no-deps -e .`（可编辑安装，`q1_robot_soccer_sources.pth`） |

导入自检全部通过：

```
Python: 3.11.17
PyTorch: 2.9.0+cu128
CUDA available: True
Device: NVIDIA GeForce RTX 3090
mujoco: 3.17.0 | warp: 1.18.0
```

## 二、资产就位情况

`q1_assets.tar` 共 610 个文件，逐条核对**缺失 0 项**：

| 路径 | 状态 |
| --- | --- |
| `courses/pole-weaving/pole_task/assets/checkpoints/warmup-checkpoint_2000.pt` | ✅ 144,647,437 B（与原包一致） |
| `logs/q1-pole-weaving/pole-demo.pt` | ✅ 144,630,417 B（与原包一致） |
| `shared/supermimic/expert/checkpoints/model_17800.pth` | ✅ 57,787,935 B（与原包一致） |
| `shared/supermimic/expert/datasets/q1_bounded_v1/` | ✅ 434 个文件（213 npz + 218 json + 1 jsonl + sensor_cache + yaml） |

## 三、子模块 SuperMimic（需要注意）

`.gitmodules` 里的地址 `PrimebotTech/SuperMimic` 已 301 跳转到 **`QyroTech/SuperMimic`**，仓库体积 943.6 MB，直接 `git submodule update --init` 约需 20 分钟以上。

机房端改用 **blob 过滤 + 稀疏检出**（2 秒、984 KB）：

```bash
git clone --filter=blob:none --no-checkout https://github.com/QyroTech/SuperMimic.git 3rdparty/SuperMimic
cd 3rdparty/SuperMimic && git sparse-checkout init --cone && git sparse-checkout set src configs
git checkout 118338b19dcd14f768d1e7de5a48d04b78987688
cd ../.. && git submodule absorbgitdirs 3rdparty/SuperMimic
```

`git submodule status` 显示 ` 118338b…`（前缀为空格，commit 匹配），`vendor_core_unmodified: true`。
> 备注：该检出只有 `src/` 与 `configs/`，未包含 `tests/`、`tools/`、`scripts/`，项目代码不依赖这些目录。

## 四、双任务预检结果

### 绕杆 `pole_task.training --preflight-only`

- `training_ready`: **true**，`training_blocker`: null
- GPU：RTX 3090 / sm_86 / 空闲 22.8 GB（要求 ≥ 4.0 GB）
- warmup checkpoint sha256：`b27dabb8c1f1698b669f7dcb59b5b08f1655a7a43f85b57b2686f76096a224f5`
- 观测契约：78 值（22 关节 + 22 关节速度 + 3 陀螺 + 3 重力 + 22 上一步动作 + 6 杆位偏移）
- 上下文：149 列，杆位占 143:149
- 完整输出：`pole_preflight.json`

### 踢球 `q1_soccer.train --check`

- `passed`: **true**，`formal_training_started`: false
- `training_episodes`: 152，`successful_training_references`: 152，`validation_episodes`: 22
- `teacher_raw_action_max_error`: 0.0
- `sensor_max_absolute_error`: 5.96e-07，`camera_fk_max_absolute_error`: 1.93e-07
- `vendor_commit`: `118338b19dcd14f768d1e7de5a48d04b78987688`，`vendor_core_unmodified`: true
- 完整输出：`soccer_check.json`

## 五、与 HANDOFF 的偏差（需 Mac 端知悉）

1. **`sudo apt-get install` 无法执行**：本机无 root（容器内 `CapEff=0`、`no_new_privs` 置位），`libglfw3`、`libosmesa6`、`tmux` 装不上。
   - 影响：`--gui` 弹窗演示与录屏在本机**不可用**（无头渲染的 `libEGL` 已存在，训练/评估不受影响）。
   - 挂后台改用 `nohup`/`setsid` 或后台 job，功能等价。
2. **系统 CUDA 已切到 12.8**：原默认 `current -> cuda-13.2`，为避免 warp JIT 用 13.2 编译 torch cu128 扩展，切到 12.8（`~/cuda` 下现有 12.8 / 12.9 / 13.2 三套）。
3. **Git remote**：`origin` = 私有库 `yuhouyinren/special_topic_Q1_private`，`upstream` = 小组库（push 已禁用）。
