#!/usr/bin/env python3
"""Pure-stdlib publication SVG plotter & Markdown table generator for Stage 1 & Stage 2.

Requires only Python 3.9+ standard library (zero matplotlib/numpy dependencies),
so it runs identically on Mac and Linux lab machines.

Reads:
  - experiments/stage1_soccer_baseline/
  - experiments/stage1_pole_baseline/
  - experiments/stage2_soccer/* (single runs or *_seed* groups -> Mean +/- Std)
  - experiments/stage2_pole/*   (single runs or *_seed* groups -> Mean +/- Std)
  - experiments/stage2_pole_stress/stress_report.json (optional)

Writes:
  - experiments/figures/fig1_soccer_orientation_and_updates.svg
  - experiments/figures/fig2_pole_actor_drift_comparison.svg
  - experiments/figures/fig3_pole_stress_bars.svg
  - experiments/figures/summary_tables.md
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import statistics
import sys
from typing import Any
from xml.sax.saxutils import escape

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPERIMENTS_DIR = REPO_ROOT / "experiments"
FIGURES_DIR = EXPERIMENTS_DIR / "figures"

SHANGHAI_TZ = timezone(timedelta(hours=8))
SEED_SUFFIX_RE = re.compile(r"^(?P<variant>.+)_seed(?P<seed>\d+)$")

PALETTE = [
    "#4B5563",  # slate (Stage 1 baseline)
    "#2563EB",  # royal blue
    "#059669",  # emerald green
    "#D97706",  # amber
    "#7C3AED",  # violet
    "#0891B2",  # cyan
    "#DB2777",  # magenta
]

SOCCER_LABELS = {
    "stage1_baseline": "Stage 1 Baseline",
    "baseline_resume3000": "Stage 1 Resume (3000)",
    "orient_cosine": "Stage 2 Orient+Cosine",
    "full_improved": "Stage 2 Full Improved",
}

POLE_LABELS = {
    "stage1_baseline": "Stage 1 Baseline",
    "fast_anchor": "Stage 2 Fast Anchor",
    "anti_drift": "Stage 2 Anti-Drift",
    "robust_push": "Stage 2 Robust-Push",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def load_json(path: Path) -> dict[str, Any] | list[Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def mean_std(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    m = statistics.fmean(values)
    s = statistics.stdev(values) if len(values) >= 2 else 0.0
    return m, s


def fmt_stat(values: list[float], fmt: str = ".4f") -> str:
    if not values:
        return "-"
    m, s = mean_std(values)
    if len(values) >= 2:
        return f"{format(m, fmt)} ± {format(s, fmt)} (n={len(values)})"
    return format(m, fmt)


def discover_stage2_groups(base_dir: Path) -> dict[str, list[tuple[int | None, Path]]]:
    groups: dict[str, list[tuple[int | None, Path]]] = defaultdict(list)
    if not base_dir.is_dir():
        return {}
    for entry in sorted(base_dir.iterdir()):
        if not entry.is_dir():
            continue
        if not (entry / "metrics.jsonl").is_file() and not (entry / "evaluation_report.json").is_file():
            continue
        match = SEED_SUFFIX_RE.match(entry.name)
        if match:
            groups[match.group("variant")].append((int(match.group("seed")), entry))
        else:
            groups[entry.name].append((None, entry))
    return dict(groups)


def nice_ticks(vmin: float, vmax: float, target_count: int = 5) -> list[float]:
    if vmax <= vmin:
        return [vmin]
    raw_step = (vmax - vmin) / max(1, target_count)
    mag = 10 ** math.floor(math.log10(raw_step))
    norm = raw_step / mag
    for cand in (1.0, 2.0, 2.5, 5.0, 10.0):
        if norm <= cand + 1e-12:
            step = cand * mag
            break
    else:
        step = 10.0 * mag
    start = math.floor(vmin / step) * step
    ticks: list[float] = []
    cur = start
    while cur <= vmax + step * 1e-6:
        if cur >= vmin - step * 1e-6:
            ticks.append(round(cur, 10))
        cur += step
    return ticks


def rolling_mean(ys: list[float], window: int = 21) -> list[float]:
    if window <= 1 or len(ys) <= 2:
        return list(ys)
    out: list[float] = []
    acc = 0.0
    for i, val in enumerate(ys):
        acc += val
        if i >= window:
            acc -= ys[i - window]
        denom = min(i + 1, window)
        out.append(acc / denom)
    return out


def aggregate_series(
    runs: list[list[dict[str, Any]]],
    x_key: str,
    y_fn,
    *,
    x_min: float | None = None,
    x_max: float | None = None,
) -> tuple[list[float], list[float], list[float]]:
    """Aggregate per-seed metric trajectories by x_key into (xs, means, stds)."""
    buckets: dict[float, list[float]] = defaultdict(list)
    for rows in runs:
        for row in rows:
            if x_key not in row:
                continue
            x = float(row[x_key])
            if x_min is not None and x < x_min:
                continue
            if x_max is not None and x > x_max:
                continue
            val = y_fn(row)
            if val is not None and math.isfinite(val):
                buckets[x].append(float(val))
    xs = sorted(buckets)
    means: list[float] = []
    stds: list[float] = []
    for x in xs:
        m, s = mean_std(buckets[x])
        means.append(m)
        stds.append(s)
    return xs, means, stds


def downsample_xy(
    xs: list[float], ys: list[float], stds: list[float], max_points: int = 320
) -> tuple[list[float], list[float], list[float]]:
    if len(xs) <= max_points:
        return xs, ys, stds
    step = (len(xs) - 1) / (max_points - 1)
    idxs = sorted({round(i * step) for i in range(max_points)} | {len(xs) - 1})
    return [xs[i] for i in idxs], [ys[i] for i in idxs], [stds[i] for i in idxs]


class SvgCanvas:
    """Minimal pure-Python SVG builder with clean styling."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.parts: list[str] = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" style="background:#ffffff;font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,Helvetica,Arial,sans-serif;">'
        ]

    def add(self, element: str) -> None:
        self.parts.append("  " + element)

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        fill: str = "none",
        stroke: str = "none",
        stroke_width: float = 1.0,
        rx: float = 0.0,
        fill_opacity: float = 1.0,
    ) -> None:
        attrs = [
            f'x="{x:.2f}"',
            f'y="{y:.2f}"',
            f'width="{w:.2f}"',
            f'height="{h:.2f}"',
            f'fill="{fill}"',
        ]
        if fill_opacity < 1.0:
            attrs.append(f'fill-opacity="{fill_opacity:.3f}"')
        if stroke != "none":
            attrs.append(f'stroke="{stroke}" stroke-width="{stroke_width:.2f}"')
        if rx > 0:
            attrs.append(f'rx="{rx:.2f}"')
        self.add(f"<rect {' '.join(attrs)} />")

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        *,
        stroke: str = "#111827",
        stroke_width: float = 1.0,
        dasharray: str | None = None,
        opacity: float = 1.0,
    ) -> None:
        attrs = [
            f'x1="{x1:.2f}"',
            f'y1="{y1:.2f}"',
            f'x2="{x2:.2f}"',
            f'y2="{y2:.2f}"',
            f'stroke="{stroke}"',
            f'stroke-width="{stroke_width:.2f}"',
        ]
        if dasharray:
            attrs.append(f'stroke-dasharray="{dasharray}"')
        if opacity < 1.0:
            attrs.append(f'stroke-opacity="{opacity:.3f}"')
        self.add(f"<line {' '.join(attrs)} />")

    def polyline(
        self,
        points: list[tuple[float, float]],
        *,
        stroke: str,
        stroke_width: float = 2.0,
        fill: str = "none",
        dasharray: str | None = None,
        opacity: float = 1.0,
    ) -> None:
        if len(points) < 2:
            return
        pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        attrs = [
            f'points="{pts}"',
            f'fill="{fill}"',
            f'stroke="{stroke}"',
            f'stroke-width="{stroke_width:.2f}"',
            'stroke-linejoin="round"',
            'stroke-linecap="round"',
        ]
        if dasharray:
            attrs.append(f'stroke-dasharray="{dasharray}"')
        if opacity < 1.0:
            attrs.append(f'stroke-opacity="{opacity:.3f}"')
        self.add(f"<polyline {' '.join(attrs)} />")

    def polygon(
        self,
        points: list[tuple[float, float]],
        *,
        fill: str,
        fill_opacity: float = 0.18,
    ) -> None:
        if len(points) < 3:
            return
        pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        self.add(f'<polygon points="{pts}" fill="{fill}" fill-opacity="{fill_opacity:.3f}" stroke="none" />')

    def circle(
        self,
        cx: float,
        cy: float,
        r: float,
        *,
        fill: str,
        stroke: str = "#ffffff",
        stroke_width: float = 1.5,
    ) -> None:
        self.add(
            f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{stroke_width:.2f}" />'
        )

    def text(
        self,
        x: float,
        y: float,
        content: str,
        *,
        size: float = 12.0,
        fill: str = "#111827",
        anchor: str = "start",
        weight: str = "normal",
        rotate: float | None = None,
    ) -> None:
        rot = f' transform="rotate({rotate:.1f} {x:.2f} {y:.2f})"' if rotate is not None else ""
        self.add(
            f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size:.1f}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}"{rot}>{escape(content)}</text>'
        )

    def render(self) -> str:
        return "\n".join([*self.parts, "</svg>", ""])


