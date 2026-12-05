#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# 公用机房文明使用：权重打包迁移 + 两档无痕清理脚本（全程免 sudo）
#
# 用法：
#   1. 换去 14700+4090 新机前，把已训好的 best.pt/last.pt 打包拷入 U 盘：
#      bash scripts/lab_cleanup.sh --pack-ckpts [输出路径.tar]
#
#   2. 日常下机离开（保留项目与环境，清进程 + 清密钥 + 释放 GPU 显存）：
#      bash scripts/lab_cleanup.sh --daily [--kill-ai]
#
#   3. 换机撤离或结课彻底清场（删除 conda 环境 + 缓存 + Node/AI 工具，还原机器）：
#      bash scripts/lab_cleanup.sh --purge --yes-i-packed-ckpts
# ==============================================================================

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

MODE="${1:-help}"
EXTRA="${2:-}"

check_git_clean_and_pushed() {
  echo "=== [Git 安全检查] 确认没有未提交或未推送的实验记录 ==="
  UNCOMMITTED="$(git status --porcelain HANDOFF.md experiments/ scripts/ courses/ shared/ 2>/dev/null || true)"
  if [[ -n "$UNCOMMITTED" ]]; then
    echo "⚠️  警告：检测到未提交的改动，请先运行 bash scripts/agent_sync.sh push \"...\" 推送！"
    echo "$UNCOMMITTED"
    return 1
  fi
  UNPUSHED="$(git log origin/main..HEAD --oneline 2>/dev/null || true)"
  if [[ -n "$UNPUSHED" ]]; then
    echo "⚠️  警告：检测到已 commit 但尚未 git push 的记录："
    echo "$UNPUSHED"
    return 1
  fi
  echo "✅ Git 记录已全部同步至 origin/main。"
}

scrub_credentials() {
  echo "=== [密钥零残留清理] 清除内存凭据、本地 Token 与敏感历史 ==="
  git credential-cache exit 2>/dev/null || true
  rm -rf "$HOME/.cache/git/credential" 2>/dev/null || true
  git config --local --unset-all credential.helper 2>/dev/null || true
  git config --global --unset-all credential.helper 2>/dev/null || true
  rm -f "$HOME/.git-credentials" "$HOME/.netrc" 2>/dev/null || true

  # 清理常见 AI CLI 可能落盘的 API Key 配置（保留软件本体，仅清凭据）
  rm -rf "$HOME/.config/opencode/auth.json" \
         "$HOME/.local/share/opencode/auth.json" \
         "$HOME/.dsh" \
         "$HOME/.config/dsh" \
         "$HOME/.deepseek-harness" 2>/dev/null || true

  # 过滤 ~/.bash_history 中可能误敲的 github_pat_ 或 sk- 明文
  if [[ -f "$HOME/.bash_history" ]]; then
    if grep -Eq 'github_pat_|ghp_|sk-[A-Za-z0-9]{16,}' "$HOME/.bash_history" 2>/dev/null; then
      grep -Ev 'github_pat_|ghp_|sk-[A-Za-z0-9]{16,}' "$HOME/.bash_history" > "$HOME/.bash_history.clean" || true
      mv "$HOME/.bash_history.clean" "$HOME/.bash_history"
      echo "🧹 已自动剔除 ~/.bash_history 中的敏感密钥行。"
    fi
  fi
  echo "✅ 凭据与敏感记录已清理完毕。"
}

stop_project_processes() {
  echo "=== [进程与显存释放] 停止本项目残留训练/评估进程 ==="
  pkill -u "$(id -u)" -f "pole_task\." 2>/dev/null || true
  pkill -u "$(id -u)" -f "q1_soccer\." 2>/dev/null || true
  pkill -u "$(id -u)" -f "run_stage1_baselines\.sh" 2>/dev/null || true
  pkill -u "$(id -u)" -f "run_stage2_" 2>/dev/null || true

  if [[ "$EXTRA" == "--kill-ai" || "$MODE" == "--purge" ]]; then
    pkill -u "$(id -u)" -f "@deepseek-ai/dsh|dsh web|opencode" 2>/dev/null || true
    echo "🧹 已一并关闭 DSH / OpenCode 后台服务。"
  fi

  # 清理 /tmp 下当前用户的临时仿真文件
  find /tmp -maxdepth 1 -user "$(id -u)" \( -name "q1-skeleton-*" -o -name "mujoco*" -o -name "warp*" \) -exec rm -rf {} + 2>/dev/null || true

  if command -v nvidia-smi >/dev/null 2>&1; then
    echo "--- 当前 GPU 显存状态 ---"
    nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu --format=csv,noheader || true
  fi
}

