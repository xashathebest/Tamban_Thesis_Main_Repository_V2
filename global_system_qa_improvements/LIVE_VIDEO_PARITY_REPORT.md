# Live, conveyor and uploaded media parity

| Aspect | Photo | Uploaded video | Live and conveyor |
|---|---|---|---|
| Checkpoint, part mapping and grading policy | Shared | Shared per sampled frame | Shared per grading observation |
| Evidence selection | One source frame | One best eligible frame per matched fish. Independent rejection has precedence | Eligible observations per region in a rolling window. Repeated frame IDs do not count twice |
| Recovery | Targeted owned crop where supported | Targeted owned crop when scheduled segmentation supplies it | Bounded retries plus tracked observations and cooldown |
| Publication | One final decision per analyzed parent | Count after repeated detection or an eligible grade; discard transient unresolved detections | Pending while collecting. Counted at virtual line after detector/tracker confirmation |
| Mask and feature ownership | Original source coordinates | Evidence and preview frame IDs retained separately | Track and frame binding for extraction and persistence |
| Work limits | Quick omits optional research diagnostics | Up to 30 Quick or 90 Full sampled frames and bounded active jobs | Adaptive masks, frame scheduling, inference retry backoff and bounded temporal windows |

Video tracks use one-to-one IoU assignment over recent observations and coalesce exact duplicate detector boxes. Prolonged occlusion, close crossing trajectories, motion between samples and objects visible only between samples remain potential counting errors. A video job does not alter camera grade history or the live tracker. Actual line placement and conveyor transport speed matter for live counting.

Recorded-frame and synthetic tracking tests cover duplicate identities, missing observations, counts, locks, grade precedence and export provenance. Conveyor telemetry at production speed, hardware FPS and independently labeled video sequences remain unmeasured.
