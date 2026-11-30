#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 4 ]]; then
  echo "Usage: $0 STUDY BENCHMARK CONFIG BENCHMARK_ARGS..." >&2
  exit 2
fi

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo_root=${MIBENCH_ROOT:-$(cd "$script_dir/.." && pwd)}
platform=${PLATFORM:-$(hostname -s)}
study=$1
benchmark=$2
config=$3
shift 3
benchmark_args=("$@")
repetitions=${REPETITIONS:-5}
run_tag=${RUN_TAG:-}
events=${PERF_EVENTS:-cycles,instructions,cache-references,cache-misses,branches,branch-misses}
results_root=${RESULTS_ROOT:-$repo_root/evidence/results}

case "$platform" in
  capi|brooks) ;;
  *) echo "ERROR: PLATFORM must be capi or brooks; got '$platform'." >&2; exit 2 ;;
esac

if [[ -n "$run_tag" ]]; then
  config_dir_name="${config}_${run_tag}"
else
  config_dir_name=$config
fi
output_dir="$results_root/$platform/$study/$benchmark/$config_dir_name"

if [[ -e "$output_dir/run-1.perf.csv" ]]; then
  echo "ERROR: evidence already exists in $output_dir; it will not be overwritten." >&2
  echo "For an intentional retry, set RUN_TAG=retry1 (or another new label)." >&2
  exit 3
fi

mkdir -p "$output_dir"

{
  printf 'host=%q\n' "$(hostname -f)"
  printf 'platform=%q\n' "$platform"
  printf 'study=%q\n' "$study"
  printf 'benchmark=%q\n' "$benchmark"
  printf 'config=%q\n' "$config_dir_name"
  printf 'repetitions=%q\n' "$repetitions"
  printf 'perf_events=%q\n' "$events"
  printf 'benchmark_args='
  printf '%q ' "${benchmark_args[@]}"
  printf '\n'
} > "$output_dir/metadata.env"

printf '%q ' "$script_dir/invoke_benchmark.sh" "$benchmark" "${benchmark_args[@]}" \
  > "$output_dir/command.txt"
printf '\n' >> "$output_dir/command.txt"

echo "Warm-up: $study / $benchmark / $config_dir_name"
"$script_dir/invoke_benchmark.sh" "$benchmark" "${benchmark_args[@]}"

index_file="$results_root/run_index.tsv"
if [[ ! -e "$index_file" ]]; then
  printf 'host\tstudy\tbenchmark\tconfig\trun\treal_s\tuser_s\tsys_s\tstatus\tperf_file\ttime_file\n' \
    > "$index_file"
fi

for run in $(seq 1 "$repetitions"); do
  perf_file="$output_dir/run-$run.perf.csv"
  time_file="$output_dir/run-$run.time.txt"
  stderr_file="$output_dir/run-$run.program-stderr.txt"
  load_file="$output_dir/run-$run.load.txt"

  {
    date --iso-8601=seconds
    uptime
  } > "$load_file"

  echo "Measured run $run/$repetitions: $study / $benchmark / $config_dir_name"
  set +e
  /usr/bin/time -o "$time_file" \
    -f 'real_s=%e\nuser_s=%U\nsys_s=%S\nmax_rss_kb=%M' \
    perf stat -x, -o "$perf_file" -e "$events" -- \
    "$script_dir/invoke_benchmark.sh" "$benchmark" "${benchmark_args[@]}" \
    > /dev/null 2> "$stderr_file"
  status=$?
  set -e
  printf '%s\n' "$status" > "$output_dir/run-$run.status"

  if [[ "$status" -ne 0 ]]; then
    echo "ERROR: run $run failed with status $status. Evidence was preserved in $output_dir." >&2
    exit "$status"
  fi

  if grep -Eqi 'not supported|not counted|permission|access denied|unknown event' \
      "$perf_file" "$stderr_file"; then
    echo "ERROR: a perf event failed. Stop and inspect $perf_file and $stderr_file." >&2
    exit 4
  fi

  real_s=$(awk -F= '$1=="real_s" {print $2}' "$time_file")
  user_s=$(awk -F= '$1=="user_s" {print $2}' "$time_file")
  sys_s=$(awk -F= '$1=="sys_s" {print $2}' "$time_file")
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$platform" "$study" "$benchmark" "$config_dir_name" "$run" \
    "$real_s" "$user_s" "$sys_s" "$status" "$perf_file" "$time_file" \
    >> "$index_file"
done

echo "Completed $output_dir"