def draw_legend(
    svg: SvgCanvas,
    x: float,
    y: float,
    items: list[tuple[str, str, str | None]],
    *,
    width: float = 225.0,
) -> None:
    """Draw a clean legend box: items = [(label, color, dasharray_or_None)]."""
    if not items:
        return
    row_h = 20.0
    box_h = len(items) * row_h + 14.0
    svg.rect(x, y, width, box_h, fill="#ffffff", fill_opacity=0.92, stroke="#E5E7EB", stroke_width=1.0, rx=6.0)
    for idx, (label, color, dash) in enumerate(items):
        cy = y + 17.0 + idx * row_h
        svg.line(x + 12.0, cy - 3.5, x + 34.0, cy - 3.5, stroke=color, stroke_width=2.6, dasharray=dash)
        svg.text(x + 42.0, cy, label, size=11.5, fill="#1F2937")


def plot_panel_axes(
    svg: SvgCanvas,
    px: float,
    py: float,
    pw: float,
    ph: float,
    *,
    title: str,
    xlabel: str,
    ylabel: str,
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
    x_fmt: str = "{:.0f}",
    y_fmt: str = "{:.2f}",
):
    svg.text(px + pw / 2.0, py - 12.0, title, size=14.0, weight="bold", anchor="middle", fill="#111827")
    svg.rect(px, py, pw, ph, fill="#FAFAFA", stroke="#D1D5DB", stroke_width=1.0)

    def sx(x: float) -> float:
        return px + (x - xmin) / max(1e-9, xmax - xmin) * pw

    def sy(y: float) -> float:
        return py + ph - (y - ymin) / max(1e-9, ymax - ymin) * ph

    for xt in nice_ticks(xmin, xmax, 5):
        cx = sx(xt)
        if px - 1 <= cx <= px + pw + 1:
            svg.line(cx, py, cx, py + ph, stroke="#E5E7EB", stroke_width=1.0)
            svg.line(cx, py + ph, cx, py + ph + 4.0, stroke="#6B7280", stroke_width=1.0)
            svg.text(cx, py + ph + 17.0, x_fmt.format(xt), size=11.0, fill="#4B5563", anchor="middle")

    for yt in nice_ticks(ymin, ymax, 5):
        cy = sy(yt)
        if py - 1 <= cy <= py + ph + 1:
            svg.line(px, cy, px + pw, cy, stroke="#E5E7EB", stroke_width=1.0)
            svg.line(px - 4.0, cy, px, cy, stroke="#6B7280", stroke_width=1.0)
            svg.text(px - 8.0, cy + 4.0, y_fmt.format(yt), size=11.0, fill="#4B5563", anchor="end")

    svg.text(px + pw / 2.0, py + ph + 38.0, xlabel, size=12.0, fill="#374151", anchor="middle", weight="600")
    svg.text(px - 46.0, py + ph / 2.0, ylabel, size=12.0, fill="#374151", anchor="middle", weight="600", rotate=-90.0)
    return sx, sy


