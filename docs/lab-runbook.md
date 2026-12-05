# 机房运行手册（2026-11-26 实测版）

> 本文是**机房端（Ubuntu + RTX 3090）实战记录**，补充 `LAB_QUICKSTART.md`（面向小白）与 `HANDOFF.md`（跨设备交接）中没覆盖的内容。
> 所有数字均为 2026-11-26 当晚在这台机器上实测，不是估算。

---

## 1. 环境事实清单

| 项 | 实测值 |
| --- | --- |
| 系统 | Ubuntu 24.04.5 LTS / 20 核 / 62 GB RAM / 1.2 TB 可用 |
| GPU | RTX 3090 24 GB，驱动 **580.173.02**，CUDA runtime 13.0 |
| 权限 | **无 root**：容器内 `CapEff=0` + `no_new_privs`，`sudo` 一律失败 |
| Python 环境 | `env_q1` = Python 3.11.17 + torch 2.9.0+cu128 + mujoco 3.17.0 + mujoco-warp 3.17.0 + warp-lang 1.18.0 + numpy 2.4.6 |
| 系统 CUDA toolkit | `~/cuda/current -> cuda-12.8`（原有 12.8 / 12.9 / 13.2 三套，见第 2 节） |

### 建环境要多久

- `conda env create -f environment.yml`：**约 20 分钟**，其中绝大部分是下载 `torch==2.9.0+cu128` 及其 10 个 NVIDIA 运行库（cuDNN/cuBLAS/cuSPARSE/cuSPARSELt…），合计约 **3.5 GB**，实测速率 **3.4 MB/s**。
- 原因：`+cu128` 这类带本地版本号的轮子**只有 `download.pytorch.org` 有**，清华 tuna 镜像没有，所以走不了国内加速。
- 装完记得 `python -m pip install --no-deps -e .`，否则 `import pole_task` 找不到包。

---

## 2. CUDA toolkit 切换（`change_CUDA_version.sh`）

脚本位置：项目上级目录 `change_CUDA_version.sh`。它**只切 toolkit 软链**，不动驱动。

```bash
bash change_CUDA_version.sh        # 交互菜单
printf '1\n' | bash change_CUDA_version.sh   # 非交互：1=12.8, 2=12.9, 3=13.2
```

**为什么默认要切到 12.8**：torch cu128 的 wheel 自带 12.8 运行时，但 `warp-lang` / `mujoco-warp` 会在运行时用系统 `nvcc` **即时编译** CUDA kernel。原默认是 13.2，用 13.2 编 torch cu128 的扩展容易踩版本/ABI 坑。

---

## 3. 子模块 SuperMimic（重要，会踩坑）

**`.gitmodules` 里的地址已失效**：`PrimebotTech/SuperMimic` 已 301 跳转到 **`QyroTech/SuperMimic`**，仓库体积 **943.6 MB**，直接 `git submodule update --init --recursive` 在本机网速下要 20 分钟以上（实测 5 分钟只下了 235 MB）。

**正确做法（2 秒，984 KB）**：

```bash
git clone --filter=blob:none --no-checkout https://github.com/QyroTech/SuperMimic.git 3rdparty/SuperMimic
cd 3rdparty/SuperMimic
git sparse-checkout init --cone
git sparse-checkout set src configs
git checkout 118338b19dcd14f768d1e7de5a48d04b78987688   # 与 .gitmodules 锁定的 commit 一致
cd ../..
git submodule absorbgitdirs 3rdparty/SuperMimic
git submodule status   # 开头应是空格（匹配），不是 -
```

> 稀疏检出只含 `src/` 与 `configs/`，不含 `tests/`、`tools/`、`scripts/`。项目代码不依赖这些目录。
> **待办**：Mac 端应把 `.gitmodules` 的 URL 改成 `QyroTech/SuperMimic`。

为什么必须初始化：`pole_task/__init__.py` 和 `q1_soccer/__init__.py` 一上来就检查 `3rdparty/SuperMimic/src/supermimic/algorithm.py`，缺失直接 `ImportError`。

---

## 4. 资产包内容（`q1_assets.tar`，610 个文件）

