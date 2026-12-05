#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Stage 1 一键挂机脚本：自动跑完「S 型绕杆」+「足球踢球」基线训练、验收与纯文本归档
#
# 用法（建议在 tmux 窗口内运行）：
#   conda activate env_q1
#   bash scripts/run_stage1_baselines.sh               # 默认顺序跑完两个任务
#   bash scripts/run_stage1_baselines.sh --pole-only   # 只跑 S 型绕杆
#   bash scripts/run_stage1_baselines.sh --soccer-only # 只跑 足球踢球
# ==============================================================================

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

MODE="${1:---all}"
if [[ "$MODE" != "--all" && "$MODE" != "--pole-only" && "$MODE" != "--soccer-only" ]]; then
  echo "未知参数: $MODE"
  echo "用法: bash scripts/run_stage1_baselines.sh [--all | --pole-only | --soccer-only]"
  exit 1
fi

echo "=== [0] 检查 Python 环境与 GPU 状态 ==="
python -c "
import sys, torch, mujoco, pole_task, q1_soccer
if not torch.cuda.is_available():
    sys.exit('ERROR: CUDA 不可用！请先确认已执行 conda activate env_q1 且显卡驱动正常。')
print('环境检查通过 | GPU:', torch.cuda.get_device_name(0))
"

mkdir -p logs experiments

# ------------------------------------------------------------------------------
# 任务 A：S 型绕杆 (pole-weaving) Baseline + 官方验收
# ------------------------------------------------------------------------------
if [[ "$MODE" == "--all" || "$MODE" == "--pole-only" ]]; then
  echo ""
  echo "=================================================================="
  echo "🚀 [1/2] 开始 S 型绕杆 (pole-weaving) 预检与正式训练 (2000 + 500 步)"
  echo "=================================================================="
  python -m pole_task.training --preflight-only --config courses/pole-weaving/pole_task/config.json
  python -m pole_task.training --config courses/pole-weaving/pole_task/config.json \
    2>&1 | tee logs/pole_stage1_console.txt

  POLE_RUN_DIR="$(ls -dt logs/q1-pole-weaving/run-* | head -n 1)"
  if [[ -f "$POLE_RUN_DIR/best.pt" ]]; then
    POLE_CKPT="$POLE_RUN_DIR/best.pt"
  else
    POLE_CKPT="$POLE_RUN_DIR/latest.pt"
  fi
  echo "选用绕杆权重进行评估与验收: $POLE_CKPT"

  python -m pole_task.evaluate \
    --checkpoint "$POLE_CKPT" \
    --device cpu \
    --output "$POLE_RUN_DIR/evaluation_report.json" || true

  python -m pole_task.acceptance \
    --checkpoint "$POLE_CKPT" \
    --device cpu \
    --output "$POLE_RUN_DIR/acceptance_report.json" || true

  POLE_EXP_DIR="experiments/stage1_pole_baseline"
  mkdir -p "$POLE_EXP_DIR"
  echo "$POLE_RUN_DIR" > "$POLE_EXP_DIR/run_dir.txt"
  for f in identity.json stop_reason.json config.json metrics.jsonl evaluation_report.json acceptance_report.json; do
    if [[ -f "$POLE_RUN_DIR/$f" ]]; then
      cp "$POLE_RUN_DIR/$f" "$POLE_EXP_DIR/$f"
    fi
  done
  echo "✅ S 型绕杆基线结果已归档至: $POLE_EXP_DIR/"
fi

# ------------------------------------------------------------------------------
# 任务 B：足球踢球 (football-kicking) Baseline (1500 轮，免 WandB 登录)
# ------------------------------------------------------------------------------
if [[ "$MODE" == "--all" || "$MODE" == "--soccer-only" ]]; then
  echo ""
  echo "=================================================================="
  echo "⚽ [2/2] 开始 足球踢球 (football-kicking) 预检与正式训练 (1500 轮)"
  echo "=================================================================="
  SOCCER_CFG="courses/football-kicking/configs/soccer_lab_baseline.json"
  python -m q1_soccer.train --config "$SOCCER_CFG" --check
  python -m q1_soccer.train --config "$SOCCER_CFG" \
    2>&1 | tee logs/soccer_stage1_console.txt

  SOCCER_RUN_DIR="$(readlink -f logs/latest)"
  SOCCER_EXP_DIR="experiments/stage1_soccer_baseline"
  mkdir -p "$SOCCER_EXP_DIR"
  echo "$SOCCER_RUN_DIR" > "$SOCCER_EXP_DIR/run_dir.txt"
  for f in baseline.json config.json data_policy.json hardware.json status.json metrics.jsonl; do
    if [[ -f "$SOCCER_RUN_DIR/$f" ]]; then
      cp "$SOCCER_RUN_DIR/$f" "$SOCCER_EXP_DIR/$f"
    fi
  done
  echo "✅ 足球踢球基线结果已归档至: $SOCCER_EXP_DIR/"
fi

echo ""
echo "=================================================================="
echo "🎉 Stage 1 基线任务全部执行完毕！"
echo "纯文本实验报告已自动整理进 experiments/ 目录（不含任何大体积权重）。"
echo ""
echo "👉 下一步（同步回 Mac）：执行下面 3 行命令（或让 DeepSeek/OpenCode 代劳）："
echo "   git add HANDOFF.md experiments/"
echo "   git commit -m \"exp: complete stage1 baselines\""
echo "   git push"
echo "=================================================================="
