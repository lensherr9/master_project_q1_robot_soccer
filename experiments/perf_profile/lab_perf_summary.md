# Lab 性能观测快照（WS6-6）

- 采样时间：2026-12-02 20:47:29 +0800
- 机器：WS6-6 · i7-13700（8P+8E / 24 线程）· RTX 4090 24GB · 驱动 580.173.02
- 采样场景：`scripts/pole_stress_eval.py` 修复后 6-ckpt × 4 档压测运行中（`stop_on_push=False`，CUDA）
- 方法：`nvidia-smi` 1s × 30；`/proc/stat` 逐核 1s × 10；`taskset`/`Threads` 只读；纯观测，**未设 `OMP_PROC_BIND`**

## 1. GPU（30 s）

| 指标 | 平均 | 峰值 |
| --- | ---: | ---: |
| GPU 利用率 | 39.3% | 40% |
| 显存控制器利用率 | 0.0% | 0% |
| 显存占用 | 940 MiB | 941 MiB |
| 功耗 | 81.7 W | 83 W |
| SM 时钟 | 2718 MHz | 2730 MHz |

## 2. CPU 逐核（10 s，P=0-15 / E=16-23）

- P-core 均值：7.7%（min 0% / max 56%）
- E-core 均值：0.9%（min 0% / max 2%）
- 全核均值：5.5%
- 最忙核：cpu11=56%、cpu10=40%、cpu8=9%、cpu14=4%、cpu12=4%、cpu4=4%、cpu0=2%、cpu16=2%

## 3. 进程与线程设置

- 进程：`pid=65505`（`pole_stress_eval.py`），`Threads=42`
- CPU 亲和性：pid 65505's current affinity list: 0-23
- `OMP_NUM_THREADS`=<unset>、`MKL_NUM_THREADS`=<unset>、`OPENBLAS_NUM_THREADS`=<unset>
- 说明：未设置 `OMP_PROC_BIND/OMP_PLACES`；压测由单进程完成（无 multiprocessing 采样子进程），逐核轮转属于负载调度而非绑核错误。

## 4. 观察与判断

- 压测阶段 GPU 利用率中低、功耗 <100W：`run_source_episode` 的瓶颈在 **CPU 侧 MuJoCo 逐步仿真（mujoco 3.17，单线程）**，策略前向（22 维小网络）和 CUDA 计算占比很小。
- 逐核负载在 P/E 之间轮转、单核瞬时高但 30 s 均值不高，符合 MuJoCo step + Python 控制循环的串行特征；未观察到单核 100% 卡死（说明没有 `OMP_PROC_BIND=true` 那类继承单核亲和性的问题）。
- 结论：压测/评测想再快，优先**多进程并行不同 trial/checkpoint**（每个进程独立 MuJoCo），而不是调 GPU 或绑核；训练踢球时同理，`workers` 才是有效杠杆。

## 5. 备注（20:56）

- 本快照采样本机 **`--device cuda:0`** 的压测（6-ckpt × 4 档 × 20 trials，`stop_on_push=False`），采完约 3 分钟后按 `[L-011]`（WS6-5 已从 20:24 在 CPU 上跑同一套 960 局，请勿重复）**主动停止**；GPU 39% 即该 CUDA 跑的真实值。
- 对照 WS6-5 的 CPU 压测观测：GPU 1~3%、73W、CPU ~1240%（~12.4 核）——同一结论：**瓶颈是 MuJoCo 单线程物理步进 + 小 batch 策略前向，GPU 结构性喂不饱；`--device` 只决定网络前向在哪跑，换 cuda 不会显著加速压测**。
- 真正有效的加速是**多进程并行独立 MuJoCo 实例**（不同 trial/checkpoint 分进程），而不是绑核或调 GPU。


## 6. `pole_stress_eval.py --workers` A/B/C 实测（WS6-6，2026-12-02 22:05）

- 机器：WS6-6（i7-13700，8P+8E / 24T），`--device cpu`，`pole-demo.pt`（profile_v1），`--trials 4`，2 case（nominal-01/eval-01）× 4 tier = 32 局；输出 `/tmp/bench_w1.json`、`/tmp/bench_w4.json`、`/tmp/bench_w8.json`。
- 命令：`--workers 1/4/8`，`--threads-per-worker` 保持 auto（workers>1 自动 1 线程，未设 `OMP_PROC_BIND`）。

| 配置 | 墙钟 | 加速比 | 通过 | 说明 |
| --- | ---: | ---: | ---: | --- |
| `--workers 1` | 209.14 s | 1.00× | 32/32 | 原版单进程多线程池 |
| `--workers 4` | 58.27 s | **3.59×** | 32/32 | 并行效率 ~90% |
| `--workers 8` | 36.30 s | **5.76×** | 32/32 | 并行效率 ~72%（起停+尾部收尾摊薄） |

- 数值一致性：三份 JSON 的 `pass_rate`、`rmse_mean`、`endpoint_mean`、`steps_mean` 在全部 8 个 (case, tier) 分片上**最大绝对误差 = 0.0**（远小于 1e-12），完全可复现。
- 进度体验：逐片打印 `[stress k/8] label | case | tier | pass=… | elapsed=… | ETA=…`，比旧版全程静默好很多；单局约 5.2 s（w1）/ 约 1.8 s 等效（w8 总时长摊薄）。
- 建议：960 局生产压测用 `--workers 8`（约 6×，83 分钟 → 约 15 分钟）；若追求更高并行效率用 4。本次基准在 WS6-6 本地跑，未干扰 WS6-5 的 960 局。 原始 JSON/MD 已归档到 `experiments/perf_profile/stress_workers_bench/`（bench_w1/w4/w8）。
