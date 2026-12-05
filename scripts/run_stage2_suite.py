#!/usr/bin/env python3
"""Stage 2 multi-slot P-core experiment orchestrator & lightweight archiver.

Schedules Stage 2 ablations for both courses across parallel P-core slots via
`scripts/run_pcore.py`, generates collision-free per-seed temporary configs
under `logs/stage2_tmp_configs/`, runs `pole_task.evaluate` + `pole_task.acceptance`
and `scripts/pole_stress_eval.py`, and archives only lightweight JSON/JSONL/MD/TXT
artifacts into `experiments/stage2_*/` (never copying `.pt`/`.npz`/`.mp4`).

Examples:
  # Preview planned waves & P-core slot assignments without executing
  python3 scripts/run_stage2_suite.py --dry-run --seeds 0,1

  # Run full Stage 2 suite on 2 concurrent P-core slots (e.g., 3090 or 4090)
  python scripts/run_stage2_suite.py --concurrency 2 --seeds 0,1,2 \\
    --soccer-resume-ckpt logs/q1-robot-supermimic-20261126-211035/last.pt \\
    --pole-baseline-ckpt logs/q1-pole-weaving/run-20261126-210333/best.pt
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = REPO_ROOT / "logs"
TMP_CONFIG_DIR = LOGS_DIR / "stage2_tmp_configs"
EXPERIMENTS_DIR = REPO_ROOT / "experiments"

SHANGHAI_TZ = timezone(timedelta(hours=8))
PCORE_CPUS: str | None = None  # set by --cpus to pin jobs off the default P-core slices
SOCCER_DIR_PATTERN = re.compile(r"^q1-robot-supermimic-\d{8}-\d{6}$")

SOCCER_STAGE2_CONFIGS: dict[str, Path] = {
    "orient_cosine": REPO_ROOT / "courses/football-kicking/configs/soccer_stage2_orient_cosine.json",
    "full_improved": REPO_ROOT / "courses/football-kicking/configs/soccer_stage2_full_improved.json",
}
SOCCER_RESUME_CONFIG = REPO_ROOT / "courses/football-kicking/configs/soccer_stage2_baseline_resume3000.json"

POLE_FAST_ANCHOR_CONFIG = REPO_ROOT / "courses/pole-weaving/configs/pole_stage2_fast_anchor.json"
POLE_STAGE2_CONFIGS: dict[str, Path] = {
    "anti_drift": REPO_ROOT / "courses/pole-weaving/configs/pole_stage2_anti_drift.json",
    "robust_push": REPO_ROOT / "courses/pole-weaving/configs/pole_stage2_robust_push.json",
}
POLE_STRESS_SCRIPT = REPO_ROOT / "scripts/pole_stress_eval.py"

SOCCER_LIGHTWEIGHT_FILES = (
    "baseline.json",
    "config.json",
    "data_policy.json",
    "hardware.json",
    "status.json",
    "metrics.jsonl",
)
POLE_LIGHTWEIGHT_FILES = (
    "identity.json",
    "stop_reason.json",
    "config.json",
    "metrics.jsonl",
    "evaluation_report.json",
    "acceptance_report.json",
)
FORBIDDEN_SUFFIXES = {".pt", ".pth", ".ckpt", ".npz", ".mp4", ".tar", ".gz", ".xz", ".whl"}


@dataclass
class JobSpec:
    """One scheduled training/evaluation subprocess unit."""

    name: str
    cmd: list[str]
    log_path: Path
    archive_dir: Path
    kind: str  # "soccer" | "pole_fast_anchor" | "pole"
    variant: str
    seed: int
    expected_output_dir: Path
    notes: list[str]


def parse_seeds(raw: str) -> list[int]:
    """Parse a comma-separated list of integer seeds."""
    seeds: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        seeds.append(int(part))
    if not seeds:
        raise ValueError("--seeds must contain at least one integer seed")
    return seeds


def rel_to_repo(path: Path) -> str:
    """Return a repo-relative POSIX string when inside REPO_ROOT, else str(path)."""
    resolved = path.resolve()
    try:
        return resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def wrap_pcore(slot: int, total_slots: int, inner_cmd: list[str], *, threads: int = 4) -> list[str]:
    """Wrap an inner command with scripts/run_pcore.py for P-core pinning."""
    prefix = [
        sys.executable,
        "scripts/run_pcore.py",
        "--slot",
        str(slot),
        "--total-slots",
        str(total_slots),
        "--threads",
        str(threads),
    ]
    if PCORE_CPUS:
        prefix += ["--cpus", PCORE_CPUS]
    return [*prefix, "--", *inner_cmd]


def copy_lightweight_files(src_dir: Path, dst_dir: Path, filenames: tuple[str, ...]) -> list[str]:
    """Copy approved text/JSON artifacts and record run_dir.txt; never copy binaries."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    (dst_dir / "run_dir.txt").write_text(rel_to_repo(src_dir) + "\n", encoding="utf-8")
    copied: list[str] = ["run_dir.txt"]
    for fname in filenames:
        src = src_dir / fname
        if not src.is_file():
            continue
        if src.suffix.lower() in FORBIDDEN_SUFFIXES:
            continue
        shutil.copy2(src, dst_dir / fname)
        copied.append(fname)
    return copied


