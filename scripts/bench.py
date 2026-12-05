"""Reproducible strategy, ablation, and execution benchmark."""

import cProfile
import csv
from copy import deepcopy
from dataclasses import asdict, dataclass
from html import escape
import io
import math
import os
import platform
from pathlib import Path
import pstats
import statistics
from time import perf_counter
from typing import Any

from src.backtest.event_loop import DemoMetrics, run_demo
from src.config import load_config, load_scenario
import yaml


CSV_FIELDS = (
    "scenario",
    "variant",
    "seed",
    "events",
    "pnl",
    "event_sharpe",
    "max_drawdown",
    "fill_rate",
    "agent_fills",
    "agent_volume",
    "spread_capture_pnl",
    "non_spread_pnl",
    "realized_pnl",
    "unrealized_pnl",
    "mean_inventory",
    "inventory_std_dev",
    "min_inventory",
    "max_inventory",
    "peak_agent_messages",
    "markout_1s",
    "markout_5s",
    "markout_30s",
)

BASELINE_VARIANTS = {"fixed_spread", "plain_as", "full_agent"}
ABLATION_VARIANTS = {
    "no_toxicity",
    "no_markouts",
    "no_microprice",
    "no_ladder",
    "no_skew",
}


@dataclass(frozen=True, slots=True)
class BenchmarkRow:
    scenario: str
    variant: str
    seed: int
    events: int
    pnl: float
    event_sharpe: float
    max_drawdown: float
    fill_rate: float
    agent_fills: int
    agent_volume: int
    spread_capture_pnl: float
    non_spread_pnl: float
    realized_pnl: float
    unrealized_pnl: float
    mean_inventory: float
    inventory_std_dev: float
    min_inventory: int
    max_inventory: int
    peak_agent_messages: int
    markout_1s: float | None
    markout_5s: float | None
    markout_30s: float | None


def _variant_config(base: dict[str, Any], variant: str) -> dict[str, Any]:
    config = deepcopy(base)
    if variant == "fixed_spread":
        config["strategy"]["model"] = "fixed_spread"
        config["response_ladder"]["enabled"] = False
    elif variant == "plain_as":
        config["strategy"]["model"] = "avellaneda_stoikov"
        config["response_ladder"]["enabled"] = False
    elif variant == "full_agent":
        config["strategy"]["model"] = "avellaneda_stoikov"
        config["response_ladder"]["enabled"] = True
    elif variant == "no_toxicity":
        config["response_ladder"]["toxicity_enabled"] = False
    elif variant == "no_markouts":
        config["signals"]["markout_enabled"] = False
    elif variant == "no_microprice":
        config["strategy"]["use_microprice"] = False
    elif variant == "no_ladder":
        config["response_ladder"]["enabled"] = False
    elif variant == "no_skew":
        config["response_ladder"]["max_skew_ticks"] = 0
    else:
        raise ValueError(f"Unknown benchmark variant: {variant}")
    return config


def _row(
    metrics: DemoMetrics,
    variant: str,
) -> BenchmarkRow:
    return BenchmarkRow(
        scenario=metrics.scenario,
        variant=variant,
        seed=metrics.seed,
        events=metrics.events,
        pnl=metrics.pnl,
        event_sharpe=metrics.event_sharpe,
        max_drawdown=metrics.max_drawdown,
        fill_rate=metrics.fill_rate,
        agent_fills=metrics.agent_fills,
        agent_volume=metrics.agent_volume,
        spread_capture_pnl=metrics.spread_capture_pnl,
        non_spread_pnl=metrics.non_spread_pnl,
        realized_pnl=metrics.realized_pnl,
        unrealized_pnl=metrics.unrealized_pnl,
        mean_inventory=metrics.mean_inventory,
        inventory_std_dev=metrics.inventory_std_dev,
        min_inventory=metrics.min_inventory,
        max_inventory=metrics.max_inventory,
        peak_agent_messages=metrics.peak_agent_messages,
        markout_1s=metrics.markout_averages["1s"],
        markout_5s=metrics.markout_averages["5s"],
        markout_30s=metrics.markout_averages["30s"],
    )


def _numeric_values(
    rows: list[BenchmarkRow],
    key: str,
) -> list[float]:
    return [
        float(getattr(row, key))
        for row in rows
        if isinstance(getattr(row, key), (int, float))
    ]


def _mean(values: list[float]) -> float | None:
    return statistics.mean(values) if values else None