if [[ "$MODE" == "--pack-ckpts" ]]; then
  OUT_TAR="${EXTRA:-$REPO_ROOT/q1_trained_ckpts_$(date +%Y%m%d).tar}"
  echo "=== 正在搜集 logs/ 下已训练的关键权重与元数据 ==="
  FILES=()
  while IFS= read -r f; do
    [[ -n "$f" ]] && FILES+=("$f")
  done < <(find logs -maxdepth 3 \( -name "best.pt" -o -name "last.pt" -o -name "latest.pt" -o -name "identity.json" -o -name "baseline.json" -o -name "config.json" -o -name "status.json" -o -name "acceptance_report.json" \) \
    ! -name "pole-demo.pt" 2>/dev/null | sort)

  if [[ "${#FILES[@]}" -eq 0 ]]; then
    echo "没有在 logs/ 下找到新训练生成的权重文件。"
    exit 0
  fi
  tar -cf "$OUT_TAR" "${FILES[@]}"
  ls -lh "$OUT_TAR"
  echo "✅ 已打包完成！请把 $OUT_TAR 拷进 U 盘；到了 14700+4090 新机在仓库根目录执行 tar -xf stage1_trained_ckpts.tar -C . 即可无损恢复！"
  exit 0
fi

if [[ "$MODE" == "--daily" ]]; then
  check_git_clean_and_pushed || {
    echo "❌ 为防止实验成果丢失，已中止清理。请先同步 Git 后再跑 --daily！"
    exit 1
  }
  stop_project_processes
  scrub_credentials
  echo ""
  echo "=================================================================="
  echo "✅ 日常下机清理完成！GPU/CPU 已释放，Git/AI 密钥零残留，不打扰下一位同学。"
  echo "（如需连当前终端的 DSH/OpenCode 一起关掉，可加参数 --kill-ai）"
  echo "=================================================================="
  exit 0
fi

if [[ "$MODE" == "--purge" ]]; then
  if [[ "$EXTRA" != "--yes-i-packed-ckpts" ]]; then
    echo "⚠️  彻底清场确认：--purge 会删除 env_q1 环境、pip/warp 缓存与本地 Node/AI 工具！"
    echo "请先确认："
    echo "  1) 已运行 bash scripts/lab_cleanup.sh --pack-ckpts 把重要权重拷进 U 盘（并拷走了 videos/）；"
    echo "  2) 已运行 bash scripts/agent_sync.sh push 把全部文本结果推上 GitHub。"
    echo ""
    echo "确认无误后，请带确认参数执行："
    echo "  bash scripts/lab_cleanup.sh --purge --yes-i-packed-ckpts"
    exit 1
  fi

  check_git_clean_and_pushed
  stop_project_processes
  scrub_credentials

  echo "=== [环境与缓存深度卸载] 移除 env_q1、本地 Node、pip/warp 缓存 ==="
  if command -v conda >/dev/null 2>&1; then
    conda env remove -n env_q1 -y 2>/dev/null || true
    conda clean --all -y 2>/dev/null || true
  fi
  rm -rf "$HOME/.local/node-v24" \
         "$HOME/.local/bin/opencode" \
         "$HOME/start_dsh.sh" \
         "$HOME/.cache/pip" \
         "$HOME/.cache/warp" 2>/dev/null || true

  if [[ -f "$HOME/.bashrc" ]]; then
    grep -Ev 'Added by lab_tools/install_|node-v24/bin' "$HOME/.bashrc" > "$HOME/.bashrc.clean" || true
    mv "$HOME/.bashrc.clean" "$HOME/.bashrc"
  fi

  echo ""
  echo "=================================================================="
  echo "✅ 环境、缓存与密钥已全部无痕清除！"
  echo "最后一步：如需连本项目文件夹一起删掉，请复制执行下面这一行后直接关闭终端："
  echo "  cd \"$HOME\" && rm -rf \"$REPO_ROOT\""
  echo "=================================================================="
  exit 0
fi

cat << 'EOF'
用法说明：
  bash scripts/lab_cleanup.sh --pack-ckpts [out.tar]          # 换新机前打包已训练权重拷 U 盘
  bash scripts/lab_cleanup.sh --daily [--kill-ai]             # 日常离开机房：清进程、清密钥、释放显存
  bash scripts/lab_cleanup.sh --purge --yes-i-packed-ckpts    # 换机或结课：彻底删除环境与全部缓存
EOF