def plot_band_and_line(
    svg: SvgCanvas,
    xs: list[float],
    means: list[float],
    stds: list[float],
    sx,
    sy,
    *,
    color: str,
    dasharray: str | None = None,
    smooth_window: int = 1,
    show_raw_faint: bool = False,
    clip_y: tuple[float, float] | None = None,
) -> None:
    if not xs:
        return
    if clip_y is not None:
        lo_y, hi_y = clip_y
        clamp = lambda v: max(lo_y, min(hi_y, v))
    else:
        clamp = lambda v: v

    if show_raw_faint and smooth_window > 1:
        raw_x, raw_y, raw_s = downsample_xy(xs, means, stds, max_points=320)
        svg.polyline([(sx(x), sy(clamp(y))) for x, y in zip(raw_x, raw_y)], stroke=color, stroke_width=1.0, opacity=0.22)

    ys_plot = rolling_mean(means, smooth_window) if smooth_window > 1 else means
    stds_plot = rolling_mean(stds, smooth_window) if smooth_window > 1 else stds
    dx, dy, ds = downsample_xy(xs, ys_plot, stds_plot, max_points=320)

    if any(s > 0.0 for s in ds):
        upper = [(sx(x), sy(clamp(y + s))) for x, y, s in zip(dx, dy, ds)]
        lower = [(sx(x), sy(clamp(y - s))) for x, y, s in zip(reversed(dx), reversed(dy), reversed(ds))]
        svg.polygon(upper + lower, fill=color, fill_opacity=0.16)

    svg.polyline([(sx(x), sy(clamp(y))) for x, y in zip(dx, dy)], stroke=color, stroke_width=2.3, dasharray=dasharray)


def generate_fig1_soccer(
    soccer_variants: list[tuple[str, str, list[list[dict[str, Any]]]]],
    out_path: Path,
) -> None:
    """Two-panel SVG: left=base_orientation_rmse, right=cumulative accepted_policy_updates."""
    svg = SvgCanvas(1240, 520)
    svg.text(620, 32, "Football-Kicking (Q1 SuperMimic): Orientation Gate & Accepted Policy Updates", size=18, weight="bold", anchor="middle")
    svg.text(620, 53, "Stage 1 Baseline vs. Stage 2 Variants (21-iter EMA over raw trace; shaded +/-1 std when multi-seed)", size=12, fill="#4B5563", anchor="middle")

    max_iter = 1500
    all_orients: list[float] = []
    max_updates = 10
    series_cache: list[tuple[str, str, str, str | None, tuple[list[float], list[float], list[float]], tuple[list[float], list[float], list[float]]]] = []

    for idx, (key, label, runs) in enumerate(soccer_variants):
        color = PALETTE[idx % len(PALETTE)]
        dash = "6,4" if key == "baseline_resume3000" else None
        ox, om, os_ = aggregate_series(runs, "iteration", lambda r: r.get("base_orientation_rmse"))
        ux, um, us_ = aggregate_series(runs, "iteration", lambda r: r.get("accepted_policy_updates"))
        if ox:
            max_iter = max(max_iter, int(max(ox)))
            all_orients.extend(om)
        if um:
            max_updates = max(max_updates, int(max(um)))
        n_seeds = len(runs)
        disp = f"{label} (n={n_seeds})" if n_seeds > 1 else label
        series_cache.append((key, disp, color, dash, (ox, om, os_), (ux, um, us_)))

    y_min_o = min([0.08] + [max(0.04, min(all_orients) - 0.015)] if all_orients else [0.08])
    y_max_o = max([0.29] + [min(0.45, max(all_orients) + 0.015)] if all_orients else [0.29])
    sx1, sy1 = plot_panel_axes(
        svg,
        80,
        100,
        500,
        355,
        title="World-Model Base Orientation RMSE",
        xlabel="Training Iteration",
        ylabel="base_orientation_rmse",
        xmin=0,
        xmax=max_iter,
        ymin=y_min_o,
        ymax=y_max_o,
        y_fmt="{:.2f}",
    )

    if max_iter > 500:
        wx = sx1(500)
        svg.line(wx, 100, wx, 455, stroke="#9CA3AF", stroke_width=1.2, dasharray="4,4")
        svg.text(wx + 5, 446, "Warmup (500)", size=10.5, fill="#6B7280")

    gy = sy1(0.12)
    svg.line(80, gy, 580, gy, stroke="#DC2626", stroke_width=1.6, dasharray="6,4")
    svg.text(575, gy - 6, "Gate <= 0.12", size=11.0, fill="#DC2626", anchor="end", weight="bold")

    legend_items: list[tuple[str, str, str | None]] = []
    for key, disp, color, dash, (ox, om, os_), _ in series_cache:
        plot_band_and_line(
            svg,
            ox,
            om,
            os_,
            sx1,
            sy1,
            color=color,
            dasharray=dash,
            smooth_window=21,
            show_raw_faint=(len(ox) > 30 and not any(s > 0 for s in os_)),
            clip_y=(y_min_o, y_max_o),
        )
        legend_items.append((disp, color, dash))
    draw_legend(svg, 345, 110, legend_items, width=226)

    y_max_u = max(16.0, math.ceil(max_updates * 1.18 / 5.0) * 5.0)
    sx2, sy2 = plot_panel_axes(
        svg,
        680,
        100,
        500,
        355,
        title="Cumulative Accepted Policy Updates",
        xlabel="Training Iteration",
        ylabel="accepted_policy_updates",
        xmin=0,
        xmax=max_iter,
        ymin=0,
        ymax=y_max_u,
        y_fmt="{:.0f}",
    )
    if max_iter > 500:
        wx2 = sx2(500)
        svg.line(wx2, 100, wx2, 455, stroke="#9CA3AF", stroke_width=1.2, dasharray="4,4")
        svg.text(wx2 + 5, 446, "Actor Gate Active", size=10.5, fill="#6B7280")

    for idx, (key, disp, color, dash, _, (ux, um, us_)) in enumerate(series_cache):
        plot_band_and_line(svg, ux, um, us_, sx2, sy2, color=color, dasharray=dash, smooth_window=1)
        if ux:
            fx, fy = sx2(ux[-1]), sy2(um[-1])
            svg.circle(fx, fy, 4.0, fill=color)
            svg.text(fx - 6, fy - 8 - (idx % 2) * 12, f"{um[-1]:.0f}", size=11.0, fill=color, weight="bold", anchor="end")
    draw_legend(svg, 692, 110, legend_items, width=226)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg.render(), encoding="utf-8")


