#!/usr/bin/env python3
"""Package benchmark evidence with relative paths and without login/session logs."""

import argparse
import csv
import gzip
import hashlib
import io
import re
import tarfile
from pathlib import Path, PurePosixPath


MEASUREMENT_FILE = re.compile(
    r"run-[0-9]+\.(?:perf\.csv|time\.txt|load\.txt|status|program-stderr\.txt)"
)
RESULT_MARKER = "evidence/results/"


def normalize_index(source, platform):
    index = source / RESULT_MARKER / "run_index.tsv"
    buffer = io.StringIO(newline="")
    roots = {source.as_posix().rstrip("/") + "/"}
    with index.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        writer = csv.DictWriter(buffer, reader.fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in reader:
            if row["host"] != platform:
                raise ValueError(f"Expected records for {platform!r} in {index}")
            for field in ("perf_file", "time_file"):
                root, marker, suffix = row[field].partition(RESULT_MARKER)
                relative = PurePosixPath(suffix)
                if not marker or relative.is_absolute() or not relative.parts or relative.parts[0] != platform:
                    raise ValueError(f"Unexpected {field} in {index}")
                if ".." in relative.parts or not (source / marker / relative).is_file():
                    raise ValueError(f"Invalid or missing {field} in {index}")
                if root:
                    roots.add(root)
                row[field] = marker + relative.as_posix()
            writer.writerow(row)
    return buffer.getvalue().encode(), sorted(roots, key=len, reverse=True)


def evidence_files(source, platform):
    index, roots = normalize_index(source, platform)
    yield RESULT_MARKER + "run_index.tsv", index

    for path in sorted((source / RESULT_MARKER / platform).rglob("*")):
        if not path.is_file():
            continue
        if MEASUREMENT_FILE.fullmatch(path.name):
            data = path.read_bytes()
            if path.name.endswith(".program-stderr.txt") and data:
                raise ValueError(f"Review nonempty benchmark stderr before packaging: {path}")
        elif path.name in {"command.txt", "metadata.env"}:
            data = path.read_bytes()
            for root in roots:
                data = data.replace(root.encode(), b"./")
        else:
            continue
        yield path.relative_to(source).as_posix(), data

    required = ("experiment-kit/run_all.sh", "project_inputs/input_manifest.tsv")
    for name in required:
        yield name, (source / name).read_bytes()

    prefix = f"evidence/{platform}/"
    optional = (
        "counter-collection-mode.txt",
        "system/binary-hashes.tsv",
        "system/input-manifest.tsv",
        "validation/output-hashes.tsv",
    )
    for name in optional:
        path = source / prefix / name
        if path.is_file():
            yield prefix + name, path.read_bytes()

    system_info = (source / prefix / "system/system-info.txt").read_text(encoding="utf-8")
    system_info = system_info.partition("--- Current load ---")[0]
    system_info = "\n".join(
        line for line in system_info.splitlines() if not line.startswith("Vulnerability ")
    )
    yield prefix + "system/system-info.txt", (system_info.rstrip() + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="MiBench root or extracted evidence archive")
    parser.add_argument("platform", choices=("capi", "brooks"))
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()

    files = list(evidence_files(args.source.resolve(), args.platform))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / f"{args.platform}-measurements.tar.gz"
    with path.open("xb") as output:
        with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as bundle:
                for name, data in files:
                    member = tarfile.TarInfo(name)
                    member.size = len(data)
                    bundle.addfile(member, io.BytesIO(data))

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with path.with_name(path.name + ".sha256").open("x", encoding="utf-8") as stream:
        stream.write(f"{digest}  {path.name}\n")
    print(f"Packaged {len(files)} files in {path}")


if __name__ == "__main__":
    main()
