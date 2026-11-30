#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo_root=${MIBENCH_ROOT:-$(cd "$script_dir/.." && pwd)}
platform=${PLATFORM:-$(hostname -s)}
benchmark=${1:-}

if [[ -z "$benchmark" ]]; then
  echo "Usage: $0 BENCHMARK [BENCHMARK ARGUMENTS]" >&2
  exit 2
fi
shift

case "$platform" in
  capi|brooks) ;;
  *) echo "ERROR: PLATFORM must be capi or brooks; got '$platform'." >&2; exit 2 ;;
esac

case "$benchmark" in
  bitcount)
    [[ $# -eq 1 ]] || { echo "bitcount needs ITERATIONS" >&2; exit 2; }
    "$repo_root/bin/bitcount_${platform}" "$1" >/dev/null
    ;;

  qsort)
    [[ $# -eq 1 ]] || { echo "qsort needs INPUT_FILE" >&2; exit 2; }
    input=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
    count=$(wc -l < "$input" | tr -d ' ')
    "$repo_root/bin/qsort_large_${platform}" "$count" "$input" >/dev/null
    ;;

  jpeg)
    [[ $# -eq 1 ]] || { echo "jpeg needs INPUT_FILE" >&2; exit 2; }
    input=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
    temp_jpeg=$(mktemp "${TMPDIR:-/tmp}/cs3339-jpeg.XXXXXX")
    trap 'rm -f "$temp_jpeg"' EXIT
    "$repo_root/bin/cjpeg_${platform}" -dct int -progressive -opt \
      -outfile "$temp_jpeg" "$input" >/dev/null
    "$repo_root/bin/djpeg_${platform}" -dct int -ppm \
      -outfile /dev/null "$temp_jpeg" >/dev/null
    ;;

  stringsearch)
    [[ $# -eq 1 ]] || { echo "stringsearch needs RUNS" >&2; exit 2; }
    "$repo_root/bin/stringsearch_${platform}" "$1" >/dev/null
    ;;

  fft)
    [[ $# -eq 2 ]] || { echo "fft needs WAVES LENGTH" >&2; exit 2; }
    "$repo_root/bin/fft_${platform}" "$1" "$2" >/dev/null
    "$repo_root/bin/fft_${platform}" "$1" "$2" -i >/dev/null
    ;;

  crc)
    [[ $# -eq 1 ]] || { echo "crc needs INPUT_FILE" >&2; exit 2; }
    input=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
    "$repo_root/bin/crc_${platform}" "$input" >/dev/null
    ;;

  *)
    echo "ERROR: unknown benchmark '$benchmark'." >&2
    echo "Use bitcount, qsort, jpeg, stringsearch, fft, or crc." >&2
    exit 2
    ;;
esac