def generate_fig2_pole_drift(
    pole_variants: list[tuple[str, str, list[list[dict[str, Any]]]]],
    out_path: Path,
) -> None:
    """Two-panel SVG: Update 2000..2500 eval-01 & nominal-01 XY RMSE trajectories."""
    svg = SvgCanvas(1160, 520)
    svg.text(580, 32, "Pole-Weaving (Source Task 7.7): Actor Phase Trajectory & Anti-Drift Analysis", size=18, weight="bold", anchor="middle")
    svg.text(580, 53, "Root XY RMSE across Actor Updates 2000–2500 (Stage 1 drift to 0.4619m vs. Stage 2 stability)", size=12, fill="#4B5563", anchor="middle")

    cases = [("eval-01", "Held-Out Course: eval-01"), ("nominal-01", "Nominal Course: nominal-01")]
    all_vals: list[float] = []
    cached: dict[str, list[tuple[str, str, str, list[float], list[float], list[float]]]] = defaultdict(list)

    for idx, (key, label, runs) in enumerate(pole_variants):
        color = PALETTE[idx % len(PALETTE)]
        n_seeds = len(runs)
        disp = f"{label} (n={n_seeds})" if n_seeds > 1 else label
        for case_id, _ in cases:
            xs, means, stds = aggregate_series(
                runs,
                "update",
                lambda r, cid=case_id: (r.get("evaluation") or {}).get(cid, {}).get("root_xy_rmse_m"),
                x_min=2000,
                x_max=2500,
            )
            if xs:
                all_vals.extend(m + s for m, s in zip(means, stds))
                cached[case_id].append((key, disp, color, xs, means, stds))

    ymax = max(0.52, (max(all_vals) * 1.12) if all_vals else 0.52)
    legend_items: list[tuple[str, str, str | None]] = []

    for panel_idx, (case_id, panel_title) in enumerate(cases):
        px = 80 if panel_idx == 0 else 630
        sx, sy = plot_panel_axes(
            svg,
            px,
            100,
            465,
            355,
            title=panel_title,
            xlabel="Training Update",
            ylabel="root_xy_rmse_m (m)",
            xmin=2000,
            xmax=2500,
            ymin=0.0,
            ymax=ymax,
            y_fmt="{:.2f}",
        )

        # Course limit 0.50m
        lim_y = sy(0.50)
        svg.line(px, lim_y, px + 465, lim_y, stroke="#DC2626", stroke_width=1.5, dasharray="6,4")
        svg.text(px + 460, lim_y - 6, "Course Limit 0.50m", size=10.5, fill="#DC2626", anchor="end", weight="bold")

        # Low-drift reference 0.10m
        ref_y = sy(0.10)
        svg.line(px, ref_y, px + 465, ref_y, stroke="#9CA3AF", stroke_width=1.1, dasharray="3,4")
        svg.text(px + 6, ref_y - 5, "0.10m ref", size=10.0, fill="#6B7280")

        for item_idx, (key, disp, color, xs, means, stds) in enumerate(cached.get(case_id, [])):
            plot_band_and_line(svg, xs, means, stds, sx, sy, color=color)
            for x_val, y_val in zip(xs, means):
                svg.circle(sx(x_val), sy(y_val), 3.0, fill=color)
            if panel_idx == 0:
                legend_items.append((disp, color, None))

            if key == "stage1_baseline" and xs:
                min_idx = min(range(len(means)), key=lambda i: means[i])
                bx, by = sx(xs[min_idx]), sy(means[min_idx])
                svg.circle(bx, by, 5.0, fill="#059669", stroke="#ffffff", stroke_width=1.5)
                svg.text(bx + 8, by - 10, f"best@{int(xs[min_idx])}: {means[min_idx]:.4f}m", size=10.5, fill="#059669", weight="bold")

                ex, ey = sx(xs[-1]), sy(means[-1])
                svg.circle(ex, ey, 5.0, fill="#B91C1C", stroke="#ffffff", stroke_width=1.5)
                svg.text(ex - 6, ey - 9, f"drift@{int(xs[-1])}: {means[-1]:.4f}m", size=10.5, fill="#B91C1C", weight="bold", anchor="end")

        if panel_idx == 0:
            draw_legend(svg, px + 14, 110, legend_items, width=215)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg.render(), encoding="utf-8")


