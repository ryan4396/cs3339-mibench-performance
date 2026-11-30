# Reproduce the MiBench study

You can regenerate the published tables from the archived data on macOS or Linux, or collect a fresh set of measurements on two Linux hosts with hardware `perf` access.

## Rebuild the published tables

Clone the project with an account that has access. Run these commands from the project checkout with Python 3.12.

```bash
git clone https://github.com/ryan4396/cs3339-mibench-performance.git
cd cs3339-mibench-performance
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python analysis/analyze_results.py --output local-runs/rebuilt
```

The audit verifies the checksums and produces 270 paired run records, 54 per-host configuration summaries and 27 matched comparisons. Compare the regenerated results with the checked-in CSVs.

```bash
for file in run_metrics.csv configuration_summary.csv architecture_comparison.csv; do
  diff -u "analysis/data/$file" "local-runs/rebuilt/$file" || break
done
```

## Collect new measurements

### 1. Set up MiBench and generate the inputs

Use Bash on Linux with Git, GCC, GNU Make, GNU Coreutils, GNU time at `/usr/bin/time`, Python 3 and a kernel-compatible `perf`. The account needs permission to count hardware events. Use a hostname that resolves with `hostname -f`. Allow several gigabytes of working space, including space in the temporary directory for the String Search validation output.

On each host, start from a clone of this project in a path without spaces. Set `PLATFORM=capi` on the first host and `PLATFORM=brooks` on the second. These values are the experiment labels and binary suffixes. If you use different machines, record their actual CPU models.

```bash
export PLATFORM=capi                 # Use brooks on the second host.
export LC_ALL=C
PROJECT_REPO="$PWD"                   # Start in this project's checkout.
MIBENCH_DIR="$PROJECT_REPO/mibench-54cdff6"

git clone https://github.com/ekut-es/mibench.git "$MIBENCH_DIR"
cd "$MIBENCH_DIR"
git checkout --detach 54cdff6764b231fdb0a6e45c36c0cb8e7acf74ee
git rev-parse HEAD

cp -R "$PROJECT_REPO/experiment-kit" ./experiment-kit
./experiment-kit/prepare_inputs.sh "$PWD"
cmp project_inputs/input_manifest.tsv "$PROJECT_REPO/evidence/expected-input-manifest.tsv"
```

`cmp` should produce no output. If it reports a difference, check the source revision and generator environment before benchmarking. The nine input files are generated from the pinned MiBench source, with their expected sizes and SHA-256 values in the [input manifest](evidence/expected-input-manifest.tsv).

On the original TXST setup, the checkout and inputs were prepared on the Mac once. Zeus relayed the same checkout to Capi and Brooks. The commands below show that route for authorized TXST users. Run the first block on the Mac after preparing the checkout and the second block on Zeus. Set `TXST_USER` to your own NetID in each shell.

```bash
cd "$PROJECT_REPO"
tar -czf mibench-54cdff6-with-inputs.tar.gz mibench-54cdff6
ssh "$TXST_USER@zeus.cs.txstate.edu" 'mkdir -p ~/cs3339-project'
scp mibench-54cdff6-with-inputs.tar.gz tools/package_measurements.py \
  "$TXST_USER@zeus.cs.txstate.edu:~/cs3339-project/"
ssh "$TXST_USER@zeus.cs.txstate.edu"
```

```bash
cd ~/cs3339-project
for host in capi brooks; do
  ssh "$TXST_USER@$host.cs.txstate.edu" 'mkdir -p ~/cs3339-project' || break
  scp mibench-54cdff6-with-inputs.tar.gz package_measurements.py \
    "$TXST_USER@$host.cs.txstate.edu:~/cs3339-project/" || break
done
```

From Zeus, connect with `ssh "$TXST_USER@capi.cs.txstate.edu"`. Use `brooks.cs.txstate.edu` for the second host. After login, run:

```bash
cd ~/cs3339-project
tar -xzf mibench-54cdff6-with-inputs.tar.gz
cd mibench-54cdff6
export PLATFORM="$(hostname -s)"
export LC_ALL=C
```

### 2. Build, record the environment and validate the workloads

Run these commands from the pinned MiBench directory. Use a fresh checkout for a clean build. The build script uses GCC with `-O3 -std=gnu89`.

```bash
set -o pipefail
source_dir="$PWD"
mkdir -p "evidence/$PLATFORM"
MAKEFLAGS=-j1 ./experiment-kit/build_mibench.sh "$source_dir" 2>&1 | tee "evidence/$PLATFORM/build.log"
./experiment-kit/collect_system_info.sh "$source_dir"
./experiment-kit/validate_baseline.sh
cat "evidence/$PLATFORM/validation/output-hashes.tsv"
```

The seven executables cover six workloads since JPEG uses both an encoder and a decoder. The validation step stores output hashes for every workload. In the original results, the Qsort, JPEG, CRC and String Search hashes matched across hosts. Bitcount retained timing-dependent labels and the FFT text reflected floating-point differences.

### 3. Pilot the performance counters and largest settings

