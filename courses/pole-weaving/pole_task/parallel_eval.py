"""Process-parallel fixed-seed pole evaluation (opt-in).

The training loop's periodic evaluation runs the five registered course cases one
after another on a single CPU chain, which costs ~1 minute per evaluation on the
lab machines and dominates wall time. This module fans the cases out over a small
persistent ``spawn`` process pool so several cases roll out at the same time.

Design notes
------------
* ``spawn`` (not fork) is mandatory: the parent owns a CUDA context, and forking
  after CUDA initialisation is what deadlocked the earlier in-training attempt.
* Every worker re-creates the robot, motion library and actor from the project
  configuration, so the pool is independent of the parent's live objects.
* The current actor weights are shipped as a ``state_dict`` on every evaluation,
  so no temporary checkpoint is written.
* Workers pin themselves to the E-cores by default: training occupies the
  P-cores, so evaluation runs on otherwise idle silicon.
* Results are identical to the serial path: same cases, same per-case seeds, same
  device, same rollout code.
"""

from __future__ import annotations

import multiprocessing as mp
import os
from pathlib import Path
import sys

_WORKER: dict = {}


def detect_e_cores() -> list[int]:
    """Return the low-clock (E-core) CPUs of a hybrid Intel CPU, else ``[]``."""
    base = Path("/sys/devices/system/cpu")
    freqs: dict[int, int] = {}
    for entry in base.glob("cpu[0-9]*"):
        cpu = int(entry.name[3:])
        try:
            freqs[cpu] = int((entry / "cpufreq/cpuinfo_max_freq").read_text())
        except (OSError, ValueError):
            continue
    if not freqs:
        return []
    fastest = max(freqs.values())
    return sorted(cpu for cpu, freq in freqs.items() if freq < fastest * 0.9)


def _init(config_path: str, ref_root: str, device: str, cores: list[int] | None) -> None:
    if cores:
        try:
            os.sched_setaffinity(0, set(cores))
        except OSError:
            pass
    import torch

    torch.set_num_threads(max(1, min(2, len(cores) if cores else 2)))

    from .models import build_source_models
    from .source_playback import load_course_bundle

    ref_dir = Path(ref_root) / f"w{os.getpid()}"
    ref_dir.mkdir(parents=True, exist_ok=True)
    robot, motions, cases, _config = load_course_bundle(
        Path(config_path), ref_dir / "references", device=device
    )
    actor, _, _ = build_source_models(robot)
    actor.to(device).eval()
    _WORKER.update(
        actor=actor,
        robot=robot,
        motions=motions,
        cases=cases,
        device=device,
        ref_dir=ref_dir,
    )


def _run_case(job: tuple[str, int, int, dict]) -> tuple[str, dict]:
    from .source_runtime import run_source_episode

    case_id, position, seed, state_dict = job
    actor = _WORKER["actor"]
    actor.load_state_dict(state_dict, strict=True)
    actor.eval()
    motions = _WORKER["motions"]
    case = _WORKER["cases"][case_id]
    by_id = {item.case_id: index for index, item in enumerate(motions.cases)}
    episode = run_source_episode(
        actor,
        _WORKER["robot"],
        motions,
        case,
        by_id[case_id],
        _WORKER["ref_dir"] / f"scene-{case_id}.xml",
        start_frame=0,
        seed=seed + position,
        device=_WORKER["device"],
        observation_noise=False,
        action_noise=0.0,
    )
    return case_id, episode.result


class ParallelEvaluator:
    """Persistent spawn pool that evaluates pole cases concurrently."""

    def __init__(
        self,
        *,
        config_path: Path,
        device: str,
        workers: int = 4,
        cores: list[int] | None = None,
        ref_root: Path,
    ) -> None:
        self.workers = max(2, int(workers))
        self.cores = cores if cores is not None else detect_e_cores()
        self._pool = mp.get_context("spawn").Pool(
            self.workers,
            initializer=_init,
            initargs=(str(config_path), str(ref_root), device, self.cores),
        )

    def evaluate(self, state_dict: dict, cases: list, *, seed: int) -> dict[str, dict]:
        jobs = [
            (case.case_id, position, seed, state_dict)
            for position, case in enumerate(cases)
        ]
        return dict(self._pool.map(_run_case, jobs))

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()
            self._pool.join()
            self._pool = None

    def __enter__(self) -> "ParallelEvaluator":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


__all__ = ["ParallelEvaluator", "detect_e_cores"]


if __name__ == "__main__":  # pragma: no cover - manual smoke entry point
    print("E-cores:", detect_e_cores(), file=sys.stderr)