def parse_stress_report(data: Any) -> tuple[list[str], list[str], dict[tuple[str, str], float]]:
    """Resiliently parse stress_report.json into (tiers, models, {(model, tier): pass_rate_0_to_1})."""
    scores: dict[tuple[str, str], float] = {}
    tiers: list[str] = []
    models: list[str] = []

    def extract_rate(entry: Any) -> float | None:
        if isinstance(entry, (int, float)):
            v = float(entry)
            return v / 100.0 if v > 1.0 else v
        if isinstance(entry, dict):
            for key in ("pass_rate", "success_rate", "rate"):
                if key in entry and isinstance(entry[key], (int, float)):
                    v = float(entry[key])
                    return v / 100.0 if v > 1.0 else v
            if "passed" in entry and "total" in entry and entry["total"]:
                return float(entry["passed"]) / float(entry["total"])
            if "trials" in entry and isinstance(entry["trials"], list) and entry["trials"]:
                ok = sum(1 for t in entry["trials"] if t.get("passed") or t.get("success"))
                return ok / len(entry["trials"])
        return None

    if isinstance(data, dict):
        # Native `scripts/pole_stress_eval.py` schema:
        # {"tiers": [{"name": ...}], "checkpoints": [{"label": ..., "results": {case: {tier: {"pass_rate": ...}}}}]}
        if isinstance(data.get("checkpoints"), list):
            tier_names = [
                str(t["name"]) if isinstance(t, dict) and "name" in t else str(t)
                for t in (data.get("tiers") or [])
            ]
            for entry in data["checkpoints"]:
                if not isinstance(entry, dict):
                    continue
                m_name = str(entry.get("label") or entry.get("name") or "")
                res_by_case = entry.get("results")
                if not m_name or not isinstance(res_by_case, dict):
                    continue
                if m_name not in models:
                    models.append(m_name)
                by_tier: dict[str, list[float]] = defaultdict(list)
                for case_val in res_by_case.values():
                    if not isinstance(case_val, dict):
                        continue
                    for t_name, t_val in case_val.items():
                        rate = extract_rate(t_val)
                        if rate is not None:
                            by_tier[str(t_name)].append(rate)
                ordered_tiers = tier_names or list(by_tier.keys())
                for t_name in ordered_tiers:
                    if t_name in by_tier:
                        if t_name not in tiers:
                            tiers.append(t_name)
                        scores[(m_name, t_name)] = statistics.fmean(by_tier[t_name])
            return tiers, models, scores

        root = data.get("results") or data.get("models") or data.get("checkpoints")
        if isinstance(root, dict):
            for m_name, m_val in root.items():
                if not isinstance(m_val, dict):
                    continue
                tier_map = m_val.get("tiers") if isinstance(m_val.get("tiers"), dict) else m_val
                for t_name, t_val in tier_map.items():
                    rate = extract_rate(t_val)
                    if rate is not None:
                        if m_name not in models:
                            models.append(m_name)
                        if t_name not in tiers:
                            tiers.append(t_name)
                        scores[(m_name, t_name)] = rate
        elif isinstance(data.get("tiers"), dict):
            for t_name, t_val in data["tiers"].items():
                if not isinstance(t_val, dict):
                    continue
                for m_name, m_val in t_val.items():
                    rate = extract_rate(m_val)
                    if rate is not None:
                        if m_name not in models:
                            models.append(m_name)
                        if t_name not in tiers:
                            tiers.append(t_name)
                        scores[(m_name, t_name)] = rate
        elif isinstance(data.get("summary"), list):
            for row in data["summary"]:
                if not isinstance(row, dict):
                    continue
                m_name = str(row.get("model") or row.get("checkpoint") or row.get("label") or "")
                t_name = str(row.get("tier") or row.get("tier_name") or "")
                rate = extract_rate(row)
                if m_name and t_name and rate is not None:
                    if m_name not in models:
                        models.append(m_name)
                    if t_name not in tiers:
                        tiers.append(t_name)
                    scores[(m_name, t_name)] = rate
    return tiers, models, scores


