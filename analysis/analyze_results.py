#!/usr/bin/env python3
"""Build reproducible processed data from the Capi and Brooks evidence archives."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import statistics
import tarfile
import tempfile
from collections import defaultdict
from pathlib import Path

import pandas as pd


SCRIPT_DIR = Path(__file__).resolve().parent
SOURCE_COMMIT = "54cdff6764b231fdb0a6e45c36c0cb8e7acf74ee"

ARCHITECTURES = {
    "capi": "POWER8 ppc64le",
    "brooks": "AMD EPYC x86-64",
}

CORE_EVENTS = {"cycles", "instructions", "branches", "branch-misses"}
CACHE_EVENTS = {"cache-references", "cache-misses"}
ALL_EVENTS = CORE_EVENTS | CACHE_EVENTS

STUDY_ORDER = {
    "baseline": 0,
    "working_set": 1,
    "compute_bitcount": 2,
    "compute_stringsearch": 3,
    "compute_fft_waves": 4,
    "compute_fft_length": 5,
}

STUDY_LABELS = {
    "baseline": "Baseline",
    "working_set": "Working Set",
    "compute_bitcount": "Compute Bitcount",
    "compute_stringsearch": "Compute String Search",
    "compute_fft_waves": "Compute FFT Waves",
    "compute_fft_length": "Compute FFT Length",
}

BENCHMARK_LABELS = {
    "bitcount": "Bitcount",
    "qsort": "Qsort",
    "jpeg": "JPEG",
    "stringsearch": "String Search",
    "fft": "FFT",
    "crc": "CRC",
}

BENCHMARK_ORDER = {
    "bitcount": 0,
    "qsort": 1,
    "jpeg": 2,
    "stringsearch": 3,
    "fft": 4,
    "crc": 5,
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def localize(root: Path, remote_path: str) -> Path:
    marker = "evidence/"
    position = remote_path.index(marker)
    path = (root / remote_path[position:]).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Evidence path escapes its archive: {remote_path}")
    return path


def parse_perf(path: Path) -> dict[str, tuple[float, float]]:
    events: dict[str, tuple[float, float]] = {}
    with path.open(newline="") as stream:
        for row in csv.reader(stream):
            if not row or row[0].startswith("#") or len(row) < 5:
                continue
            event = row[2].strip()
            if event not in ALL_EVENTS:
                continue
            raw_value = row[0].strip().replace(",", "")
            if not raw_value or raw_value.startswith("<"):
                raise ValueError(f"Unusable perf count in {path}: {row}")
            value = float(raw_value)
            running_percent = float(row[4])
            events[event] = (value, running_percent)
    return events


def parse_key_value_file(path: Path) -> dict[str, float]:
    values: dict[str, float] = {}
    for line in path.read_text(errors="replace").splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        try:
            values[key] = float(value)
        except ValueError:
            continue
    return values


def parse_load(path: Path) -> float:
    match = re.search(r"load average:\s*([0-9.]+)", path.read_text(errors="replace"))
    return float(match.group(1)) if match else math.nan


def parameter_details(study: str, benchmark: str, config: str) -> tuple[str, float, str]:
    if benchmark == "bitcount":
        value = int(config.removeprefix("iterations_"))
        return f"{value:,} iterations", float(value), "iterations"
    if benchmark == "stringsearch":
        value = int(config.removeprefix("runs_"))
        return f"{value:,} runs", float(value), "runs"
    if benchmark == "qsort":
        value = int(config.removeprefix("vectors_"))
        return f"{value:,} records", float(value), "records"
    if benchmark == "jpeg":
        match = re.fullmatch(r"image_(\d+)x(\d+)", config)
        if not match:
            raise ValueError(f"Unexpected JPEG configuration: {config}")
        width, height = map(int, match.groups())
        return f"{width} x {height}", float(width), "pixels per side"
    if benchmark == "crc":
        byte_count = int(config.removeprefix("bytes_"))
        mib = byte_count / (1024 * 1024)
        return f"{mib:g} MiB", float(mib), "MiB"
    if benchmark == "fft":
        match = re.fullmatch(r"waves_(\d+)_length_(\d+)", config)
        if not match:
            raise ValueError(f"Unexpected FFT configuration: {config}")
        waves, length = map(int, match.groups())
        if study == "compute_fft_waves":
            return f"{waves:,} waves", float(waves), "waves"
        if study == "compute_fft_length":
            return f"{length:,} samples", float(length), "samples"
        return f"{waves:,} waves x {length:,} samples", float(length), "samples"
    raise ValueError(f"No parameter parser for {study}/{benchmark}/{config}")


def sample_stdev(values: pd.Series) -> float:
    return float(statistics.stdev(float(value) for value in values))


def extract_and_parse(
    host: str, archive: Path, destination: Path, fresh: bool, architecture: str
) -> tuple[pd.DataFrame, dict]:
    checksum_path = archive.with_name(archive.name + ".sha256")
    expected_hash = checksum_path.read_text(encoding="utf-8").split()[0]
    actual_hash = sha256(archive)
    if actual_hash != expected_hash:
        raise ValueError(f"{archive.name} SHA-256 mismatch: {actual_hash}")

    host_root = destination / host
    host_root.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(host_root, filter="data")

    index_path = host_root / "evidence/results/run_index.tsv"
    with index_path.open(newline="") as stream:
        index_rows = list(csv.DictReader(stream, delimiter="\t"))
    full_rows = [row for row in index_rows if not row["study"].startswith("pilot")]
    pilot_rows = [row for row in index_rows if row["study"].startswith("pilot")]

    paired: dict[tuple[str, str, str, int], dict[str, dict]] = defaultdict(dict)
    missing_files: list[str] = []
    bad_statuses: list[str] = []
    event_errors: list[str] = []
    running_percentages: list[float] = []
    stderr_nonempty: list[str] = []
    all_status_paths = list((host_root / f"evidence/results/{host}").rglob("*.status"))

    for row in full_rows:
        config = row["config"]
        if config.endswith("_core"):
            tag = "core"
            base_config = config[:-5]
            expected_events = CORE_EVENTS
        elif config.endswith("_cache"):
            tag = "cache"
            base_config = config[:-6]
            expected_events = CACHE_EVENTS
        else:
            raise ValueError(f"Full-run configuration lacks event tag: {config}")

        perf_path = localize(host_root, row["perf_file"])
        time_path = localize(host_root, row["time_file"])
        status_path = perf_path.with_name(perf_path.name.replace(".perf.csv", ".status"))
        stderr_path = perf_path.with_name(perf_path.name.replace(".perf.csv", ".program-stderr.txt"))
        load_path = perf_path.with_name(perf_path.name.replace(".perf.csv", ".load.txt"))
        required = (perf_path, time_path, status_path, stderr_path, load_path)
        unavailable = [str(path) for path in required if not path.is_file()]
        if unavailable:
            missing_files.extend(unavailable)
            continue

        events = parse_perf(perf_path)
        if set(events) != expected_events:
            event_errors.append(
                f"{perf_path}: found {sorted(events)} expected {sorted(expected_events)}"
            )
            continue
        running_percentages.extend(value[1] for value in events.values())
        if status_path.read_text().strip() != "0" or row["status"] != "0":
            bad_statuses.append(str(status_path))
        if stderr_path.stat().st_size:
            stderr_nonempty.append(str(stderr_path))

        key = (row["study"], row["benchmark"], base_config, int(row["run"]))
        if tag in paired[key]:
            raise ValueError(f"{host} duplicate core/cache pass for {key}: {tag}")
        paired[key][tag] = {
            "runtime_s": float(row["real_s"]),
            "user_s": float(row["user_s"]),
            "sys_s": float(row["sys_s"]),
            "events": events,
            "time": parse_key_value_file(time_path),
            "load_1m": parse_load(load_path),
            "perf_path": str(perf_path.relative_to(host_root)),
        }

    records: list[dict] = []
    missing_pairs: list[str] = []
    for (study, benchmark, config, run), tags in paired.items():
        if set(tags) != {"core", "cache"}:
            missing_pairs.append(f"{study}/{benchmark}/{config}/run-{run}: {sorted(tags)}")
            continue
        core = tags["core"]
        cache = tags["cache"]
        core_events = core["events"]
        cache_events = cache["events"]
        label, parameter_value, parameter_unit = parameter_details(study, benchmark, config)
        cycles = core_events["cycles"][0]
        instructions = core_events["instructions"][0]
        branches = core_events["branches"][0]
        branch_misses = core_events["branch-misses"][0]
        cache_references = cache_events["cache-references"][0]
        cache_misses = cache_events["cache-misses"][0]
        records.append(
            {
                "host": host,
                "architecture": architecture,
                "study": study,
                "study_label": STUDY_LABELS[study],
                "benchmark": benchmark,
                "benchmark_label": BENCHMARK_LABELS[benchmark],
                "config": config,
                "parameter_label": label,
                "parameter_value": parameter_value,
                "parameter_unit": parameter_unit,
                "run": run,
                "core_runtime_s": core["runtime_s"],
                "cache_runtime_s": cache["runtime_s"],
                "cycles": cycles,
                "instructions": instructions,
                "ipc": instructions / cycles,
                "branches": branches,
                "branch_misses": branch_misses,
                "branch_miss_rate": branch_misses / branches,
                "cache_references": cache_references,
                "cache_misses": cache_misses,
                "cache_miss_rate": cache_misses / cache_references,
                "core_load_1m": core["load_1m"],
                "cache_load_1m": cache["load_1m"],
                "core_max_rss_kb": core["time"].get("max_rss_kb", math.nan),
                "cache_max_rss_kb": cache["time"].get("max_rss_kb", math.nan),
                "core_running_percent": min(value[1] for value in core_events.values()),
                "cache_running_percent": min(value[1] for value in cache_events.values()),
                "core_perf_file": core["perf_path"],
                "cache_perf_file": cache["perf_path"],
            }
        )

    all_bad_statuses = [str(path) for path in all_status_paths if path.read_text().strip() != "0"]
    manifest = host_root / "project_inputs/input_manifest.tsv"
    run_all = host_root / "experiment-kit/run_all.sh"
    system_info = host_root / f"evidence/{host}/system/system-info.txt"

    audit = {
        "host": host,
        "archive": archive.name,
        "archive_sha256": actual_hash,
        "index_rows": len(index_rows),
        "pilot_rows": len(pilot_rows),
        "full_index_rows": len(full_rows),
        "paired_full_run_rows": len(records),
        "full_configurations": len({(r["study"], r["benchmark"], r["config"]) for r in records}),
        "core_index_rows": sum(row["config"].endswith("_core") for row in full_rows),
        "cache_index_rows": sum(row["config"].endswith("_cache") for row in full_rows),
        "all_status_files": len(all_status_paths),
        "bad_statuses": len(bad_statuses) + len(all_bad_statuses),
        "missing_files": len(missing_files),
        "missing_pairs": len(missing_pairs),
        "event_errors": len(event_errors),
        "stderr_nonempty": len(stderr_nonempty),
        "event_records": len(running_percentages),
        "minimum_running_percent": min(running_percentages),
        "maximum_running_percent": max(running_percentages),
        "maximum_core_load_1m": max(record["core_load_1m"] for record in records),
        "maximum_cache_load_1m": max(record["cache_load_1m"] for record in records),
        "manifest_sha256": sha256(manifest),
        "run_all_sha256": sha256(run_all),
        "source_commit_present": SOURCE_COMMIT in system_info.read_text(errors="replace"),
    }

    expected = {
        "full_index_rows": 270,
        "paired_full_run_rows": 135,
        "full_configurations": 27,
        "core_index_rows": 135,
        "cache_index_rows": 135,
        "bad_statuses": 0,
        "missing_files": 0,
        "missing_pairs": 0,
        "event_errors": 0,
        "stderr_nonempty": 0,
        "event_records": 810,
        "source_commit_present": True,
    }
    if not fresh:
        expected.update(
            index_rows=280, pilot_rows=10, minimum_running_percent=100.0,
            maximum_running_percent=100.0,
        )
    elif not 0 < audit["minimum_running_percent"] <= audit["maximum_running_percent"] <= 100:
        raise ValueError(f"{host} has an invalid perf running percentage")
    for key, expected_value in expected.items():
        if audit[key] != expected_value:
            raise ValueError(f"{host} audit failure: {key}={audit[key]!r}, expected {expected_value!r}")

    frame = pd.DataFrame(records)
    frame["study_order"] = frame["study"].map(STUDY_ORDER)
    frame["benchmark_order"] = frame["benchmark"].map(BENCHMARK_ORDER)
    frame = frame.sort_values(
        ["host", "study_order", "benchmark_order", "parameter_value", "config", "run"]
    ).reset_index(drop=True)
    frame = frame.drop(columns=["study_order", "benchmark_order"])
    return frame, audit


def summarize(run_metrics: pd.DataFrame) -> pd.DataFrame:
    group_columns = [
        "host",
        "architecture",
        "study",
        "study_label",
        "benchmark",
        "benchmark_label",
        "config",
        "parameter_label",
        "parameter_value",
        "parameter_unit",
    ]
    rows: list[dict] = []
    for keys, group in run_metrics.groupby(group_columns, sort=False):
        row = dict(zip(group_columns, keys))
        row.update(
            {
                "n": len(group),
                "runtime_mean_s": group["core_runtime_s"].mean(),
                "runtime_stdev_s": sample_stdev(group["core_runtime_s"]),
                "runtime_min_s": group["core_runtime_s"].min(),
                "runtime_max_s": group["core_runtime_s"].max(),
                "runtime_cv": sample_stdev(group["core_runtime_s"])
                / group["core_runtime_s"].mean(),
                "cycles_mean": group["cycles"].mean(),
                "instructions_mean": group["instructions"].mean(),
                "ipc_mean": group["ipc"].mean(),
                "ipc_stdev": sample_stdev(group["ipc"]),
                "branches_mean": group["branches"].mean(),
                "branch_misses_mean": group["branch_misses"].mean(),
                "branch_miss_rate_mean": group["branch_miss_rate"].mean(),
                "branch_miss_rate_stdev": sample_stdev(group["branch_miss_rate"]),
                "cache_references_mean": group["cache_references"].mean(),
                "cache_misses_mean": group["cache_misses"].mean(),
                "cache_miss_rate_mean": group["cache_miss_rate"].mean(),
                "cache_miss_rate_stdev": sample_stdev(group["cache_miss_rate"]),
                "core_load_1m_max": group["core_load_1m"].max(),
                "cache_load_1m_max": group["cache_load_1m"].max(),
            }
        )
        rows.append(row)
    summary = pd.DataFrame(rows)
    summary["study_order"] = summary["study"].map(STUDY_ORDER)
    summary["benchmark_order"] = summary["benchmark"].map(BENCHMARK_ORDER)
    summary["host_order"] = summary["host"].map({"capi": 0, "brooks": 1})
    summary = summary.sort_values(
        ["study_order", "benchmark_order", "parameter_value", "config", "host_order"]
    ).reset_index(drop=True)
    return summary.drop(columns=["study_order", "benchmark_order", "host_order"])


def compare_architectures(summary: pd.DataFrame) -> pd.DataFrame:
    key_columns = [
        "study",
        "study_label",
        "benchmark",
        "benchmark_label",
        "config",
        "parameter_label",
        "parameter_value",
        "parameter_unit",
    ]
    by_host = {host: frame.set_index(key_columns) for host, frame in summary.groupby("host")}
    if set(by_host) != {"capi", "brooks"}:
        raise ValueError("Both Capi and Brooks summaries are required")
    if set(by_host["capi"].index) != set(by_host["brooks"].index):
        raise ValueError("Capi and Brooks configuration matrices do not match")

    rows: list[dict] = []
    for key in by_host["capi"].index:
        capi = by_host["capi"].loc[key]
        brooks = by_host["brooks"].loc[key]
        row = dict(zip(key_columns, key))
        row.update(
            {
                "capi_runtime_mean_s": capi["runtime_mean_s"],
                "capi_runtime_stdev_s": capi["runtime_stdev_s"],
                "brooks_runtime_mean_s": brooks["runtime_mean_s"],
                "brooks_runtime_stdev_s": brooks["runtime_stdev_s"],
                "brooks_speedup": capi["runtime_mean_s"] / brooks["runtime_mean_s"],
                "capi_ipc_mean": capi["ipc_mean"],
                "brooks_ipc_mean": brooks["ipc_mean"],
                "capi_cache_miss_rate": capi["cache_miss_rate_mean"],
                "brooks_cache_miss_rate": brooks["cache_miss_rate_mean"],
                "capi_branch_miss_rate": capi["branch_miss_rate_mean"],
                "brooks_branch_miss_rate": brooks["branch_miss_rate_mean"],
                "capi_cycles_mean": capi["cycles_mean"],
                "brooks_cycles_mean": brooks["cycles_mean"],
                "capi_instructions_mean": capi["instructions_mean"],
                "brooks_instructions_mean": brooks["instructions_mean"],
            }
        )
        rows.append(row)
    comparison = pd.DataFrame(rows)
    comparison["study_order"] = comparison["study"].map(STUDY_ORDER)
    comparison["benchmark_order"] = comparison["benchmark"].map(BENCHMARK_ORDER)
    comparison = comparison.sort_values(
        ["study_order", "benchmark_order", "parameter_value", "config"]
    ).reset_index(drop=True)
    return comparison.drop(columns=["study_order", "benchmark_order"])


def build_key_findings(summary: pd.DataFrame, comparison: pd.DataFrame) -> dict:
    baseline = comparison[comparison["study"] == "baseline"].copy()
    high_variability = summary[summary["runtime_cv"] > 0.05].copy()
    high_variability = high_variability.sort_values("runtime_cv", ascending=False)

    scaling: list[dict] = []
    compute_studies = [
        "compute_bitcount",
        "compute_stringsearch",
        "compute_fft_waves",
        "compute_fft_length",
    ]
    for study in compute_studies:
        study_rows = summary[summary["study"] == study]
        for host in ("capi", "brooks"):
            host_rows = study_rows[study_rows["host"] == host].sort_values("parameter_value")
            small = host_rows.iloc[0]
            large = host_rows.iloc[-1]
            scaling.append(
                {
                    "study": study,
                    "study_label": STUDY_LABELS[study],
                    "host": host,
                    "parameter_ratio": large["parameter_value"] / small["parameter_value"],
                    "runtime_ratio": large["runtime_mean_s"] / small["runtime_mean_s"],
                }
            )

    return {
        "baseline_speedup_min": float(baseline["brooks_speedup"].min()),
        "baseline_speedup_max": float(baseline["brooks_speedup"].max()),
        "baseline_fastest_benchmark": str(
            baseline.loc[baseline["brooks_speedup"].idxmax(), "benchmark_label"]
        ),
        "brooks_faster_configurations": int((comparison["brooks_speedup"] > 1.0).sum()),
        "tied_configurations": int(
            comparison["brooks_speedup"].sub(1.0).abs().le(0.01).sum()
        ),
        "capi_faster_configurations": int((comparison["brooks_speedup"] < 1.0).sum()),
        "high_variability": high_variability[
            [
                "host",
                "study",
                "benchmark",
                "config",
                "runtime_mean_s",
                "runtime_stdev_s",
                "runtime_cv",
                "runtime_min_s",
                "runtime_max_s",
            ]
        ].to_dict(orient="records"),
        "compute_scaling": scaling,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, default=SCRIPT_DIR.parent / "evidence")
    parser.add_argument("--output", type=Path, default=SCRIPT_DIR / "data")
    parser.add_argument("--fresh", action="store_true", help="Analyze newly measured packages")
    parser.add_argument("--capi-label", default=ARCHITECTURES["capi"])
    parser.add_argument("--brooks-label", default=ARCHITECTURES["brooks"])
    args = parser.parse_args()
    archives = {host: args.archives / f"{host}-measurements.tar.gz" for host in ARCHITECTURES}
    labels = {"capi": args.capi_label, "brooks": args.brooks_label}
    output = args.output
    with tempfile.TemporaryDirectory(prefix="cs3339-analysis-") as temporary:
        extract_root = Path(temporary).resolve()
        frames: list[pd.DataFrame] = []
        audits: list[dict] = []
        for host, archive in archives.items():
            frame, audit = extract_and_parse(host, archive, extract_root, args.fresh, labels[host])
            frames.append(frame)
            audits.append(audit)

        run_metrics = pd.concat(frames, ignore_index=True)
        summary = summarize(run_metrics)
        comparison = compare_architectures(summary)

        capi_root = extract_root / "capi"
        brooks_root = extract_root / "brooks"
        manifest_match = (
            (capi_root / "project_inputs/input_manifest.tsv").read_bytes()
            == (brooks_root / "project_inputs/input_manifest.tsv").read_bytes()
        )
        run_all_match = (
            (capi_root / "experiment-kit/run_all.sh").read_bytes()
            == (brooks_root / "experiment-kit/run_all.sh").read_bytes()
        )
        if not manifest_match or not run_all_match:
            raise ValueError("Cross-server input manifest or run matrix mismatch")

        findings = build_key_findings(summary, comparison)
        report = {
            "generated_from": [archive.name for archive in archives.values()],
            "source_commit": SOURCE_COMMIT,
            "manifest_match": manifest_match,
            "run_all_match": run_all_match,
            "audits": audits,
            "key_findings": findings,
        }

        output.mkdir(parents=True, exist_ok=True)
        run_metrics.to_csv(output / "run_metrics.csv", index=False, float_format="%.12g")
        summary.to_csv(output / "configuration_summary.csv", index=False, float_format="%.12g")
        comparison.to_csv(
            output / "architecture_comparison.csv", index=False, float_format="%.12g"
        )
        (output / "analysis_summary.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
    print(f"Wrote {len(run_metrics)} run-level rows to {output / 'run_metrics.csv'}")
    print(f"Wrote {len(summary)} configuration rows to {output / 'configuration_summary.csv'}")
    print(f"Wrote {len(comparison)} cross-architecture rows to {output / 'architecture_comparison.csv'}")
    print("Audit passed for both archives.")


if __name__ == "__main__":
    main()