| 路径 | 大小（字节） |
| --- | --- |
| `courses/pole-weaving/pole_task/assets/checkpoints/warmup-checkpoint_2000.pt` | 144,647,437 |
| `logs/q1-pole-weaving/pole-demo.pt` | 144,630,417 |
| `shared/supermimic/expert/checkpoints/model_17800.pth` | 57,787,935 |
| `shared/supermimic/expert/datasets/q1_bounded_v1/` | 434 个文件（213 npz + 218 json + 1 jsonl + sensor_cache + yaml） |

解压命令（注意 macOS 打包会带 `LIBARCHIVE.xattr` 警告，可忽略）：

```bash
tar --warning=no-unknown-keyword --no-same-owner -xf q1_assets.tar -C .
```

---

## 5. 耗时模型（最有用的一节）

### 绕杆（pole-weaving）

```
总时长 = update 数 × 1.06 秒  +  评估次数 × 56 秒
```

- 训练本体：**1.06 秒/update**（10 × model batch + critic 5×4 minibatch + imagination horizon 32）
- 评估：`evaluation_interval: 25`，每次评估跑 5 个 case（nominal-01 / eval-01 / straight / left_turn / right_turn），**CPU 单线程 56 秒**
- 2500 update（2000 warmup + 500 actor）→ **约 2.3 小时**，其中 **约 68% 花在评估上**

**提速手段（按性价比排序）**：

| 手段 | 省时 | 风险 |
| --- | --- | --- |
| `evaluation_interval: 25 → 100` | **~70 分钟** | 低（只影响 best.pt 选取粒度，不影响最终 `acceptance.py`） |
| 评估 fork 多进程（4 进程） | 25.3s → 8.6s（**2.95x**） | 中：集成进训练进程会**死锁**，见第 8 节 |
| retention 3 条降频 | ~30 分钟 | 低 |

### 踢球（football-kicking）

- 1500 轮 ≈ **36 分钟**（21:10 → 21:46）
- `evaluate_every: 1` 但只有 `ready && trust_passed` 时才真跑 22 回合评估，所以大部分轮次很快（约 0.5~0.8 秒/轮）

---

## 6. 资源画像：为什么 GPU/CPU 都没跑满

实测（绕杆训练中）：

```
GPU:  36~45% util，1.5 GB / 24 GB，140~170 W
CPU:  1 个线程 R + 37 个线程 S（PyTorch/OpenMP 线程池空转）
      单核 82%，其余核碎片化 15~27%；总计约 1.4~2.2 核 / 20 核
```

**根因：工作链条是串行的**（物理步进 → 网络推理 → 物理步进），且：

1. 绕杆的物理仿真跑在 **CPU MuJoCo** 上（`source_environment.py:126` 用 `mujoco.MjModel/MjData`），不是 GPU。足球那边支持 `mujoco_warp`（`shared/q1-mujoco/envs/q1.py:93`），绕杆没有。
2. 网络是 512×512×512 MLP + batch 512，单次前向在 3090 上只有几毫秒，**kernel 启动开销 > 计算本身**，GPU 利用率天然低。
3. 每 25 update 停下来做 56 秒 CPU 评估，期间 GPU 完全空闲。
4. 负载在不同核之间跳，是 Linux CFS 的负载均衡（20 个空核时更爱迁移），代价是缓存/TLB 失效。

**结论**：40% GPU 利用率不是故障，是这类负载的常态。**判断训练快慢要看「秒/update」，不是 GPU 利用率。** 想提高吞吐，正确做法不是压满 GPU，而是**多进程并行跑多个实验**（20 核可以同时跑 4~8 个训练），这正是第 2 阶段消融实验的用法。

---

## 7. 命令速查

```bash
# 进度看板（每 10 秒刷新，显示绕杆/踢球/GPU/负载）
watch -n 10 bash /home/ubuntu-user/robot_soccer/progress.sh

# 双任务预检
python -m pole_task.training --preflight-only --config courses/pole-weaving/pole_task/config.json
python -m q1_soccer.train --config courses/football-kicking/configs/soccer_lab_baseline.json --check

# 绕杆：1 步冒烟 / 正式 / 续跑
python -m pole_task.training --config courses/pole-weaving/pole_task/config.json --max-updates 1
python -m pole_task.training --config courses/pole-weaving/pole_task/config.json
python -m pole_task.training --config courses/pole-weaving/pole_task/config.json \
  --resume-checkpoint logs/q1-pole-weaving/run-<时间戳>/latest.pt

# 绕杆：评估 / 验收 / 回放
python -m pole_task.evaluate   --checkpoint <ckpt> --device cpu
python -m pole_task.acceptance --checkpoint <ckpt> --device cpu
python -m pole_task.play       --checkpoint <ckpt> --case nominal-01 --device cpu

# 踢球：训练 / 续跑（配置里 iterations 封顶 1500）
python -m q1_soccer.train --config courses/football-kicking/configs/soccer_lab_baseline.json

# 一键跑双基线（--pole-only / --soccer-only 可拆分）
bash scripts/run_stage1_baselines.sh
```