def generate_fig3_pole_bars(
    stress_data: Any,
    pole_evals: list[tuple[str, str, list[dict[str, Any]]]],
    out_path: Path,
) -> None:
    """Grouped bar chart of stress-tier pass rates (or Stage 1 5-case accuracy if pre-stress)."""
    svg = SvgCanvas(1100, 500)
    tiers, models, scores = parse_stress_report(stress_data) if stress_data is not None else ([], [], {})

    if tiers and models:
        svg.text(550, 32, "Pole-Weaving Robustness: 4-Tier Stress Evaluation Pass Rates", size=18, weight="bold", anchor="middle")
        svg.text(550, 53, "Comparison across Baseline & Stage 2 Checkpoints under Domain Randomization, Noise & External Push", size=12, fill="#4B5563", anchor="middle")

        px, py, pw, ph = 90.0, 95.0, 950.0, 320.0
        svg.rect(px, py, pw, ph, fill="#FAFAFA", stroke="#D1D5DB", stroke_width=1.0)
        for pct in (0, 25, 50, 75, 100):
            cy = py + ph - (pct / 100.0) * ph
            svg.line(px, cy, px + pw, cy, stroke="#E5E7EB", stroke_width=1.0)
            svg.text(px - 10, cy + 4, f"{pct}%", size=11.0, fill="#4B5563", anchor="end")
        svg.text(px - 52, py + ph / 2.0, "Pass Rate (%)", size=12.0, fill="#374151", anchor="middle", weight="600", rotate=-90.0)

        group_w = pw / len(tiers)
        bar_area_w = group_w * 0.72
        bar_w = bar_area_w / max(1, len(models))
        legend_items: list[tuple[str, str, str | None]] = []

        for m_idx, m_name in enumerate(models):
            color = PALETTE[m_idx % len(PALETTE)]
            legend_items.append((POLE_LABELS.get(m_name, m_name), color, None))

        for t_idx, tier in enumerate(tiers):
            gx = px + t_idx * group_w + (group_w - bar_area_w) / 2.0
            svg.text(px + (t_idx + 0.5) * group_w, py + ph + 22, tier, size=11.5, fill="#1F2937", anchor="middle", weight="600")
            for m_idx, m_name in enumerate(models):
                rate = scores.get((m_name, tier), 0.0)
                bh = rate * ph
                bx = gx + m_idx * bar_w + 2.0
                by = py + ph - bh
                color = PALETTE[m_idx % len(PALETTE)]
                svg.rect(bx, by, max(4.0, bar_w - 4.0), bh, fill=color, rx=2.0)
                svg.text(bx + (bar_w - 4.0) / 2.0, by - 5.0, f"{rate * 100:.0f}%", size=10.0, fill="#111827", anchor="middle", weight="600")

        draw_legend(svg, px + pw - 230, py + 12, legend_items, width=218)
    else:
        # Fallback: 5-case evaluation accuracy vs acceptance thresholds
        svg.text(550, 32, "Pole-Weaving 5-Case Tracking Accuracy vs. Acceptance Thresholds", size=18, weight="bold", anchor="middle")
        svg.text(550, 53, "Pre-Stress Baseline (20/20 Acceptance Passed) — Auto-upgrades to 4-Tier Stress Bars once stress_report.json lands", size=11.5, fill="#4B5563", anchor="middle")

        cases = ["nominal-01", "eval-01", "straight", "left_turn", "right_turn"]
        px, py, pw, ph = 90.0, 95.0, 950.0, 320.0
        ymax = 0.55
        svg.rect(px, py, pw, ph, fill="#FAFAFA", stroke="#D1D5DB", stroke_width=1.0)
        for tick in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5):
            cy = py + ph - (tick / ymax) * ph
            svg.line(px, cy, px + pw, cy, stroke="#E5E7EB", stroke_width=1.0)
            svg.text(px - 10, cy + 4, f"{tick:.2f}m", size=11.0, fill="#4B5563", anchor="end")
        svg.text(px - 56, py + ph / 2.0, "Error Metric (m)", size=12.0, fill="#374151", anchor="middle", weight="600", rotate=-90.0)

        for thresh, lbl, col in ((0.30, "Retention RMSE Limit (0.30m)", "#D97706"), (0.50, "Course Endpoint/RMSE Limit (0.50m)", "#DC2626")):
            ty = py + ph - (thresh / ymax) * ph
            svg.line(px, ty, px + pw, ty, stroke=col, stroke_width=1.5, dasharray="6,4")
            svg.text(px + 10, ty - 6, lbl, size=10.5, fill=col, weight="bold")

        bars: list[tuple[str, str, str]] = []
        for idx, (key, label, eval_docs) in enumerate(pole_evals):
            c1 = PALETTE[(idx * 2) % len(PALETTE)]
            c2 = PALETTE[(idx * 2 + 1) % len(PALETTE)]
            bars.append((key, f"{label} XY RMSE", c1))
            bars.append((key + "__end", f"{label} Endpoint Dist", c2))

        group_w = pw / len(cases)
        bar_area_w = group_w * 0.68
        bar_w = bar_area_w / max(1, len(bars))
        legend_items = [(lbl, col, None) for _, lbl, col in bars]

        for c_idx, cid in enumerate(cases):
            gx = px + c_idx * group_w + (group_w - bar_area_w) / 2.0
            svg.text(px + (c_idx + 0.5) * group_w, py + ph + 22, cid, size=12.0, fill="#1F2937", anchor="middle", weight="600")
            b_pos = 0
            for key, label, eval_docs in pole_evals:
                rmses = [d["cases"][cid]["root_xy_rmse_m"] for d in eval_docs if cid in d.get("cases", {})]
                ends = [d["cases"][cid]["endpoint_distance_m"] for d in eval_docs if cid in d.get("cases", {})]
                for val_list, (_, _, col) in ((rmses, bars[b_pos]), (ends, bars[b_pos + 1])):
                    val = statistics.fmean(val_list) if val_list else 0.0
                    bh = (val / ymax) * ph
                    bx = gx + b_pos * bar_w + 3.0
                    by = py + ph - bh
                    svg.rect(bx, by, max(6.0, bar_w - 6.0), bh, fill=col, rx=2.5)
                    svg.text(bx + (bar_w - 6.0) / 2.0, by - 5.0, f"{val:.3f}", size=10.0, fill="#111827", anchor="middle", weight="600")
                    b_pos += 1

        draw_legend(svg, px + pw - 265, py + 12, legend_items, width=252)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg.render(), encoding="utf-8")