def next_unique_soccer_output(used_timestamps: set[str], *, dry_run: bool) -> Path:
    """Generate a unique `logs/q1-robot-supermimic-<YYYYMMDD-HHMMSS>` path.

    Sleeps 1.1s between distinct timestamps in live mode so parallel soccer jobs
    never collide on the same directory timestamp.
    """
    if dry_run:
        base_dt = datetime.now(SHANGHAI_TZ) + timedelta(seconds=len(used_timestamps) * 2)
        while True:
            ts = base_dt.strftime("%Y%m%d-%H%M%S")
            candidate = LOGS_DIR / f"q1-robot-supermimic-{ts}"
            if ts not in used_timestamps and not candidate.exists():
                used_timestamps.add(ts)
                return candidate
            base_dt += timedelta(seconds=1)

    if used_timestamps:
        time.sleep(1.1)
    while True:
        ts = datetime.now(SHANGHAI_TZ).strftime("%Y%m%d-%H%M%S")
        candidate = LOGS_DIR / f"q1-robot-supermimic-{ts}"
        if ts not in used_timestamps and not candidate.exists():
            used_timestamps.add(ts)
            return candidate
        time.sleep(1.1)


def load_json_or_empty(path: Path) -> tuple[dict[str, Any], bool]:
    """Load JSON config if present; return ({}, False) if pending."""
    if not path.is_file():
        return {}, False
    return json.loads(path.read_text(encoding="utf-8")), True