def _confidence_interval(
    values: list[float],
    z_score: float,
) -> tuple[float, float, float] | None:
    if not values:
        return None
    average = statistics.mean(values)
    standard_error = (
        statistics.stdev(values) / math.sqrt(len(values))
        if len(values) > 1
        else 0.0
    )
    margin = z_score * standard_error
    return average, average - margin, average + margin


def _format_ci(values: list[float], z_score: float) -> str:
    interval = _confidence_interval(values, z_score)
    if interval is None:
        return "n/a"
    average, lower, upper = interval
    return f"{average:.2f} [{lower:.2f}, {upper:.2f}]"


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return ordered[index]


def _collect_runs(
    config: dict[str, Any],
    benchmark: dict[str, Any],
) -> tuple[
    list[BenchmarkRow],
    list[float],
    list[float],
]:
    seed_start = int(benchmark["seed_start"])
    seed_count = int(benchmark["seed_count"])
    events = int(benchmark["events_per_run"])
    scenarios = [str(value) for value in benchmark["scenarios"]]
    baselines = [str(value) for value in benchmark["baseline_variants"]]
    ablation_scenarios = [str(value) for value in benchmark["ablation_scenarios"]]
    ablations = [str(value) for value in benchmark["ablation_variants"]]
    if seed_count < 50:
        raise ValueError("M4 requires at least 50 seeds")
    if events <= 0 or not scenarios:
        raise ValueError("Benchmark events and scenarios must be non-empty")
    if float(benchmark["confidence_z_score"]) <= 0:
        raise ValueError("Confidence interval z-score must be positive")
    if not BASELINE_VARIANTS.issubset(baselines):
        raise ValueError("Baseline variants must include fixed_spread, plain_as, full_agent")
    if not ABLATION_VARIANTS.issubset(ablations):
        raise ValueError("Ablations must include all configured component removals")
    if not set(ablation_scenarios).issubset(scenarios):
        raise ValueError("Ablation scenarios must be included in the benchmark scenarios")

    rows: list[BenchmarkRow] = []
    quote_latencies_ms: list[float] = []
    full_agent_throughput: list[float] = []
    run_specs = [
        (scenario, variant)
        for scenario in scenarios
        for variant in baselines
    ] + [
        (scenario, variant)
        for scenario in ablation_scenarios
        for variant in ablations
    ]
    total_runs = len(run_specs) * seed_count
    completed = 0
    for scenario, variant in run_specs:
        variant_config = _variant_config(config, variant)
        for seed in range(seed_start, seed_start + seed_count):
            run_config = deepcopy(variant_config)
            run_config["seed"] = seed
            latency_samples: list[float] | None = (
                quote_latencies_ms if variant == "full_agent" else None
            )
            started = perf_counter()
            _, _, metrics = run_demo(
                run_config,
                events=events,
                scenario_name=scenario,
                quote_latency_samples_ms=latency_samples,
            )
            elapsed = max(perf_counter() - started, 1e-12)
            rows.append(_row(metrics, variant))
            if variant == "full_agent":
                full_agent_throughput.append(events / elapsed)
            completed += 1
            if completed % 100 == 0 or completed == total_runs:
                print(f"Benchmark runs: {completed}/{total_runs}")
    return rows, quote_latencies_ms, full_agent_throughput


def _group_rows(
    rows: list[BenchmarkRow],
    scenario: str,
    variant: str,
) -> list[BenchmarkRow]:
    return [
        row
        for row in rows
        if row.scenario == scenario and row.variant == variant
    ]


def _paired_deltas(
    rows: list[BenchmarkRow],
    scenario: str,
    treatment: str,
    control: str,
) -> list[float]:
    control_by_seed = {
        row.seed: row.pnl
        for row in _group_rows(rows, scenario, control)
    }
    return [
        row.pnl - control_by_seed[row.seed]
        for row in _group_rows(rows, scenario, treatment)
        if row.seed in control_by_seed
    ]


