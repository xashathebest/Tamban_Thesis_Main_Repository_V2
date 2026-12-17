# Research exports

Standard ZIP preparation uses retained data and finishes without reconstructing derived pixel tables, decoded image PNGs, or transects. Complete ZIP adds these artifacts when the original pixels and exact owned sample were retained under Full Evidence. Both modes include the original encoded image if available, per-fish decision provenance, and the split audit.

Large frame evidence, raw Model 2 detections, and repeated decision fields are stored by SHA-256 in `shared/evidence/`. A value with `$tamban_ref` and `sha256` resolves to the member's original JSON after hash verification. `provenance/grading_policy.json` identifies the configuration recorded for each fish, its report path, and whether a weighted mixture was applied. `calibration/snapshots/` contains the server files as of export. The calibration CSV links to those snapshots and lists record counts. The [record reader](read_research_record.py) verifies and resolves shared values.

The dashboard queues one ZIP preparation at a time, shows fish-level progress, and supports cancellation between build steps. The synchronous endpoint remains available to callers. Download streams the completed archive and releases its temporary file. Export reads from the saved evidence database and closes its read-only connection when the snapshot finishes.

Projecting the supplied ten decisions with the current standard CSV exporter produced 67 columns and 17,490 bytes. The supplied technical-format file occupied 82,842,153 bytes. The standard CSV retains source and observation IDs for joins with the ZIP.

The supplied ZIP was 25.50 MiB compressed and 241.14 MiB uncompressed. From the local Full Evidence replay, Standard was 8.78 MiB compressed and 39.72 MiB uncompressed. Complete was 17.99 MiB compressed and 51.91 MiB uncompressed. The local archives passed CRC checks. These observations share the source image but were recorded by different grading runs. See the [archive measurements](EXPORT_SIZE_COMPARISON.csv) and the [CSV schema](GRADING_CSV_SCHEMA.json).
