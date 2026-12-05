#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# 全新机房电脑（如 i7-14700 + RTX 4090）一键极速冷启动脚本（全程免 sudo）
#
# 已固化 3090 实测避坑经验：
#   1. 安全凭据：强制使用内存 Token 缓存（7 小时 45 分钟自动销毁，绝不落盘）
#   2. 极速子模块：2 秒稀疏检出 QyroTech/SuperMimic (984 KB)，跳过 943 MB 下载
#   3. CUDA 对齐：若上级目录存在 change_CUDA_version.sh，自动切到 12.8 对齐 cu128
#   4. 环境与预检：恢复/创建 env_q1 + 可编辑安装 + 双任务只读预检
#
# 用法（解压好 q1_assets.tar 后在仓库根目录运行）：
#   bash scripts/bootstrap_new_lab_pc.sh
#   # 离线包（由 scripts/pack_for_usb.sh 生成，放在仓库根目录或上一级会自动识别）：
#   bash scripts/bootstrap_new_lab_pc.sh --env-pack ../q1_env_q1.tar.gz
#   bash scripts/bootstrap_new_lab_pc.sh --wheels ../wheels
#   bash scripts/bootstrap_new_lab_pc.sh --supermimic-tar ../supermimic_submodule.tar.gz
# ==============================================================================

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

ENV_PACK=""
WHEELS_DIR=""
SUPERMIMIC_TAR=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-pack)        ENV_PACK="${2:?--env-pack 需要一个路径}"; shift 2 ;;
    --wheels)          WHEELS_DIR="${2:?--wheels 需要一个目录}"; shift 2 ;;
    --supermimic-tar)  SUPERMIMIC_TAR="${2:?--supermimic-tar 需要一个路径}"; shift 2 ;;
    -h|--help)         awk 'NR>=4 && /^#/ {sub(/^# ?/, ""); print; next} NR>=4 {exit}' "$0"; exit 0 ;;
    *) echo "未知参数: $1（--help 看用法）"; exit 2 ;;
  esac
done

first_existing_file() {
  local name="$1" cand
  for cand in "$REPO_ROOT/$name" "$REPO_ROOT/../$name"; do
    [[ -f "$cand" ]] && { echo "$cand"; return 0; }
  done
  return 1
}
first_existing_dir() {
  local name="$1" cand
  for cand in "$REPO_ROOT/$name" "$REPO_ROOT/../$name"; do
    [[ -d "$cand" ]] && { echo "$cand"; return 0; }
  done
  return 1
}

[[ -n "$ENV_PACK" ]]       || ENV_PACK="$(first_existing_file q1_env_q1.tar.gz || true)"
[[ -n "$SUPERMIMIC_TAR" ]] || SUPERMIMIC_TAR="$(first_existing_file supermimic_submodule.tar.gz || true)"
[[ -n "$WHEELS_DIR" ]]     || WHEELS_DIR="$(first_existing_dir wheels || true)"

echo "=== [1/5] 配置安全内存 Git 凭据（7 小时 45 分钟自动过期，不写磁盘）==="
git config --local credential.helper 'cache --timeout=27900'
if git remote get-url upstream >/dev/null 2>&1; then
  git remote set-url --push upstream no_push
fi

echo "=== [2/5] 检查并对齐系统 CUDA Toolkit 至 12.8（若提供切换脚本）==="
if [[ -f "$REPO_ROOT/../change_CUDA_version.sh" ]]; then
  printf '1\n' | bash "$REPO_ROOT/../change_CUDA_version.sh" || true
fi
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader || true

echo "=== [3/5] 2 秒极速稀疏检出 SuperMimic 子模块（免下 943MB）==="
TARGET_COMMIT="118338b19dcd14f768d1e7de5a48d04b78987688"
if [[ ! -f "3rdparty/SuperMimic/src/supermimic/algorithm.py" ]]; then
  if [[ -n "$SUPERMIMIC_TAR" && -f "$SUPERMIMIC_TAR" ]]; then
    echo "   → 使用离线子模块包：$SUPERMIMIC_TAR"
    mkdir -p 3rdparty
    tar -xzf "$SUPERMIMIC_TAR" -C 3rdparty
  else
    rm -rf 3rdparty/SuperMimic
    git clone --filter=blob:none --no-checkout https://github.com/QyroTech/SuperMimic.git 3rdparty/SuperMimic
    (
      cd 3rdparty/SuperMimic
      git sparse-checkout init --cone
      git sparse-checkout set src configs
      git checkout "$TARGET_COMMIT"
    )
    git submodule absorbgitdirs 3rdparty/SuperMimic || true
  fi
