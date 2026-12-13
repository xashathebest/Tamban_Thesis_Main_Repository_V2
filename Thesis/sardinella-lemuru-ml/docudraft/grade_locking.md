# Live inspection grade locking

`TrackingManager` owns the final AI grade for each persistent fish ID. The first
eligible Class A, Class B, Class C, or Rejected result locks immediately, including
before the fish crosses the counting line. The grade, confidence, and supporting
decision snapshot stay unchanged when later predictions disagree or inference
fails. Detection, segmentation, and the grading engine continue using their
existing rules; provisional predictions never become locked grades.

Ungraded results remain open. In both crop and full-frame YOLO modes, crossing
the line records one inspection but does not stop grading an Ungraded fish.
Its first valid result updates that same inspection and moves its one count
from Ungraded into the final bucket. Later predictions do not create records,
move counters, or issue repeated grade updates.

Locks and counted identities survive temporary disappearance, live-track expiry,
and clearing transient tracking state. A successfully reassociated ID restores
its original decision. Session records remain keyed by ID even after eviction
from the bounded live history, allowing late Ungraded completion to update the
original persisted inspection. Explicit session reset clears lifecycle state.
Camera tracker restarts reserve a new ID range within the existing session.

Active track payloads expose `grade_locked`; analysis payloads include
`grade_lock` with the fish ID and locked grade. Live labels, dashboard state,
history, counters, and persisted/exported records consume the same decision.
Export measurement repair cannot regrade a locked inspection. Operator review
remains a separate label and does not overwrite the AI decision.

Regression coverage is in `tests/test_grade_locking.py`, including both live
YOLO inference modes, original validation gates, reassociation, duplicate
detections, persistence, analytics, and CSV/Excel round trips.