def build_soccer_jobs(
    seeds: list[int],
    *,
    resume_ckpt: Path | None,
    warm_model: Path | None,
    dry_run: bool,
) -> list[JobSpec]:
    """Prepare per-seed temporary configs and JobSpecs for the soccer wave."""
    jobs: list[JobSpec] = []
    used_timestamps: set[str] = set()

    if not dry_run:
        TMP_CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    # Optional Stage 1 baseline resume-to-3000 run (first seed only)
    if resume_ckpt is not None:
        if not dry_run and not resume_ckpt.is_file():
            raise FileNotFoundError(f"--soccer-resume-ckpt not found: {resume_ckpt}")
        first_seed = seeds[0]
        cfg_data, exists = load_json_or_empty(SOCCER_RESUME_CONFIG)
        notes: list[str] = []
        if not exists:
            notes.append(f"pending source config: {rel_to_repo(SOCCER_RESUME_CONFIG)}")
        out_dir = next_unique_soccer_output(used_timestamps, dry_run=dry_run)
        if not SOCCER_DIR_PATTERN.fullmatch(out_dir.name):
            raise ValueError(f"Invalid soccer output dir name: {out_dir.name}")
        cfg_data["seed"] = first_seed
        cfg_data["output"] = rel_to_repo(out_dir)
        tmp_cfg = TMP_CONFIG_DIR / f"soccer_baseline_resume3000_seed{first_seed}.json"
        if not dry_run:
            tmp_cfg.write_text(json.dumps(cfg_data, indent=2) + "\n", encoding="utf-8")
        jobs.append(
            JobSpec(
                name=f"soccer_baseline_resume3000_seed{first_seed}",
                cmd=[
                    sys.executable,
                    "-m",
                    "q1_soccer.train",
                    "--config",
                    rel_to_repo(tmp_cfg),
                    "--resume",
                    str(resume_ckpt),
                ],
                log_path=LOGS_DIR / f"stage2_soccer_baseline_resume3000_seed{first_seed}.txt",
                archive_dir=EXPERIMENTS_DIR / "stage2_soccer" / f"baseline_resume3000_seed{first_seed}",
                kind="soccer",
                variant="baseline_resume3000",
                seed=first_seed,
                expected_output_dir=out_dir,
                notes=notes,
            )
        )

    for seed in seeds:
        for variant, src_cfg_path in SOCCER_STAGE2_CONFIGS.items():
            cfg_data, exists = load_json_or_empty(src_cfg_path)
            notes = []
            if not exists:
                notes.append(f"pending source config: {rel_to_repo(src_cfg_path)}")
            out_dir = next_unique_soccer_output(used_timestamps, dry_run=dry_run)
            if not SOCCER_DIR_PATTERN.fullmatch(out_dir.name):
                raise ValueError(f"Invalid soccer output dir name: {out_dir.name}")
            cfg_data["seed"] = seed
            cfg_data["output"] = rel_to_repo(out_dir)
            if warm_model is not None:
                if not dry_run and not warm_model.is_file():
                    raise FileNotFoundError(f"--soccer-warm-model not found: {warm_model}")
                cfg_data["warm_start_model"] = str(warm_model)
                cfg_data["model_warmup"] = 50
                notes.append(f"warm_start_model={warm_model}, model_warmup=50")
            tmp_cfg = TMP_CONFIG_DIR / f"soccer_{variant}_seed{seed}.json"
            if not dry_run:
                if not exists:
                    raise FileNotFoundError(f"Missing soccer Stage 2 config: {src_cfg_path}")
                tmp_cfg.write_text(json.dumps(cfg_data, indent=2) + "\n", encoding="utf-8")
            jobs.append(
                JobSpec(
                    name=f"soccer_{variant}_seed{seed}",
                    cmd=[
                        sys.executable,
                        "-m",
                        "q1_soccer.train",
                        "--config",
                        rel_to_repo(tmp_cfg),
                    ],
                    log_path=LOGS_DIR / f"stage2_soccer_{variant}_seed{seed}.txt",
                    archive_dir=EXPERIMENTS_DIR / "stage2_soccer" / f"{variant}_seed{seed}",
                    kind="soccer",
                    variant=variant,
                    seed=seed,
                    expected_output_dir=out_dir,
                    notes=notes,
                )
            )
    return jobs


def build_pole_fast_anchor_job(*, dry_run: bool) -> JobSpec:
    """Prepare Pole Wave A (`fast_anchor`) JobSpec."""
    if not dry_run:
        TMP_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    cfg_data, exists = load_json_or_empty(POLE_FAST_ANCHOR_CONFIG)
    notes: list[str] = []
    if not exists:
        notes.append(f"pending source config: {rel_to_repo(POLE_FAST_ANCHOR_CONFIG)}")
    output_root = LOGS_DIR / "q1-pole-weaving-s2-fast-anchor-seed0"
    cfg_data["seed"] = 20261103
    cfg_data["output_root"] = rel_to_repo(output_root)
    tmp_cfg = TMP_CONFIG_DIR / "pole_fast_anchor_seed0.json"
    if not dry_run:
        if not exists:
            raise FileNotFoundError(f"Missing pole Stage 2 config: {POLE_FAST_ANCHOR_CONFIG}")
        tmp_cfg.write_text(json.dumps(cfg_data, indent=2) + "\n", encoding="utf-8")
    return JobSpec(
        name="pole_fast_anchor_seed0",
        cmd=[
            sys.executable,
            "-m",
            "pole_task.training",
            "--config",
            rel_to_repo(tmp_cfg),
        ],
        log_path=LOGS_DIR / "stage2_pole_fast_anchor_seed0.txt",
        archive_dir=EXPERIMENTS_DIR / "stage2_pole" / "fast_anchor_seed0",
        kind="pole_fast_anchor",
        variant="fast_anchor",
        seed=0,
        expected_output_dir=output_root,
        notes=notes,
    )