**注意**：没有 `tmux`。挂后台用
`nohup bash scripts/run_stage1_baselines.sh > logs/nohup.txt 2>&1 &`
（或 DSH 的后台 job）。

---

## 8. 已知坑

| 坑 | 现象 | 处理 |
| --- | --- | --- |
| 无 root | `sudo: The "no new privileges" flag is set` | 装不了 `libglfw3`/`libosmesa6`/`tmux`；可用 `conda install -c conda-forge tmux` 在用户空间补 |
| DSH 沙箱拦设备 | `nvidia-smi: Failed to initialize NVML`，`torch.cuda.is_available()=False` | 是文件沙箱拦了 `/dev/nvidia*` 的写打开，**不是显卡坏**；用 `danger-full-access` 即正常 |
| fork 进程池死锁 | 评估进程挂住无输出（独立脚本跑正常，集成到 `pole_task.evaluate` 后卡死） | 补丁留在分支 `q1-eval-parallel`，**未合并**；短期改用 `evaluation_interval` |
| `.gitignore` 忽略 `*.log` | 归档日志进不了 git | 归档统一用 `.txt` / `.jsonl` |
| `--gui` 不可用 | 无显示器 + 无 glfw | 无头渲染的 `libEGL` 在，可以出图/出 mp4（仓库自带 `utils/episode_video.py`） |

---

## 9. 公用机安全（token 处理）

- Token 类型：**fine-grained、7 天过期、只授权个人实验仓库、Contents: Read and write**。
- **绝不** `git config credential.helper store`（会把明文 token 写进 `~/.git-credentials`）。
- 本机采用：`git config --local credential.helper 'cache --timeout=14400'` —— 只存**内存**，4 小时自动过期。
- 收工脚本 `finish_today.sh`：

```bash
bash /home/ubuntu-user/robot_soccer/finish_today.sh            # 只清 token
bash /home/ubuntu-user/robot_soccer/finish_today.sh --shutdown # 清 token + 关 DSH
```

它会：`git credential-cache exit` 清内存 → 删缓存 socket → 移除仓库 `credential.helper` → 删可能的凭据文件 → 扫 `~/.bash_history` 是否有 `github_pat` → 报告未推送提交 → （可选）kill DSH 进程。

- 审计结论（22:00 实测）：`~/.bash_history` 中 `github_pat` 命中 **0** 次；`~/.git-credentials` 不存在；`.git/config` 无内嵌 token。

---

## 10. 截至 2026-11-26 22:20 的结果

| 任务 | 状态 | 关键数字 |
| --- | --- | --- |
| Task #0 环境 | ✅ 完成 | 绕杆 `training_ready: true`，踢球 `passed: true`（152 训练 + 22 验证回合） |
| 踢球基线 | ✅ 完成（1500 轮 / 36 分钟） | `accepted_policy_updates = 10`；22 回合：成功 **95.5%(21/22)**、进球 95.5%、摔倒 0%、超时 4.5%，**未达 100% 验收线** |
| 绕杆基线 | ⏳ 进行中 | 预计 23:18 完成（2000 + 500） |

**踢球观察**：真正卡住的不是单一门控——`base_orientation_rmse`(≤0.12) 达标率 5.1%，比 `world_rmse`(≤0.15) 的 19.7% 更低；六项门控**同时**达标仅 5/411 (1.2%)。官方 baseline 837 轮就有 27 次 accepted，本机 1500 轮才 10 次。**门控未做任何修改**，与官方保持一致。

**下一步**：
1. 踢球用 `--resume` 从 `logs/q1-robot-supermimic-20261126-211035/last.pt` 续跑，补最后 1 个超时回合。
2. 第 2 阶段消融实验时，用**多进程并发**跑多组配置（这台机器 20 核长期闲置）。
3. 绕杆重跑时把 `evaluation_interval` 调到 100，省约 1 小时。