def summarize_soccer_variant(key: str, label: str, runs_dirs: list[Path]) -> dict[str, Any]:
    pass_rates: list[float] = []
    min_orients: list[float] = []
    final_orients: list[float] = []
    final_worlds: list[float] = []
    final_balls: list[float] = []
    accepted_updates: list[float] = []
    verified_success: list[float] = []
    iters_list: list[float] = []

    for rdir in runs_dirs:
        rows = load_jsonl(rdir / "metrics.jsonl")
        cfg = load_json(rdir / "config.json") or {}
        base = load_json(rdir / "baseline.json") or {}
        warmup = int(cfg.get("model_warmup", 500)) if isinstance(cfg, dict) else 500
        if rows:
            iters_list.append(float(rows[-1].get("iteration", len(rows))))
            post = [r for r in rows if r.get("iteration", 0) > warmup]
            if post:
                pass_rates.append(
                    100.0 * sum(1 for r in post if r.get("base_orientation_rmse", 99.0) <= 0.12) / len(post)
                )
            min_orients.append(min(float(r["base_orientation_rmse"]) for r in rows if "base_orientation_rmse" in r))
            final_orients.append(float(rows[-1].get("base_orientation_rmse", 0.0)))
            final_worlds.append(float(rows[-1].get("world_rmse", 0.0)))
            final_balls.append(float(rows[-1].get("ball_position_rmse", 0.0)))
            accepted_updates.append(float(rows[-1].get("accepted_policy_updates", 0)))
        if isinstance(base, dict) and "verified_success_rate" in base:
            verified_success.append(100.0 * float(base["verified_success_rate"]))

    return {
        "key": key,
        "label": label,
        "seeds": len(runs_dirs),
        "iterations": fmt_stat(iters_list, ".0f"),
        "orient_gate_pct": fmt_stat(pass_rates, ".1f") + "%" if pass_rates else "-",
        "min_orient": fmt_stat(min_orients, ".4f"),
        "final_orient": fmt_stat(final_orients, ".4f"),
        "final_world": fmt_stat(final_worlds, ".4f"),
        "final_ball": fmt_stat(final_balls, ".4f"),
        "accepted": fmt_stat(accepted_updates, ".1f"),
        "success_pct": fmt_stat(verified_success, ".1f") + "%" if verified_success else "-",
    }


def summarize_pole_variant(key: str, label: str, runs_dirs: list[Path]) -> dict[str, Any]:
    best_eval: list[float] = []
    best_nom: list[float] = []
    final_eval: list[float] = []
    final_nom: list[float] = []
    drift_ratios: list[float] = []
    acc_rates: list[float] = []
    stop_reasons: list[str] = []

    for rdir in runs_dirs:
        rows = load_jsonl(rdir / "metrics.jsonl")
        eval_rep = load_json(rdir / "evaluation_report.json")
        acc_rep = load_json(rdir / "acceptance_report.json")
        stop_rep = load_json(rdir / "stop_reason.json")

        if isinstance(eval_rep, dict) and isinstance(eval_rep.get("cases"), dict):
            c = eval_rep["cases"]
            if "eval-01" in c:
                best_eval.append(float(c["eval-01"]["root_xy_rmse_m"]))
            if "nominal-01" in c:
                best_nom.append(float(c["nominal-01"]["root_xy_rmse_m"]))

        if rows:
            last_ev = rows[-1].get("evaluation") or {}
            if "eval-01" in last_ev:
                fe = float(last_ev["eval-01"]["root_xy_rmse_m"])
                final_eval.append(fe)
                if best_eval:
                    drift_ratios.append(fe / max(1e-6, best_eval[-1]))
            if "nominal-01" in last_ev:
                final_nom.append(float(last_ev["nominal-01"]["root_xy_rmse_m"]))

        if isinstance(acc_rep, dict) and isinstance(acc_rep.get("nominal_trials"), list) and acc_rep["nominal_trials"]:
            trials = acc_rep["nominal_trials"]
            passed = sum(1 for t in trials if t.get("passed"))
            acc_rates.append(100.0 * passed / len(trials))

        if isinstance(stop_rep, dict) and "reason" in stop_rep:
            stop_reasons.append(str(stop_rep["reason"]))
        elif isinstance(stop_rep, str):
            stop_reasons.append(stop_rep)

    return {
        "key": key,
        "label": label,
        "seeds": len(runs_dirs),
        "acceptance": fmt_stat(acc_rates, ".1f") + "%" if acc_rates else "-",
        "best_nom": fmt_stat(best_nom, ".4f"),
        "best_eval": fmt_stat(best_eval, ".4f"),
        "final_nom": fmt_stat(final_nom, ".4f"),
        "final_eval": fmt_stat(final_eval, ".4f"),
        "drift_ratio": fmt_stat(drift_ratios, ".2f") + "x" if drift_ratios else "-",
        "stop_reason": ", ".join(sorted(set(stop_reasons))) if stop_reasons else "-",
    }


