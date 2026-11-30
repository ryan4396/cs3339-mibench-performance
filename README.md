# MiBench performance on Capi and Brooks

This Texas State CS3339 project compared six MiBench workloads on Capi (IBM POWER8E, ppc64le) and Brooks (AMD EPYC 7V13, x86-64). The experiment asked how runtime and hardware counters change as input size or computational work increases, and how those changes differ between the two systems.

## Results

Brooks had the lower mean runtime in 25 of the 27 matched study configurations, including all six baselines. The largest baseline difference was String Search at 3.150×. The two exceptions were the 512 × 512 JPEG case, where Capi averaged 0.052 s versus 0.072 s on Brooks, and the 1 MiB CRC case, which reported 0.03 s on both servers. The shortest runs are sensitive to the recorded timing resolution of 0.01 s.

| Baseline workload | Capi mean ± SD (s) | Brooks mean ± SD (s) | Brooks speedup |
| --- | ---: | ---: | ---: |
| Bitcount | 3.1520 ± 0.0217 | 1.9980 ± 0.0130 | 1.578× |
| Qsort | 0.6340 ± 0.0055 | 0.2680 ± 0.0045 | 2.366× |
| JPEG | 0.6580 ± 0.0045 | 0.4860 ± 0.0089 | 1.354× |
| String Search | 2.0160 ± 0.0089 | 0.6400 ± 0.0616 | 3.150× |
| FFT | 1.3300 ± 0.0100 | 0.6180 ± 0.0045 | 2.152× |
| CRC | 0.1700 ± 0.0000 | 0.0920 ± 0.0045 | 1.848× |

Speedup is Capi's mean runtime divided by Brooks's. Means and sample standard deviations use the five core-pass wall-clock measurements. Compiler versions, operating environments, and processor microarchitectures differed, so these are whole-system comparisons. Compare the generic cache events primarily within each host because the CPU-specific mappings can differ.

## Experiment design

The 27 study configurations comprise six baseline cases, nine input-size cases, and twelve compute-scaling cases. Reference settings recur in the baseline and sweeps as separate measurements. The full matrix is in [final-matrix.txt](evidence/final-matrix.txt).

| Workload | What ran | What changed |
| --- | --- | --- |
| Bitcount | Integer bit-counting routines | Iteration count |
| Qsort | Comparison sorting of 3D vector records | Number of records |
| JPEG | Compression followed by decompression | Image width and height |
| String Search | Repeated string matching | Number of searches |
| FFT | Forward and inverse floating-point transforms | Wave count and transform length in independent sweeps |
| CRC | Checksum calculation over a byte stream | Input size in bytes |

Each configuration on each server had five measured executions for the core counters and five for the cache counters, with a warm-up before each set. Splitting the events into two executions avoided time-sharing the hardware counters in the final measurements. All 1,620 full-run event records reported 100% running time. The two sets give 270 measured executions per server, excluding warm-ups and pilots.

## Browse the evidence and rerun the study

- Follow the [reproduction guide](REPRODUCE.md) to generate inputs, build MiBench, run the pilots and full matrix, and process the data.
- Open the [Excel workbook](analysis/CS3339_Performance_Analysis.xlsx) for the charts, formula-backed tables, and audit.
- Browse the [27 cross-server comparisons](analysis/data/architecture_comparison.csv), [54 configuration summaries](analysis/data/configuration_summary.csv), [270 paired run records](analysis/data/run_metrics.csv), and [analysis audit](analysis/data/analysis_summary.json).
- Download the [Capi measurements](evidence/capi-measurements.tar.gz) and [Brooks measurements](evidence/brooks-measurements.tar.gz). The [evidence notes](evidence/README.md) explain what is inside and how the files relate to the original handoff.
- Use the [experiment scripts](experiment-kit/) with the [pinned MiBench source](https://github.com/ekut-es/mibench/tree/54cdff6764b231fdb0a6e45c36c0cb8e7acf74ee).