---

## 11. 换机环境重建（2026-11-29，WS7-1 / 4090 实测）

上一台机打的 `q1_env_q1.tar.gz` 在本机**不可用**：文件大小恰好 `2³²−1 = 4,294,967,295` 字节，是被 **FAT32 U 盘 4 GiB 上限**截断的，`gzip -t` 报 `unexpected end of file`，只能解压到 `site-packages/triton/...`，缺 `warp` 与全部本地包（`q1_soccer`/`envs`/`utils`/`expert`）。

**可用的重建路径**（实测 1 小时，主要是下载）：

```bash
conda env create -f environment.yml -y          # python 3.11.17 + pip
source ~/anaconda3/etc/profile.d/conda.sh
conda activate env_q1
python -m pip install -U -r requirements.txt \
  -i https://mirrors.aliyun.com/pypi/simple/ \
  --find-links https://mirrors.aliyun.com/pytorch-wheels/cu128/ \
  --retries 8 --timeout 60
python -m pip install --no-deps -e .
```

- **必须换镜像**：官方 PyPI 在本机被限速到 ~0.5 MB/s（4.5 GB 要两小时），阿里云镜像实测 **7 MB/s**（约 10 分钟）；torch `+cu128` 从 `--find-links` 走镜像同样加速。
- 验收：`torch 2.9.0+cu128` / `mujoco 3.17.0` / `mujoco-warp 3.17.0` / `warp-lang 1.18.0`，`torch.cuda.is_available()=True`，fp16 4096² matmul ≈ 29 TFLOP/s。
- **环境放在命名环境** `~/anaconda3/envs/env_q1`（本机可 `conda activate env_q1`，无需 `scripts/activate_env.sh`——该脚本在 Stage 2 分支里已不存在）。
- **NVIDIA 沙箱坑**：受限沙箱下 `nvidia-smi` 会报 `Failed to initialize NVML: Unknown Error (999)`，但 `nvidia_gpu_exporter` 仍能读到指标——说明卡是好的，**需要 full-access 模式**才能正常使用 CUDA。
- **U 盘教训**：>4 GiB 的包一律用 exFAT/NTFS，或 `split -b 3000m` 分卷 + `sha256sum` 校验。

## 12. 续训与 checkpoint 兼容性（2026-11-29 实测）

**踢球（soccer）续训前置条件**——缺一条就启动失败：

1. 输出目录必须 `logs/q1-robot-supermimic-<YYYYMMDD-HHMMSS>`（`TrainConfig.load` 强校验）；
2. checkpoint 的 `config` 里存**旧机绝对路径**，需 rebase `dataset`/`checkpoint`/`output` 三个键；
3. `saved["online_archives"]` 指向的 `logs/<run>/online/` 必须存在，否则 `FileNotFoundError`；权重包没带 `online/` 就把它置空；
4. `saved["config"]["seed"]/["horizon"]` 必须与新配置一致（默认 0 / 8）。

**绕杆（pole）续训现状：两条通道都不通**

- `best.pt` 格式为 `supermimic_pole_weaving_profile_v1`，而 `--resume-checkpoint` 要求 `q1_pole_weaving_project_v9`；
- `--warm-start-checkpoint` 要求 `0 < update < total_updates`，而现有权重已是 2500/2500；
- 结论：绕杆续训必须先改 recipe（例如 actor 阶段 500 → 1000）或产出 v9 格式权重。

**性能实测（踢球，4090）**

| 配置 | 单轮耗时 |
| --- | ---: |
| 8 worker + P-core 绑核 + OMP=4 | **13.3 s** |
| 20 worker + 全 28 核 + OMP=1 | 18 s（更慢，核间争用） |
| `evaluate_every=5` | **不可用**：代码要求"每次候选更新后都必须评估" |
| 空进程池 spawn 开销 | 0.85 s（不是瓶颈） |

- 瓶颈是**每轮 22 局 CPU MuJoCo 评估**（约 11 s），GPU 仅 2~3 s；`nvidia-smi` 平均利用率 1~2% 属正常，训练更新瞬间可冲到 40%。
- **接受准则**（`q1_soccer/train.py`）：`max_success_drop` 默认 **0.0**，验证集 22 局（一局 = 4.5%）→ 候选只要掉一局就回滚；这是"训练再久也不涨分"的直接原因。