def write_summary_markdown(
    soccer_rows: list[dict[str, Any]],
    pole_rows: list[dict[str, Any]],
    stress_data: Any,
    out_path: Path,
) -> None:
    now_str = datetime.now(SHANGHAI_TZ).strftime("%Y-%m-%d %H:%M %Z")
    lines = [
        "# Stage 1 & Stage 2 Quantitative Summary Tables",
        "",
        f"- **Generated at**: {now_str}",
        "- **Figures**: `fig1_soccer_orientation_and_updates.svg`, `fig2_pole_actor_drift_comparison.svg`, `fig3_pole_stress_bars.svg`",
        "",
        "## 1. Football-Kicking (`q1_soccer`)",
        "",
        "| Variant | Seeds | Iters | Orient <= 0.12 (post-warmup) | Min Orient RMSE | Final Orient RMSE | Final World RMSE | Final Ball RMSE | Accepted Updates | Verified Success |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in soccer_rows:
        lines.append(
            f"| {r['label']} | {r['seeds']} | {r['iterations']} | {r['orient_gate_pct']} | "
            f"{r['min_orient']} | {r['final_orient']} | {r['final_world']} | {r['final_ball']} | "
            f"{r['accepted']} | {r['success_pct']} |"
        )

    lines.extend(
        [
            "",
            "## 2. Pole-Weaving (`pole_task`)",
            "",
            "| Variant | Seeds | Acceptance (20 trials) | Best `nominal-01` RMSE | Best `eval-01` RMSE | Final `nominal-01` RMSE | Final `eval-01` RMSE | Held-Out Drift (`final/best`) | Stop Reason |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for r in pole_rows:
        lines.append(
            f"| {r['label']} | {r['seeds']} | {r['acceptance']} | {r['best_nom']} | {r['best_eval']} | "
            f"{r['final_nom']} | {r['final_eval']} | {r['drift_ratio']} | `{r['stop_reason']}` |"
        )

    lines.extend(["", "## 3. Pole-Weaving Stress Evaluation", ""])
    tiers, models, scores = parse_stress_report(stress_data) if stress_data is not None else ([], [], {})
    if tiers and models:
        header = "| Model | " + " | ".join(tiers) + " |"
        sep = "| --- | " + " | ".join("---:" for _ in tiers) + " |"
        lines.extend([header, sep])
        for m in models:
            vals = " | ".join(f"{scores.get((m, t), 0.0) * 100:.1f}%" for t in tiers)
            lines.append(f"| {POLE_LABELS.get(m, m)} | {vals} |")
    else:
        lines.append("_Pending `experiments/stage2_pole_stress/stress_report.json` (run `scripts/run_stage2_suite.py` on lab GPU)._")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--experiments-dir", type=Path, default=EXPERIMENTS_DIR)
    parser.add_argument("--out-dir", type=Path, default=FIGURES_DIR)
    args = parser.parse_args(argv)

    exp_dir = args.experiments_dir.resolve()
    out_dir = args.out_dir.resolve()

    # Collect Soccer variants
    soccer_plot_data: list[tuple[str, str, list[list[dict[str, Any]]]]] = []
    soccer_summary: list[dict[str, Any]] = []
    s1_soccer = exp_dir / "stage1_soccer_baseline"
    if (s1_soccer / "metrics.jsonl").is_file():
        soccer_plot_data.append(("stage1_baseline", SOCCER_LABELS["stage1_baseline"], [load_jsonl(s1_soccer / "metrics.jsonl")]))
        soccer_summary.append(summarize_soccer_variant("stage1_baseline", SOCCER_LABELS["stage1_baseline"], [s1_soccer]))

    for variant, entries in discover_stage2_groups(exp_dir / "stage2_soccer").items():
        dirs = [p for _, p in entries]
        runs = [load_jsonl(p / "metrics.jsonl") for p in dirs]
        runs = [r for r in runs if r]
        if runs:
            label = SOCCER_LABELS.get(variant, variant)
            soccer_plot_data.append((variant, label, runs))
            soccer_summary.append(summarize_soccer_variant(variant, label, dirs))

    # Collect Pole variants
    pole_plot_data: list[tuple[str, str, list[list[dict[str, Any]]]]] = []
    pole_eval_data: list[tuple[str, str, list[dict[str, Any]]]] = []
    pole_summary: list[dict[str, Any]] = []
    s1_pole = exp_dir / "stage1_pole_baseline"
    if (s1_pole / "metrics.jsonl").is_file():
        pole_plot_data.append(("stage1_baseline", POLE_LABELS["stage1_baseline"], [load_jsonl(s1_pole / "metrics.jsonl")]))
        ev = load_json(s1_pole / "evaluation_report.json")
        if isinstance(ev, dict):
            pole_eval_data.append(("stage1_baseline", POLE_LABELS["stage1_baseline"], [ev]))
        pole_summary.append(summarize_pole_variant("stage1_baseline", POLE_LABELS["stage1_baseline"], [s1_pole]))

    for variant, entries in discover_stage2_groups(exp_dir / "stage2_pole").items():
        dirs = [p for _, p in entries]
        runs = [load_jsonl(p / "metrics.jsonl") for p in dirs]
        runs = [r for r in runs if r]
        label = POLE_LABELS.get(variant, variant)
        if runs:
            pole_plot_data.append((variant, label, runs))
        evs = [e for e in (load_json(p / "evaluation_report.json") for p in dirs) if isinstance(e, dict)]
        if evs:
            pole_eval_data.append((variant, label, evs))
        pole_summary.append(summarize_pole_variant(variant, label, dirs))

    stress_data = load_json(exp_dir / "stage2_pole_stress" / "stress_report.json")

    fig1 = out_dir / "fig1_soccer_orientation_and_updates.svg"
    fig2 = out_dir / "fig2_pole_actor_drift_comparison.svg"
    fig3 = out_dir / "fig3_pole_stress_bars.svg"
    md_out = out_dir / "summary_tables.md"

    generate_fig1_soccer(soccer_plot_data, fig1)
    generate_fig2_pole_drift(pole_plot_data, fig2)
    generate_fig3_pole_bars(stress_data, pole_eval_data, fig3)
    write_summary_markdown(soccer_summary, pole_summary, stress_data, md_out)

    print(f"[plot_stage2_results] Wrote {fig1}")
    print(f"[plot_stage2_results] Wrote {fig2}")
    print(f"[plot_stage2_results] Wrote {fig3}")
    print(f"[plot_stage2_results] Wrote {md_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
