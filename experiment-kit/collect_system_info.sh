#!/usr/bin/env bash
set -euo pipefail

repo_root=${1:-$PWD}
repo_root=$(cd "$repo_root" && pwd)
platform=${PLATFORM:-$(hostname -s)}
evidence_dir="$repo_root/evidence/$platform/system"
mkdir -p "$evidence_dir"

{
  date --iso-8601=seconds
  hostname -f
  uname -a
  printf '\n--- OS ---\n'
  cat /etc/os-release
  printf '\n--- CPU and cache ---\n'
  lscpu
  lscpu -C 2>/dev/null || true
  printf '\n--- Memory ---\n'
  free -h
  printf '\n--- Toolchain ---\n'
  gcc --version
  # sed reads the complete stream, avoiding SIGPIPE under `set -o pipefail`.
  make --version | sed -n '1p'
  python3 --version
  perf --version
  printf '\n--- Repository ---\n'
  git -C "$repo_root" rev-parse HEAD
  git -C "$repo_root" status --short
  printf '\n--- Current load ---\n'
  uptime
  w
} | tee "$evidence_dir/system-info.txt"

{
  printf 'file\tsha256\n'
  for name in bitcount qsort_large cjpeg djpeg stringsearch crc fft; do
    file="$repo_root/bin/${name}_${platform}"
    printf '%s\t%s\n' "bin/${name}_${platform}" "$(sha256sum "$file" | awk '{print $1}')"
  done
} > "$evidence_dir/binary-hashes.tsv"

cp "$repo_root/project_inputs/input_manifest.tsv" "$evidence_dir/input-manifest.tsv"

echo "Saved system, binary, and input evidence under $evidence_dir"
