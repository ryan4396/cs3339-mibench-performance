#!/usr/bin/env bash
set -euo pipefail

repo_root=${1:-$PWD}
repo_root=$(cd "$repo_root" && pwd)
platform=${PLATFORM:-$(hostname -s)}

case "$platform" in
  capi|brooks) ;;
  *)
    echo "ERROR: PLATFORM must be capi or brooks; got '$platform'." >&2
    echo "Run this only after hostname -f confirms the intended TXST server." >&2
    exit 1
    ;;
esac

if [[ ! -f "$repo_root/Makefile" ]]; then
  echo "ERROR: $repo_root does not look like the MiBench repository." >&2
  exit 1
fi

required=(bitcount qsort_large cjpeg djpeg stringsearch crc fft)
all_present=1
for name in "${required[@]}"; do
  [[ -x "$repo_root/bin/${name}_${platform}" ]] || all_present=0
done
if [[ "$all_present" -eq 1 ]]; then
  echo "All required $platform binaries already exist; leaving them unchanged."
  exit 0
fi

cd "$repo_root"

# qsort_small is intentionally included because the upstream top-level Makefile
# uses that target to build both qsort binaries before qsort_large is moved.
make PLATFORM="$platform" CC=gcc CFLAGS='-O3 -std=gnu89' \
  "bitcount_${platform}" \
  "qsort_small_${platform}" \
  "qsort_large_${platform}" \
  "cjpeg_${platform}" \
  "djpeg_${platform}" \
  "stringsearch_${platform}" \
  "crc_${platform}" \
  "fft_${platform}"

for name in "${required[@]}"; do
  test -x "$repo_root/bin/${name}_${platform}"
done

echo "Built and verified the seven required executables for $platform."