```bash
perf list | grep -E 'cycles|instructions|cache-references|cache-misses|branches|branch-misses'
cat /proc/sys/kernel/perf_event_paranoid

REPETITIONS=1 ./experiment-kit/run_config.sh pilot bitcount iterations_10000000 10000000

core_events=cycles,instructions,branches,branch-misses
cache_events=cache-references,cache-misses
PERF_EVENTS="$core_events" RUN_TAG=core REPETITIONS=1 \
  ./experiment-kit/run_config.sh pilot_split bitcount iterations_10000000 10000000
PERF_EVENTS="$cache_events" RUN_TAG=cache REPETITIONS=1 \
  ./experiment-kit/run_config.sh pilot_split bitcount iterations_10000000 10000000

find "evidence/results/$PLATFORM" -path '*/pilot*/*.perf.csv' -print \
  -exec awk -F, 'NF >= 5 { print $3, $5 "% running" }' {} \;
```

The pilots show whether the requested events can be counted, and for what fraction of the enabled time. The final runs used the four core events together and the two cache events together in a separate execution. In the published data, every full-run event reported 100% running time. If your host reports an unsupported event or a permissions error, resolve the access or event issue before drawing comparisons. If it reports a running percentage below 100%, disclose multiplexing and treat those counts as scaled estimates.

The seven original size pilots are useful for checking the longest cases.

```bash
export REPETITIONS=1
./experiment-kit/run_config.sh pilot_large qsort vectors_2000000 project_inputs/qsort_2000000.txt
./experiment-kit/run_config.sh pilot_large jpeg image_4096x4096 project_inputs/jpeg_4096x4096.ppm
./experiment-kit/run_config.sh pilot_large crc bytes_67108864 project_inputs/crc_67108864.pcm
./experiment-kit/run_config.sh pilot_large bitcount iterations_140000000 140000000
./experiment-kit/run_config.sh pilot_large stringsearch runs_5500 5500
./experiment-kit/run_config.sh pilot_large fft waves_2048_length_16384 2048 16384
./experiment-kit/run_config.sh pilot_large fft waves_512_length_65536 512 65536
unset REPETITIONS
find "evidence/results/$PLATFORM/pilot_large" -name '*.time.txt' -print -exec cat {} \;
```

### 4. Run the full matrix and verify the results

Run serially on a lightly loaded machine. On a remote server you can start a `tmux` session before the full run. Enter the MiBench checkout and set the host variables inside that session.

```bash
set -o pipefail
core_events=cycles,instructions,branches,branch-misses
cache_events=cache-references,cache-misses
export REPETITIONS=5
uptime
printf '%s\n' split-event > "evidence/$PLATFORM/counter-collection-mode.txt"

for phase in baseline working-set compute; do
  PERF_EVENTS="$core_events" RUN_TAG=core ./experiment-kit/run_all.sh "$phase" \
    2>&1 | tee -a "evidence/$PLATFORM/full-run.log" || break
  PERF_EVENTS="$cache_events" RUN_TAG=cache ./experiment-kit/run_all.sh "$phase" \
    2>&1 | tee -a "evidence/$PLATFORM/full-run.log" || break
done
```

The script does one unrecorded warm-up per group and writes five measured rows per configuration and group. Confirm the full matrix finished before packaging. Keep partial measurements in their own checkout if you need to start over.

```bash
awk -F '\t' 'NR > 1 && $2 !~ /^pilot/ { n++; if ($9 != 0) bad++ }
  END { printf "Full run rows: %d, nonzero exit statuses: %d\n", n, bad }' \
  evidence/results/run_index.tsv
find "evidence/results/$PLATFORM" -name '*.program-stderr.txt' -size +0c -print
```

Expect 270 full rows and zero nonzero statuses per host. Inspect any printed stderr paths. The repository packages retain one perf file, one GNU time file, one load snapshot, and a status per execution.

### 5. Package and analyze the fresh results

From the MiBench directory on each machine, write the measurement bundle and its checksum. The command uses the helper from the project checkout or the copy staged through Zeus.

```bash
if [ -n "${PROJECT_REPO:-}" ]; then
  packager="$PROJECT_REPO/tools/package_measurements.py"
else
  packager="$HOME/cs3339-project/package_measurements.py"
fi
python3 "$packager" "$PWD" "$PLATFORM" "$HOME/cs3339-measurements"
```

Copy the resulting `*-measurements.tar.gz` and `*.sha256` pairs back to `local-runs/evidence/` in your local project checkout. On the original network layout, first pull the files from the two hosts while logged in to Zeus:

```bash
mkdir -p ~/cs3339-measurements
for host in capi brooks; do
  archive="$host-measurements.tar.gz"
  server="$TXST_USER@$host.cs.txstate.edu"
  scp "$server:~/cs3339-measurements/$archive" \
    "$server:~/cs3339-measurements/$archive.sha256" ~/cs3339-measurements/ || break
done
```

Then download from Zeus to the local project checkout:

```bash
mkdir -p local-runs/evidence
for host in capi brooks; do
  archive="$host-measurements.tar.gz"
  server="$TXST_USER@zeus.cs.txstate.edu"
  scp "$server:~/cs3339-measurements/$archive" \
    "$server:~/cs3339-measurements/$archive.sha256" local-runs/evidence/ || break
done
```

Back in this project's local checkout, activate the Python environment from the earlier section. Change the labels below to match your actual systems.

```bash
source .venv/bin/activate
python analysis/analyze_results.py --fresh \
  --archives local-runs/evidence --output local-runs/fresh \
  --capi-label "POWER8 ppc64le" --brooks-label "AMD EPYC x86-64"
```

The analysis matches the core and cache executions by host, study, benchmark, configuration and repetition. It uses core-pass elapsed time, computes IPC and each miss rate per execution, then summarizes the five repetitions. The published Excel workbook is a snapshot of the original measurements. Use the generated CSVs to plot or compare your fresh runs.