def build_pole_wave_b_jobs(
    seeds: list[int],
    *,
    warm_ckpt: Path | None,
    warm_ckpt_placeholder: str | None = None,
    dry_run: bool,
) -> list[JobSpec]:
    """Prepare Pole Wave B (`anti_drift`, `robust_push`) JobSpecs per seed."""
    jobs: list[JobSpec] = []
    if not dry_run:
        TMP_CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    ckpt_arg = str(warm_ckpt) if warm_ckpt is not None else warm_ckpt_placeholder
    for seed in seeds:
        for variant, src_cfg_path in POLE_STAGE2_CONFIGS.items():
            cfg_data, exists = load_json_or_empty(src_cfg_path)
            notes: list[str] = []
            if not exists:
                notes.append(f"pending source config: {rel_to_repo(src_cfg_path)}")
            output_root = LOGS_DIR / f"q1-pole-weaving-s2-{variant}-seed{seed}"
            cfg_data["seed"] = 20261103 + seed
            cfg_data["output_root"] = rel_to_repo(output_root)
            tmp_cfg = TMP_CONFIG_DIR / f"pole_{variant}_seed{seed}.json"
            if not dry_run:
                if not exists:
                    raise FileNotFoundError(f"Missing pole Stage 2 config: {src_cfg_path}")
                tmp_cfg.write_text(json.dumps(cfg_data, indent=2) + "\n", encoding="utf-8")
            cmd = [
                sys.executable,
                "-m",
                "pole_task.training",
                "--config",
                rel_to_repo(tmp_cfg),
            ]
            if ckpt_arg:
                cmd.extend(["--warm-start-checkpoint", ckpt_arg])
            jobs.append(
                JobSpec(
                    name=f"pole_{variant}_seed{seed}",
                    cmd=cmd,
                    log_path=LOGS_DIR / f"stage2_pole_{variant}_seed{seed}.txt",
                    archive_dir=EXPERIMENTS_DIR / "stage2_pole" / f"{variant}_seed{seed}",
                    kind="pole",
                    variant=variant,
                    seed=seed,
                    expected_output_dir=output_root,
                    notes=notes,
                )
            )
    return jobs


