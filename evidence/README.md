# Evidence and checksums

The Capi and Brooks measurement bundles were prepared from the final v2 archives in the project handoff. Both retain all 280 indexed executions per server, including 270 full runs and 10 pilots. They contain the original perf CSVs, GNU time outputs, load snapshots, exit statuses, empty stderr files, validation hashes, input manifest, and run matrix. Command paths and index paths were made relative, and the system summaries retain hardware and toolchain information.

Terminal transcripts, login lists, general build and session logs, and large validation output files were omitted from the repository bundles. The [historical experiment handoff](../docs/RYAN_MUSGROVE_HANDOFF.md) and the `ryan-evidence-*-v2.tar.gz.sha256` files document the original archives. The workbook's audit tab also refers to those original checksums. Use the `*-measurements.tar.gz.sha256` files to validate the downloadable bundles in this repository.

From this directory on Linux:

```bash
sha256sum -c capi-measurements.tar.gz.sha256 brooks-measurements.tar.gz.sha256
tar -tzf capi-measurements.tar.gz
tar -tzf brooks-measurements.tar.gz
```

On macOS, replace `sha256sum -c` with `shasum -a 256 -c`. Extract each bundle into its own directory because each has an `evidence/results/run_index.tsv` file.
