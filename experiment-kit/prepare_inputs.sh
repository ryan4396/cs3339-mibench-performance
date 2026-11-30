#!/usr/bin/env bash
set -euo pipefail

repo_root=${1:-$PWD}
repo_root=$(cd "$repo_root" && pwd)
generator_dir="$repo_root/input_generation"
input_dir="$repo_root/project_inputs"

if [[ ! -f "$repo_root/Makefile" || ! -d "$generator_dir" ]]; then
  echo "ERROR: $repo_root does not look like the ekut-es/mibench repository." >&2
  exit 1
fi

mkdir -p "$input_dir"

sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  else
    shasum -a 256 "$1" | awk '{print $1}'
  fi
}

generate_and_move() {
  local generator=$1
  local generated_name=$2
  local final_name=$3
  shift 3
  python3 "$generator_dir/$generator" "$@"
  mv "$repo_root/input_data/$generated_name" "$input_dir/$final_name"
}

# Qsort: each in-memory record is about 24 bytes in this port.
generate_and_move generate_qsort_large_input.py qsort_large_input.txt qsort_100000.txt 100000
generate_and_move generate_qsort_large_input.py qsort_large_input.txt qsort_500000.txt 500000
generate_and_move generate_qsort_large_input.py qsort_large_input.txt qsort_2000000.txt 2000000

# JPEG: raw RGB input is 3 * width * height bytes.
generate_and_move generate_jpeg_input.py jpeg_input.ppm jpeg_512x512.ppm 512 512
generate_and_move generate_jpeg_input.py jpeg_input.ppm jpeg_2048x2048.ppm 2048 2048
generate_and_move generate_jpeg_input.py jpeg_input.ppm jpeg_4096x4096.ppm 4096 4096

# CRC: the argument is the exact number of input bytes.
generate_and_move generate_crc_input.py crc_input.pcm crc_1048576.pcm 1048576
generate_and_move generate_crc_input.py crc_input.pcm crc_16777216.pcm 16777216
generate_and_move generate_crc_input.py crc_input.pcm crc_67108864.pcm 67108864

{
  printf 'file\tbytes\tsha256\n'
  for file in "$input_dir"/*; do
    [[ $(basename "$file") == input_manifest.tsv ]] && continue
    bytes=$(wc -c < "$file" | tr -d ' ')
    hash=$(sha256_file "$file")
    printf '%s\t%s\t%s\n' "$(basename "$file")" "$bytes" "$hash"
  done
} > "$input_dir/input_manifest.tsv"

echo "Prepared deterministic project inputs in $input_dir"
column -t -s $'\t' "$input_dir/input_manifest.tsv" 2>/dev/null || cat "$input_dir/input_manifest.tsv"
