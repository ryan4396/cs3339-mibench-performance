# Experiment Handoff

## Final evidence packages

- `ryan-evidence-capi-v2.tar.gz`
  - SHA-256: `362a6568f745afce2b0eb28503771873e5b0b5e40dd22ebfd6eae0e25413f593`
- `ryan-evidence-brooks-v2.tar.gz`
  - SHA-256: `d53b45ad0e699ff6185b129516c13e6642c41c3a7eece92e946ed46bb4187f3c`

Use the v2 packages for analysis and submission. Keep them unmodified. The original packages are superseded.

## Experiment definition

- MiBench source commit: `54cdff6764b231fdb0a6e45c36c0cb8e7acf74ee`
- Compiler flags: `-O3 -std=gnu89`
- Servers:
  - Capi: `ppc64le`, POWER8E, 160 logical CPUs, GCC 9.4.0, perf 5.4.291
  - Brooks: `x86_64`, AMD EPYC 7V13, 128 logical CPUs, GCC 11.4.0, perf 5.15.216
- Collection mode: split-event on both servers
  - Core pass: `cycles,instructions,branches,branch-misses`
  - Cache pass: `cache-references,cache-misses`
- Each configuration and event group used one unrecorded warm-up followed by five measured runs.
- The same 27 configurations, source, input manifest, run matrix, and collection mode were used on both servers.
- Runtime comparisons must use the core-pass `real_s` values consistently. Do not average core-pass and cache-pass runtimes together.

## Audit result

- 270 full-run rows per server
- 135 core rows and 135 cache rows per server
- 27 configurations per server, with five runs in both event groups
- No duplicate or missing run-index rows
- No missing referenced raw files
- Every status file contains `0`
- No unsupported, uncounted, permission-denied, or unknown perf events
- All 1,620 full-run event records report 100.00% running time
- Program stderr is empty for every full run
- Capi maximum recorded one-minute load: 1.17 on a 160-logical-CPU server
- Brooks maximum recorded one-minute load: 0.96 on a 128-logical-CPU server
- Both clean archives pass SHA-256 and `tar -tzf` verification

## Baseline runtime snapshot

Values are mean seconds with sample standard deviation across the five core-pass runs. Brooks speedup is Capi mean divided by Brooks mean.

- Bitcount: Capi `3.1520 ± 0.0217`; Brooks `1.9980 ± 0.0130`; Brooks speedup `1.578x`
- CRC: Capi `0.1700 ± 0.0000`; Brooks `0.0920 ± 0.0045`; Brooks speedup `1.848x`
- FFT: Capi `1.3300 ± 0.0100`; Brooks `0.6180 ± 0.0045`; Brooks speedup `2.152x`
- JPEG: Capi `0.6580 ± 0.0045`; Brooks `0.4860 ± 0.0089`; Brooks speedup `1.354x`
- Qsort: Capi `0.6340 ± 0.0055`; Brooks `0.2680 ± 0.0045`; Brooks speedup `2.366x`
- String Search: Capi `2.0160 ± 0.0089`; Brooks `0.6400 ± 0.0616`; Brooks speedup `3.150x`

## Analysis instructions

For each configuration:

1. Calculate mean runtime and sample standard deviation from the five core-pass `real_s` values.
2. Calculate IPC for each core run as `instructions / cycles`, then summarize the five run-level IPC values.
3. Calculate branch miss rate for each core run as `branch-misses / branches * 100`, then summarize the five run-level rates.
4. Calculate cache miss rate for each cache run as `cache-misses / cache-references * 100`, then summarize the five run-level rates.
5. Match core and cache directories by host, study, benchmark, and configuration name after removing the `_core` or `_cache` suffix.
6. Keep Capi and Brooks as separate series in working-set and compute-scaling graphs.

Generic perf cache events are mapped by the kernel to architecture-specific hardware events. Compare trends and normalized rates carefully; do not claim that raw cache-event totals have identical hardware meaning on POWER8 and AMD EPYC.

## Variability and timing notes

Preserve all five original runs. Do not remove the following observations:

- Capi Qsort 100K: runtime CV `12.37%`, range `0.13–0.17 s`
- Capi JPEG 512x512: runtime CV `8.60%`, range `0.05–0.06 s`
- Brooks baseline String Search 2500: runtime CV `9.63%`; one run was `0.75 s` while the other four were `0.61–0.62 s`; recorded load stayed at `0.32`
- Brooks Qsort 100K: runtime CV `10.65%`, range `0.08–0.10 s`
- Brooks JPEG 512x512: runtime CV `15.21%`, range `0.06–0.09 s`
- CRC 1 MiB reports `0.03 s` for every core run on both servers. GNU time records only centiseconds here, so treat that point as a working-set/counter observation rather than a precise cross-server runtime comparison.

## Validation notes

- The input manifests match exactly.
- Qsort, JPEG encode/decode, CRC, and String Search validation hashes match exactly across architectures.
- Bitcount's normalized file differs because it retains the timing-dependent `Best` and `Worst` algorithm labels.
- FFT text hashes differ because floating-point and libm results can differ slightly between POWER8 and x86-64.
- All validation programs completed successfully.

The packages already contain the raw perf CSV files, GNU-time files, per-run load records, statuses, stderr, metadata, commands, system information, binary hashes, validation evidence, input manifest, final matrix, run scripts, build logs, full-run logs, and terminal-session records.
