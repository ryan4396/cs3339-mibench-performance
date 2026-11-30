#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo_root=${MIBENCH_ROOT:-$(cd "$script_dir/.." && pwd)}
platform=${PLATFORM:-$(hostname -s)}
inputs="$repo_root/project_inputs"
output_dir="$repo_root/evidence/$platform/validation"

case "$platform" in
  capi|brooks) ;;
  *) echo "ERROR: PLATFORM must be capi or brooks; got '$platform'." >&2; exit 2 ;;
esac

if [[ -e "$output_dir/output-hashes.tsv" ]]; then
  echo "ERROR: validation evidence already exists in $output_dir; it will not be overwritten." >&2
  exit 3
fi
mkdir -p "$output_dir"

echo "Validating Bitcount"
"$repo_root/bin/bitcount_${platform}" 50000000 > "$output_dir/bitcount.txt"
sed -E 's/Time:[[:space:]]+[0-9.]+ sec.;[[:space:]]*//' \
  "$output_dir/bitcount.txt" > "$output_dir/bitcount-normalized.txt"

echo "Validating Qsort"
qsort_input="$inputs/qsort_500000.txt"
qsort_count=$(wc -l < "$qsort_input" | tr -d ' ')
"$repo_root/bin/qsort_large_${platform}" "$qsort_count" "$qsort_input" \
  > "$output_dir/qsort.txt"

echo "Validating JPEG encode and decode"
"$repo_root/bin/cjpeg_${platform}" -dct int -progressive -opt \
  -outfile "$output_dir/jpeg-output.jpg" "$inputs/jpeg_2048x2048.ppm" >/dev/null
"$repo_root/bin/djpeg_${platform}" -dct int -ppm \
  -outfile "$output_dir/jpeg-decoded.ppm" "$output_dir/jpeg-output.jpg" >/dev/null

echo "Validating String Search"
stringsearch_temp=$(mktemp "${TMPDIR:-/tmp}/cs3339-stringsearch.XXXXXX")
trap 'rm -f "$stringsearch_temp"' EXIT
"$repo_root/bin/stringsearch_${platform}" 2500 > "$stringsearch_temp"
stringsearch_bytes=$(wc -c < "$stringsearch_temp" | tr -d ' ')
stringsearch_hash=$(sha256sum "$stringsearch_temp" | awk '{print $1}')
rm -f "$stringsearch_temp"
trap - EXIT

echo "Validating forward and inverse FFT"
"$repo_root/bin/fft_${platform}" 512 16384 > "$output_dir/fft-forward.txt"
"$repo_root/bin/fft_${platform}" 512 16384 -i > "$output_dir/fft-inverse.txt"

echo "Validating CRC"
"$repo_root/bin/crc_${platform}" "$inputs/crc_16777216.pcm" > "$output_dir/crc.txt"

{
  printf 'file\tbytes\tsha256\n'
  for file in \
    bitcount-normalized.txt qsort.txt jpeg-output.jpg jpeg-decoded.ppm \
    fft-forward.txt fft-inverse.txt crc.txt; do
    path="$output_dir/$file"
    printf '%s\t%s\t%s\n' "$file" "$(wc -c < "$path" | tr -d ' ')" \
      "$(sha256sum "$path" | awk '{print $1}')"
  done
  printf '%s\t%s\t%s\n' stringsearch-stream "$stringsearch_bytes" "$stringsearch_hash"
} > "$output_dir/output-hashes.tsv"

echo "Validation completed successfully."
column -t -s $'\t' "$output_dir/output-hashes.tsv" 2>/dev/null || \
  cat "$output_dir/output-hashes.tsv"
