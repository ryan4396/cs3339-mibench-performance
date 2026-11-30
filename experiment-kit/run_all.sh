#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo_root=${MIBENCH_ROOT:-$(cd "$script_dir/.." && pwd)}
runner="$script_dir/run_config.sh"
inputs="$repo_root/project_inputs"
phase=${1:-all}

run_baseline() {
  "$runner" baseline bitcount iterations_50000000 50000000
  "$runner" baseline qsort vectors_500000 "$inputs/qsort_500000.txt"
  "$runner" baseline jpeg image_2048x2048 "$inputs/jpeg_2048x2048.ppm"
  "$runner" baseline stringsearch runs_2500 2500
  "$runner" baseline fft waves_512_length_16384 512 16384
  "$runner" baseline crc bytes_16777216 "$inputs/crc_16777216.pcm"
}

run_working_set() {
  "$runner" working_set qsort vectors_100000 "$inputs/qsort_100000.txt"
  "$runner" working_set qsort vectors_500000 "$inputs/qsort_500000.txt"
  "$runner" working_set qsort vectors_2000000 "$inputs/qsort_2000000.txt"

  "$runner" working_set jpeg image_512x512 "$inputs/jpeg_512x512.ppm"
  "$runner" working_set jpeg image_2048x2048 "$inputs/jpeg_2048x2048.ppm"
  "$runner" working_set jpeg image_4096x4096 "$inputs/jpeg_4096x4096.ppm"

  "$runner" working_set crc bytes_1048576 "$inputs/crc_1048576.pcm"
  "$runner" working_set crc bytes_16777216 "$inputs/crc_16777216.pcm"
  "$runner" working_set crc bytes_67108864 "$inputs/crc_67108864.pcm"
}

run_compute() {
  "$runner" compute_bitcount bitcount iterations_10000000 10000000
  "$runner" compute_bitcount bitcount iterations_50000000 50000000
  "$runner" compute_bitcount bitcount iterations_140000000 140000000

  "$runner" compute_stringsearch stringsearch runs_500 500
  "$runner" compute_stringsearch stringsearch runs_2500 2500
  "$runner" compute_stringsearch stringsearch runs_5500 5500

  # Hold FFT length constant while varying the number of generated waves.
  "$runner" compute_fft_waves fft waves_128_length_16384 128 16384
  "$runner" compute_fft_waves fft waves_512_length_16384 512 16384
  "$runner" compute_fft_waves fft waves_2048_length_16384 2048 16384

  # Hold wave count constant while varying FFT length. Lengths are powers of two.
  "$runner" compute_fft_length fft waves_512_length_4096 512 4096
  "$runner" compute_fft_length fft waves_512_length_16384 512 16384
  "$runner" compute_fft_length fft waves_512_length_65536 512 65536
}

case "$phase" in
  baseline) run_baseline ;;
  working-set) run_working_set ;;
  compute) run_compute ;;
  all)
    run_baseline
    run_working_set
    run_compute
    ;;
  *)
    echo "Usage: $0 [baseline|working-set|compute|all]" >&2
    exit 2
    ;;
esac