def _summary_table(
    rows: list[BenchmarkRow],
    scenarios: list[str],
    variants: list[str],
    z_score: float,
) -> str:
    lines = [
        "| Scenario | Variant | Seeds | Mean PnL (95% CI) | Event Sharpe* | "
        "Max DD | Fill rate | Spread capture | Non-spread PnL | "
        "Realized / unrealized | "
        "1s markout | Inventory mean ± SD | Inventory range |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for scenario in scenarios:
        for variant in variants:
            group = _group_rows(rows, scenario, variant)
            if not group:
                continue
            pnl = _numeric_values(group, "pnl")
            inventory_low = min(row.min_inventory for row in group)
            inventory_high = max(row.max_inventory for row in group)
            inventory_mean = _mean(_numeric_values(group, "mean_inventory"))
            inventory_std = _mean(_numeric_values(group, "inventory_std_dev"))
            markout = _mean(_numeric_values(group, "markout_1s"))
            lines.append(
                "| "
                + " | ".join(
                    (
                        scenario,
                        variant,
                        str(len(group)),
                        _format_ci(pnl, z_score),
                        f"{_mean(_numeric_values(group, 'event_sharpe')):.3f}",
                        f"{_mean(_numeric_values(group, 'max_drawdown')):.2f}",
                        f"{_mean(_numeric_values(group, 'fill_rate')):.3f}",
                        f"{_mean(_numeric_values(group, 'spread_capture_pnl')):.2f}",
                        f"{_mean(_numeric_values(group, 'non_spread_pnl')):.2f}",
                        f"{_mean(_numeric_values(group, 'realized_pnl')):.2f} / "
                        f"{_mean(_numeric_values(group, 'unrealized_pnl')):.2f}",
                        f"{markout:.3f}" if markout is not None else "n/a",
                        f"{inventory_mean:.2f} ± {inventory_std:.2f}",
                        f"{inventory_low} to {inventory_high}",
                    )
                )
                + " |"
            )
    return "\n".join(lines)


def _delta_table(
    rows: list[BenchmarkRow],
    scenarios: list[str],
    treatments: list[str],
    control: str,
    z_score: float,
) -> str:
    lines = [
        "| Scenario | Treatment vs " + control + " | Paired mean PnL delta (95% CI) | "
        "Positive seeds |",
        "|---|---|---:|---:|",
    ]
    for scenario in scenarios:
        for treatment in treatments:
            deltas = _paired_deltas(rows, scenario, treatment, control)
            if not deltas:
                continue
            lines.append(
                f"| {scenario} | {treatment} | {_format_ci(deltas, z_score)} "
                f"| {sum(delta > 0 for delta in deltas)}/{len(deltas)} |"
            )
    return "\n".join(lines)


def _write_svg(
    path: Path,
    rows: list[BenchmarkRow],
    scenarios: list[str],
    z_score: float,
) -> None:
    estimates = [
        (scenario, _confidence_interval(_paired_deltas(rows, scenario, "full_agent", "plain_as"), z_score))
        for scenario in scenarios
    ]
    estimates = [(name, values) for name, values in estimates if values is not None]
    all_bounds = [
        bound
        for _, values in estimates
        if values is not None
        for bound in values[1:]
    ]
    minimum = min(0.0, min(all_bounds, default=0.0))
    maximum = max(0.0, max(all_bounds, default=0.0))
    if minimum == maximum:
        maximum = minimum + 1.0
    width = 1000
    plot_left = 270
    plot_width = 680
    row_height = 42
    top = 60
    height = top + row_height * len(estimates) + 35

    def x_position(value: float) -> float:
        return plot_left + (value - minimum) / (maximum - minimum) * plot_width

    zero_x = x_position(0.0)
    axis_y = height - 38
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        '<style>text{font:14px Arial,sans-serif;fill:#1f2937}.axis{stroke:#64748b}'
        '.positive{fill:#16845b}.negative{fill:#c2413b}.ci{stroke:#111827;stroke-width:2}</style>',
        '<text x="20" y="28" font-size="18">Full agent minus plain AS: paired mean PnL '
        'delta and 95% CI</text>',
        f'<line class="axis" x1="{zero_x:.1f}" y1="{top - 12}" '
        f'x2="{zero_x:.1f}" y2="{axis_y}"/>',
        f'<line class="axis" x1="{plot_left}" y1="{axis_y}" '
        f'x2="{plot_left + plot_width}" y2="{axis_y}"/>',
    ]
    for tick in range(5):
        value = minimum + (maximum - minimum) * tick / 4
        x_tick = x_position(value)
        parts.extend(
            (
                f'<line class="axis" x1="{x_tick:.1f}" y1="{axis_y}" '
                f'x2="{x_tick:.1f}" y2="{axis_y + 5}"/>',
                f'<text x="{x_tick - 15:.1f}" y="{height - 8}">{value:.1f}</text>',
            )
        )
    for index, (scenario, interval) in enumerate(estimates):
        if interval is None:
            continue
        average, lower, upper = interval
        center = top + index * row_height + row_height / 2
        end_x = x_position(average)
        left_x = x_position(lower)
        right_x = x_position(upper)
        bar_x = min(zero_x, end_x)
        bar_width = max(1.0, abs(end_x - zero_x))
        color = "positive" if average >= 0 else "negative"
        parts.extend(
            (
                f'<text x="20" y="{center + 5:.1f}">{escape(scenario)}</text>',
                f'<rect class="{color}" x="{bar_x:.1f}" y="{center - 8:.1f}" '
                f'width="{bar_width:.1f}" height="16"/>',
                f'<line class="ci" x1="{left_x:.1f}" y1="{center:.1f}" '
                f'x2="{right_x:.1f}" y2="{center:.1f}"/>',
                f'<line class="ci" x1="{left_x:.1f}" y1="{center - 5:.1f}" '
                f'x2="{left_x:.1f}" y2="{center + 5:.1f}"/>',
                f'<line class="ci" x1="{right_x:.1f}" y1="{center - 5:.1f}" '
                f'x2="{right_x:.1f}" y2="{center + 5:.1f}"/>',
                f'<text x="{min(width - 95, max(10, end_x + 8)):.1f}" '
                f'y="{center + 5:.1f}">{average:.2f}</text>',
            )
        )
    parts.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def _profile_sample(
    config: dict[str, Any],
    scenario: str,
    events: int,
) -> str:
    profile = cProfile.Profile()
    profile.enable()
    run_demo(
        _variant_config(config, "full_agent"),
        events=events,
        scenario_name=scenario,
    )
    profile.disable()
    stream = io.StringIO()
    pstats.Stats(profile, stream=stream).strip_dirs().sort_stats("cumulative").print_stats(12)
    return stream.getvalue()


