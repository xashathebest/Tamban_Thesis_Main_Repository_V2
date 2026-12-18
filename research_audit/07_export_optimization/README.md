# Export choice and cost

| Level | Quick source | Full source | Contents |
|---|---:|---:|---|
| Summary | 7.29 kB / 0.119 s | 7.55 kB / 0.386 s | Session and fish identifiers, original and provisional results, reasons, support, scoped geometry, brightness and timings in CSV and JSON |
| Standard | 10.82 MB / 0.631 s | 16.05 MB / 1.479 s | Recorded observations, source, crops, lossless samples when verified, model predictions, grading components and provenance |
| Complete | 40.51 MB / 7.878 s | 46.05 MB / 6.954 s | Recorded research evidence, calibration, decoded image, native tables, contours, distributions, geometry and additional available diagnostics |

Decimal sizes and single end-to-end API measurements. See [export inventories](exports.csv). The original Quick replay took 0.995 s for 14.98 MB Standard and 7.671 s for 44.78 MB Complete. The new Complete Quick archive is smaller but slightly slower in these two observations. Its optional artifact generation took 7.55 s and timed member writes took 0.126 s. Artifact generation dominates. Inventory, close and CRC read-back are additional costs.

Use `summary`, `standard` (also `recorded` for compatibility) or `full` at the research endpoint. The frontend submits the existing background job, polls progress and exposes cancellation. Measurements here use synchronous requests to include completion. Snapshot and artifact work is independent of inference. CPU, disk and memory contention with simultaneous live grading remain possible.

The input Quick ZIP had 10.15 MB of decoded image data and 10.46 MB of NPZs, plus regular and silhouette crops of about 6.27 MB and 6.31 MB respectively. These can cover different extents. Complete preserves both. Standard omits decoded source PNG and native tables while retaining source bytes and essential masks. Summary avoids media generation and calibration loading. Shared large JSON values and original sources use content-based references. Stable fish identifiers are shared across levels.

For a Quick source, Complete can generate four additional native texture and normalized crack records from the exact retained exclusive samples. These have separate `export_measurements.json` files and a non-grading origin. Diagnostic visuals are marked separately. For Full, existing post-inspection research remains distinct from original features. A ZIP cannot recover an unrecorded runtime observation, such as a missing body-only sample, without additional inputs. Select Full at inspection time for maximum diagnostic capture. Missing evidence is recorded instead of substituting another frame or bounding box.

The writer checks member inventory and reads every member to EOF for CRC verification. The replay independently verifies artifact SHA-256 values, member types, original media, sample counts and derived dimensions. The tests also compare the stored observation before and after each level, and withhold derived pixels when hash, identity or count conflicts are present.