def resolve_pole_run_dir(output_root: Path, log_path: Path) -> Path:
    """Locate the created `run-*` directory from stdout log or newest subdir."""
    if log_path.is_file():
        lines = [ln.strip() for ln in log_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        for ln in reversed(lines):
            candidate = Path(ln)
            if not candidate.is_absolute():
                candidate = (REPO_ROOT / candidate).resolve()
            if candidate.is_dir() and candidate.name.startswith("run-"):
                return candidate
    if output_root.is_dir():
        runs = sorted(
            (p for p in output_root.iterdir() if p.is_dir() and p.name.startswith("run-")),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if runs:
            return runs[0]
    raise FileNotFoundError(f"Could not find pole run-* directory under {output_root}")


def select_pole_checkpoint(run_dir: Path) -> Path:
    """Prefer `best.pt`, falling back to `latest.pt` or `warmup_2000.pt`."""
    for name in ("best.pt", "latest.pt", "warmup_2000.pt"):
        candidate = run_dir / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"No pole checkpoint found in {run_dir}")


def finalize_soccer_job(job: JobSpec) -> None:
    """Archive lightweight soccer JSON/JSONL artifacts from job.expected_output_dir."""
    if not job.expected_output_dir.is_dir():
        print(f"[warn] Expected soccer output dir missing: {job.expected_output_dir}", file=sys.stderr)
        return
    copied = copy_lightweight_files(job.expected_output_dir, job.archive_dir, SOCCER_LIGHTWEIGHT_FILES)
    print(f"[archive] {job.name} -> {rel_to_repo(job.archive_dir)} ({', '.join(copied)})", flush=True)


def finalize_pole_job(job: JobSpec, slot: int, total_slots: int) -> Path:
    """Run pole evaluate + acceptance on the finished run and archive lightweight files."""
    run_dir = resolve_pole_run_dir(job.expected_output_dir, job.log_path)
    ckpt = select_pole_checkpoint(run_dir)
    eval_out = run_dir / "evaluation_report.json"
    acc_out = run_dir / "acceptance_report.json"

    print(f"[pole-eval] {job.name}: evaluating {rel_to_repo(ckpt)}", flush=True)
    eval_cmd = wrap_pcore(
        slot,
        total_slots,
        [
            sys.executable,
            "-m",
            "pole_task.evaluate",
            "--checkpoint",
            str(ckpt),
            "--device",
            "cpu",
            "--output",
            str(eval_out),
        ],
    )
    eval_res = subprocess.run(eval_cmd, cwd=REPO_ROOT)
    if eval_res.returncode != 0:
        print(f"[warn] pole_task.evaluate exited {eval_res.returncode} for {job.name}", file=sys.stderr)

    acc_cmd = wrap_pcore(
        slot,
        total_slots,
        [
            sys.executable,
            "-m",
            "pole_task.acceptance",
            "--checkpoint",
            str(ckpt),
            "--device",
            "cpu",
            "--output",
            str(acc_out),
        ],
    )
    acc_res = subprocess.run(acc_cmd, cwd=REPO_ROOT)
    if acc_res.returncode != 0:
        print(f"[warn] pole_task.acceptance exited {acc_res.returncode} for {job.name}", file=sys.stderr)

    copied = copy_lightweight_files(run_dir, job.archive_dir, POLE_LIGHTWEIGHT_FILES)
    print(f"[archive] {job.name} -> {rel_to_repo(job.archive_dir)} ({', '.join(copied)})", flush=True)
    return run_dir


def run_wave_parallel(
    wave_title: str,
    jobs: list[JobSpec],
    *,
    concurrency: int,
    dry_run: bool,
) -> dict[str, Path]:
    """Execute a list of JobSpecs across `concurrency` P-core slots; return {job_name: run_dir}."""
    if not jobs:
        return {}
    total_slots = max(1, min(concurrency, len(jobs))) if not dry_run else max(1, concurrency)

    if dry_run:
        print(f"\n=== [DRY-RUN] {wave_title} ({len(jobs)} jobs, concurrency={concurrency}, total_slots={total_slots}) ===")
        for idx, job in enumerate(jobs):
            slot = idx % total_slots
            wrapped = wrap_pcore(slot, total_slots, job.cmd)
            print(f"  Job {idx + 1}/{len(jobs)} [{job.name}] -> P-core slot {slot}/{total_slots - 1}")
            print(f"    cmd     : {' '.join(wrapped)}")
            print(f"    log     : {rel_to_repo(job.log_path)}")
            print(f"    output  : {rel_to_repo(job.expected_output_dir)}")
            print(f"    archive : {rel_to_repo(job.archive_dir)}")
            for note in job.notes:
                print(f"    note    : {note}")
        return {}

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\n=== [RUN] {wave_title} ({len(jobs)} jobs across {total_slots} P-core slots) ===", flush=True)

    queue = list(jobs)
    free_slots = list(range(total_slots))
    active: dict[int, tuple[subprocess.Popen[str], Any, JobSpec]] = {}
    run_dirs: dict[str, Path] = {}
    failures: list[tuple[str, int]] = []

    try:
        while queue or active:
            while queue and free_slots:
                slot = free_slots.pop(0)
                job = queue.pop(0)
                job.log_path.parent.mkdir(parents=True, exist_ok=True)
                log_fh = job.log_path.open("w", encoding="utf-8")
                wrapped = wrap_pcore(slot, total_slots, job.cmd)
                print(f"[launch] slot {slot}/{total_slots - 1} -> {job.name} (log: {rel_to_repo(job.log_path)})", flush=True)
                proc = subprocess.Popen(
                    wrapped,
                    cwd=REPO_ROOT,
                    stdout=log_fh,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                active[slot] = (proc, log_fh, job)

            finished_slots: list[int] = []
            for slot, (proc, log_fh, job) in list(active.items()):
                rc = proc.poll()
                if rc is None:
                    continue
                log_fh.close()
                finished_slots.append(slot)
                if rc != 0:
                    print(f"[error] {job.name} failed with exit code {rc} (see {rel_to_repo(job.log_path)})", file=sys.stderr)
                    failures.append((job.name, rc))
                    continue
                print(f"[done] {job.name} (slot {slot}) finished cleanly", flush=True)
                if job.kind == "soccer":
                    finalize_soccer_job(job)
                    run_dirs[job.name] = job.expected_output_dir
                else:
                    run_dir = finalize_pole_job(job, slot, total_slots)
                    run_dirs[job.name] = run_dir

            for slot in finished_slots:
                del active[slot]
                free_slots.append(slot)
                free_slots.sort()

            if active:
                time.sleep(1.0)
    except KeyboardInterrupt:
        print("\n[interrupt] Terminating active Stage 2 child processes...", file=sys.stderr)
        for proc, log_fh, _ in active.values():
            proc.terminate()
            log_fh.close()
        raise

    if failures:
        summary = ", ".join(f"{name}(rc={rc})" for name, rc in failures)
        raise RuntimeError(f"{wave_title} had failed jobs: {summary}")
    return run_dirs


def collect_stress_checkpoints(pole_baseline_ckpt: Path | None) -> list[tuple[str, Path]]:
    """Collect labeled pole checkpoints from baseline flag + archived Stage 2 pole runs."""
    collected: list[tuple[str, Path]] = []
    if pole_baseline_ckpt is not None:
        collected.append(("baseline", pole_baseline_ckpt))

    stage2_pole_dir = EXPERIMENTS_DIR / "stage2_pole"
    if stage2_pole_dir.is_dir():
        for variant_dir in sorted(stage2_pole_dir.iterdir()):
            run_dir_file = variant_dir / "run_dir.txt"
            if not variant_dir.is_dir() or not run_dir_file.is_file():
                continue
            raw_dir = Path(run_dir_file.read_text(encoding="utf-8").strip())
            run_dir = raw_dir if raw_dir.is_absolute() else (REPO_ROOT / raw_dir)
            if not run_dir.is_dir():
                continue
            try:
                ckpt = select_pole_checkpoint(run_dir)
            except FileNotFoundError:
                continue
            label = variant_dir.name[:-6] if variant_dir.name.endswith("_seed0") else variant_dir.name
            collected.append((label, ckpt))
    return collected


def build_stress_command(labeled_ckpts: list[tuple[str, Path]], out_dir: Path) -> list[str]:
    """Build `scripts/pole_stress_eval.py` command matching its declared CLI flags."""
    json_out = out_dir / "stress_report.json"
    md_out = out_dir / "stress_table.md"
    script_text = POLE_STRESS_SCRIPT.read_text(encoding="utf-8") if POLE_STRESS_SCRIPT.is_file() else ""

    cmd = [sys.executable, rel_to_repo(POLE_STRESS_SCRIPT)]
    ckpt_pairs = [f"{label}={ckpt}" for label, ckpt in labeled_ckpts]
    if "--checkpoints" in script_text:
        cmd.extend(["--checkpoints", *ckpt_pairs])
    elif "--checkpoint" in script_text:
        for pair in ckpt_pairs:
            cmd.extend(["--checkpoint", pair])
    else:
        cmd.extend(["--checkpoints", *ckpt_pairs])

    if "--output-dir" in script_text:
        cmd.extend(["--output-dir", rel_to_repo(out_dir)])
    elif "--out-dir" in script_text:
        cmd.extend(["--out-dir", rel_to_repo(out_dir)])
    else:
        if "--json-out" in script_text:
            cmd.extend(["--json-out", rel_to_repo(json_out)])
        elif "--output-json" in script_text:
            cmd.extend(["--output-json", rel_to_repo(json_out)])
        elif "--output" in script_text:
            cmd.extend(["--output", rel_to_repo(json_out)])

        if "--md-out" in script_text:
            cmd.extend(["--md-out", rel_to_repo(md_out)])
        elif "--output-md" in script_text:
            cmd.extend(["--output-md", rel_to_repo(md_out)])
        elif "--markdown" in script_text:
            cmd.extend(["--markdown", rel_to_repo(md_out)])

    if "--device" in script_text:
        cmd.extend(["--device", "cpu"])
    return cmd


def run_stress_wave(
    *,
    pole_baseline_ckpt: Path | None,
    seeds: list[int],
    dry_run: bool,
) -> None:
    """Invoke `scripts/pole_stress_eval.py` on collected pole checkpoints."""
    out_dir = EXPERIMENTS_DIR / "stage2_pole_stress"
    labeled = collect_stress_checkpoints(pole_baseline_ckpt)

    if dry_run:
        if not labeled:
            if pole_baseline_ckpt is not None:
                labeled.append(("baseline", pole_baseline_ckpt))
            else:
                labeled.append(("baseline", Path("<optional --pole-baseline-ckpt>")))
            labeled.append(("fast_anchor", Path("logs/q1-pole-weaving-s2-fast-anchor-seed0/run-.../latest.pt")))
            for seed in seeds:
                for variant in POLE_STAGE2_CONFIGS:
                    lbl = variant if seed == 0 else f"{variant}_seed{seed}"
                    labeled.append((lbl, Path(f"logs/q1-pole-weaving-s2-{variant}-seed{seed}/run-.../best.pt")))
        cmd = wrap_pcore(0, 1, build_stress_command(labeled, out_dir))
        print("\n=== [DRY-RUN] Stress Wave ===")
        print(f"  cmd : {' '.join(cmd)}")
        print(f"  out : {rel_to_repo(out_dir)}/{{stress_report.json,stress_table.md}}")
        if not POLE_STRESS_SCRIPT.is_file():
            print(f"  note: pending script: {rel_to_repo(POLE_STRESS_SCRIPT)}")
        return

    if not POLE_STRESS_SCRIPT.is_file():
        raise FileNotFoundError(f"Missing stress eval script: {POLE_STRESS_SCRIPT}")
    if not labeled:
        print("[warn] No pole checkpoints found for stress wave; skipping.", file=sys.stderr)
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = wrap_pcore(0, 1, build_stress_command(labeled, out_dir))
    log_path = LOGS_DIR / "stage2_pole_stress_eval.txt"
    print(f"\n=== [RUN] Stress Wave ({len(labeled)} checkpoints) ===", flush=True)
    with log_path.open("w", encoding="utf-8") as log_fh:
        res = subprocess.run(cmd, cwd=REPO_ROOT, stdout=log_fh, stderr=subprocess.STDOUT, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"pole_stress_eval.py failed (rc={res.returncode}); see {rel_to_repo(log_path)}")
    print(f"[done] Stress evaluation saved under {rel_to_repo(out_dir)}", flush=True)


def run_warp_warmup(*, dry_run: bool) -> None:
    """Warm up Warp/CUDA JIT cache once in a single process before parallel waves."""
    cmd = [
        sys.executable,
        "scripts/run_pcore.py",
        "--warmup-warp",
        "--",
        sys.executable,
        "-c",
        "print('JIT ready')",
    ]
    if dry_run:
        print("=== [DRY-RUN] Step 1: Single-process CUDA/Warp JIT Warmup ===")
        print(f"  cmd : {' '.join(cmd)}")
        return
    print("=== [RUN] Step 1: Single-process CUDA/Warp JIT Warmup ===", flush=True)
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--suite",
        choices=("all", "soccer", "pole", "stress"),
        default="all",
        help="Which Stage 2 wave(s) to run",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=2,
        help="Number of parallel P-core slots via scripts/run_pcore.py",
    )
    parser.add_argument(
        "--seeds",
        default="0",
        help="Comma-separated integer seeds (e.g. '0,1,2' for 3-seed Mean ± Std)",
    )
    parser.add_argument(
        "--soccer-resume-ckpt",
        type=Path,
        default=None,
        help="Optional Stage 1 soccer last.pt to include baseline_resume3000 via --resume",
    )
    parser.add_argument(
        "--soccer-warm-model",
        type=Path,
        default=None,
        help="Optional Stage 1 soccer best.pt for warm_start_model + model_warmup=50 ablations",
    )
    parser.add_argument(
        "--pole-warm-ckpt",
        type=Path,
        default=None,
        help="Optional existing warmup_2000.pt to skip fast_anchor and warm-start Wave B directly",
    )
    parser.add_argument(
        "--pole-baseline-ckpt",
        type=Path,
        default=None,
        help="Optional Stage 1 pole best.pt to include as baseline in pole_stress_eval.py",
    )
    parser.add_argument(
        "--cpus",
        default=None,
        help="Explicit CPU list for all jobs (e.g. 16-27) instead of the P-core slices",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned job waves & P-core slot assignments without executing",
    )
    args = parser.parse_args(argv)

    global PCORE_CPUS
    PCORE_CPUS = args.cpus
    if args.concurrency < 1:
        parser.error("--concurrency must be >= 1")
    seeds = parse_seeds(args.seeds)

    run_warp_warmup(dry_run=args.dry_run)

    if args.suite in ("all", "soccer"):
        soccer_jobs = build_soccer_jobs(
            seeds,
            resume_ckpt=args.soccer_resume_ckpt,
            warm_model=args.soccer_warm_model,
            dry_run=args.dry_run,
        )
        run_wave_parallel(
            "Soccer Stage 2 Wave",
            soccer_jobs,
            concurrency=args.concurrency,
            dry_run=args.dry_run,
        )

    if args.suite in ("all", "pole"):
        warm_ckpt = args.pole_warm_ckpt
        warm_placeholder: str | None = None
        if warm_ckpt is None:
            fast_job = build_pole_fast_anchor_job(dry_run=args.dry_run)
            fast_runs = run_wave_parallel(
                "Pole Stage 2 Wave A (Fast Anchor -> warmup_2000.pt)",
                [fast_job],
                concurrency=1,
                dry_run=args.dry_run,
            )
            if args.dry_run:
                warm_placeholder = "logs/q1-pole-weaving-s2-fast-anchor-seed0/<run_dir>/warmup_2000.pt"
            else:
                run_dir = fast_runs[fast_job.name]
                candidate = run_dir / "warmup_2000.pt"
                warm_ckpt = candidate if candidate.is_file() else select_pole_checkpoint(run_dir)
                print(f"[pole-warm] Using Wave A checkpoint for Wave B: {rel_to_repo(warm_ckpt)}", flush=True)
        else:
            if not args.dry_run and not warm_ckpt.is_file():
                raise FileNotFoundError(f"--pole-warm-ckpt not found: {warm_ckpt}")

        wave_b_jobs = build_pole_wave_b_jobs(
            seeds,
            warm_ckpt=warm_ckpt,
            warm_ckpt_placeholder=warm_placeholder,
            dry_run=args.dry_run,
        )
        run_wave_parallel(
            "Pole Stage 2 Wave B (Anti-Drift & Robust-Push)",
            wave_b_jobs,
            concurrency=args.concurrency,
            dry_run=args.dry_run,
        )

    if args.suite in ("all", "stress"):
        run_stress_wave(
            pole_baseline_ckpt=args.pole_baseline_ckpt,
            seeds=seeds,
            dry_run=args.dry_run,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