def _report(
    config: dict[str, Any],
    benchmark: dict[str, Any],
    rows: list[BenchmarkRow],
    quote_latencies_ms: list[float],
    full_agent_throughput: list[float],
    profile_output: str,
) -> str:
    scenarios = [str(value) for value in benchmark["scenarios"]]
    baselines = [str(value) for value in benchmark["baseline_variants"]]
    ablation_scenarios = [str(value) for value in benchmark["ablation_scenarios"]]
    ablations = [str(value) for value in benchmark["ablation_variants"]]
    z_score = float(benchmark["confidence_z_score"])
    p50 = _percentile(quote_latencies_ms, 0.50)
    p95 = _percentile(quote_latencies_ms, 0.95)
    p99 = _percentile(quote_latencies_ms, 0.99)
    throughput = _percentile(full_agent_throughput, 0.50)
    full_rows = [
        row for row in rows
        if row.variant == "full_agent"
    ]
    max_messages = max(
        (row.peak_agent_messages for row in full_rows),
        default=0,
    )
    hardware = (
        f"{platform.platform()}; {platform.processor() or platform.machine()}; "
        f"{platform.machine()}; {os.cpu_count()} logical CPUs"
    )
    config_sections = {
        key: config[key]
        for key in (
            "market",
            "risk",
            "strategy",
            "signals",
            "response_ladder",
            "simulation",
            "benchmark",
        )
    }
    config_yaml = yaml.safe_dump(config_sections, sort_keys=True).rstrip()
    scenario_yaml = "\n\n".join(
        f"### {scenario}\n\n```yaml\n"
        f"{yaml.safe_dump(load_scenario(scenario), sort_keys=True).rstrip()}\n```"
        for scenario in scenarios
    )
    informed_ci = _confidence_interval(
        _paired_deltas(rows, "informed_flow", "full_agent", "plain_as"),
        z_score,
    )
    if informed_ci is None:
        informed_interpretation = "No paired informed-flow results were produced."
    else:
        informed_mean, informed_low, informed_high = informed_ci
        if informed_low <= 0 <= informed_high:
            informed_conclusion = "includes zero; superiority over plain AS is not established"
        else:
            informed_conclusion = "excludes zero for this simulator sweep"
        informed_interpretation = (
            f"In informed flow, full-agent minus plain-AS mean PnL is "
            f"{informed_mean:.2f} with paired 95% CI [{informed_low:.2f}, "
            f"{informed_high:.2f}]. The interval {informed_conclusion}."
        )
    fixed_spread_wins: list[str] = []
    for scenario in scenarios:
        fixed_mean = _mean(
            _numeric_values(_group_rows(rows, scenario, "fixed_spread"), "pnl")
        )
        plain_mean = _mean(
            _numeric_values(_group_rows(rows, scenario, "plain_as"), "pnl")
        )
        full_mean = _mean(
            _numeric_values(_group_rows(rows, scenario, "full_agent"), "pnl")
        )
        if (
            fixed_mean is not None
            and plain_mean is not None
            and full_mean is not None
            and fixed_mean > max(plain_mean, full_mean)
        ):
            fixed_spread_wins.append(scenario)
    fixed_spread_interpretation = (
        "Fixed-spread mean PnL exceeds both AS variants in: "
        + ", ".join(fixed_spread_wins)
        + "."
        if fixed_spread_wins
        else "Fixed-spread did not exceed both AS variants in any tested scenario."
    )
    return "\n".join(
        (
            "# M4 Benchmark Results",
            "",
            f"Generated by `uv run python -m scripts.bench` with Python "
            f"{platform.python_version()}.",
            f"Hardware/runtime: {hardware}.",
            f"Seeds: {int(benchmark['seed_start'])}–"
            f"{int(benchmark['seed_start']) + int(benchmark['seed_count']) - 1}; "
            f"{int(benchmark['seed_count'])} paired seeds; "
            f"{int(benchmark['events_per_run'])} events per run.",
            f"Scenarios: {', '.join(scenarios)}.",
            "All strategies share each scenario/seed. Baseline PnL intervals are sample "
            "means across seeds; treatment deltas are paired by seed. Both use a normal "
            f"95% CI (z={z_score:g}); results are simulator-specific.",
            "",
            "## Baselines",
            "",
            _summary_table(rows, scenarios, baselines, z_score),
            "",
            "## Paired strategy deltas vs plain AS",
            "",
            _delta_table(rows, scenarios, ["full_agent", "fixed_spread"], "plain_as", z_score),
            "",
            informed_interpretation,
            fixed_spread_interpretation,
            "",
            "## Ablations",
            "",
            _delta_table(rows, ablation_scenarios, ablations, "full_agent", z_score),
            "",
            "The markout tracker is measurement-only in this strategy version; its ablation "
            "therefore preserves trading behavior and disables only markout observations.",
            "## Execution measurements",
            "",
            f"- Tick-to-quote wall latency (market message to risk-screened response): "
            f"p50 **{p50:.4f} ms**, "
            f"p95 **{p95:.4f} ms**, p99 **{p99:.4f} ms** across full-agent runs."
            if p50 is not None and p95 is not None and p99 is not None
            else "- Tick-to-quote latency: no samples collected.",
            f"- Full-agent throughput: median **{throughput:.1f} events/s** across measured runs."
            if throughput is not None
            else "- Full-agent throughput: no samples collected.",
            f"- Highest observed agent message-window occupancy: **{max_messages}**.",
            "- Event Sharpe is per-event and unannualized. Max drawdown is in account currency. "
            "Fill rate is unique filled agent orders divided by accepted agent submissions. "
            "Spread capture is execution edge versus the pre-trade midpoint; non-spread PnL "
            "is the residual, so the two sum to marked PnL.",
            "- Markout is volume-weighted from fill price to future midpoint at the configured "
            "horizons. Inventory mean/SD and range are measured over logical event endpoints.",
            "",
            "## Profile sample",
            "",
            "One isolated full-agent run was profiled with cProfile; no optimization was applied "
            "unless justified by this profile.",
            "",
            "```text",
            profile_output.rstrip(),
            "```",
            "",
            "Per-seed deterministic results are in `reports/m4_benchmark.csv`; the paired-PnL "
            "plot is `reports/m4_pnl_delta.svg`.",
            "",
            "## Configuration",
            "",
            "These are the effective defaults; scenario-specific flow settings follow.",
            "",
            "```yaml",
            config_yaml,
            "```",
            "",
            scenario_yaml,
            "",
        )
    )


def main() -> None:
    config = load_config()
    benchmark = config["benchmark"]
    rows, latencies, throughput = _collect_runs(config, benchmark)
    profile_scenario = str(benchmark["scenarios"][0])
    profile_output = _profile_sample(
        config,
        profile_scenario,
        int(benchmark["events_per_run"]),
    )

    csv_path = Path(str(benchmark["csv_report_path"]))
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)

    markdown_path = Path(str(benchmark["markdown_report_path"]))
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(
        _report(config, benchmark, rows, latencies, throughput, profile_output),
        encoding="utf-8",
    )
    _write_svg(
        Path(str(benchmark["svg_report_path"])),
        rows,
        [str(value) for value in benchmark["scenarios"]],
        float(benchmark["confidence_z_score"]),
    )
    print(f"Benchmark report: {markdown_path}")
    print(f"Per-seed CSV: {csv_path}")
    print(f"Paired-PnL plot: {benchmark['svg_report_path']}")


if __name__ == "__main__":
    main()