fi
echo "✅ SuperMimic 子模块就绪。"

echo "=== [4/5] 检查大资产包是否已解压到位 ==="
ASSET_FILES=(
  "courses/pole-weaving/pole_task/assets/checkpoints/warmup-checkpoint_2000.pt"
  "logs/q1-pole-weaving/pole-demo.pt"
  "shared/supermimic/expert/checkpoints/model_17800.pth"
  "shared/supermimic/expert/datasets/q1_bounded_v1/manifest.json"
)
missing_assets() {
  local f
  for f in "${ASSET_FILES[@]}"; do [[ -f "$f" ]] || return 0; done
  return 1
}
if missing_assets; then
  ASSETS_TAR="$(first_existing_file q1_assets.tar || true)"
  if [[ -n "$ASSETS_TAR" ]]; then
    echo "   → 自动解压大资产：$ASSETS_TAR"
    tar --warning=no-unknown-keyword --no-same-owner -xf "$ASSETS_TAR" -C .
  fi
fi
for f in "${ASSET_FILES[@]}"; do
  if [[ ! -f "$f" ]]; then
    echo "❌ 缺少大资产: $f"
    echo "请把 U 盘中的 q1_assets.tar 放到仓库根目录或上一级，再重跑本脚本；"
    echo "或手动解压："
    echo "  tar --warning=no-unknown-keyword --no-same-owner -xf '/U盘路径/q1_assets.tar' -C ."
    exit 1
  fi
done
echo "✅ 4 项大资产全部就位。"

echo "=== [5/5] 准备 env_q1 并执行双任务预检 ==="
if ! command -v conda >/dev/null 2>&1; then
  for p in "$HOME/miniconda3/etc/profile.d/conda.sh" "$HOME/anaconda3/etc/profile.d/conda.sh"; do
    [[ -f "$p" ]] && source "$p" && break
  done
fi
if ! command -v conda >/dev/null 2>&1; then
  echo "❌ 找不到 conda。请先安装 Miniconda/Anaconda（免 sudo 可装到 \$HOME）。"
  exit 1
fi

CONDA_BASE="$(conda info --base)"
source "$CONDA_BASE/etc/profile.d/conda.sh"
ENV_DIR="$CONDA_BASE/envs/env_q1"

if ! conda env list | awk '{print $1}' | grep -qx "env_q1"; then
  if [[ -n "$ENV_PACK" && -f "$ENV_PACK" ]]; then
    echo "   → 离线恢复 env_q1：$ENV_PACK（约 2 分钟，全程免联网）"
    mkdir -p "$ENV_DIR"
    tar -xzf "$ENV_PACK" -C "$ENV_DIR"
    "$ENV_DIR/bin/conda-unpack"
  elif [[ -n "$WHEELS_DIR" && -d "$WHEELS_DIR" ]]; then
    echo "   → 用离线轮子建环境：$WHEELS_DIR"
    conda create -y -q -n env_q1 python=3.11 pip
    "$ENV_DIR/bin/python" -m pip install --no-index --find-links "$WHEELS_DIR" -r requirements.txt
  else
    echo "正在创建 env_q1（首次下载 PyTorch 约需 15~20 分钟）..."
    conda env create -f environment.yml
  fi
else
  echo "   → env_q1 已存在，跳过创建"
fi

conda activate env_q1
python -m pip install --no-deps -e .

python scripts/run_pcore.py --inspect
python -m pole_task.training --preflight-only --config courses/pole-weaving/pole_task/config.json
python -m q1_soccer.train --config courses/football-kicking/configs/soccer_lab_baseline.json --check

echo ""
echo "=================================================================="
echo "🎉 新机器冷启动与双任务预检全部通过！"
echo "如有从旧 3090 打包的 stage1_trained_ckpts.tar，请执行："
echo "  tar -xf '/U盘路径/stage1_trained_ckpts.tar' -C ."
echo "然后让 AI 按 experiments/agent_bus/mac_to_lab.md [M-002] 启动 Stage 2 即可！"
echo "=================================================================="
