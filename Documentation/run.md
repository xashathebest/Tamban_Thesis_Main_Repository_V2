# Run the Tamban inspection dashboard

From PowerShell, open the V2 application folder and start the dashboard.

```powershell
Set-Location "$env:USERPROFILE\Tamban_Thesis_Main_Repository_V2\Thesis\sardinella-lemuru-ml"
.\run_dashboard.ps1
```

Open <http://127.0.0.1:8000>. The launcher uses the project `.venv`. If the
optional `lap` package is unavailable, fish tracking continues with the IoU
fallback and the technical warning is written to backend logs.

Pass `-PythonPath` to use an existing environment. For example,
`.\run_dashboard.ps1 -PythonPath "$env:USERPROFILE\tamban_env\Scripts\python.exe"`.

## Select current or legacy inspection models

Open **Model** to choose the checkpoint for each inspection stage. Model 1
defaults to YOLO26n V4, which detects whole fish and can issue a verified
**Rejected** verdict. An unverified rejection can still receive a grade
from Model 2. The latest Model 2 group
offers YOLO26 V3 Segmentation (default), ResNet50 Mask R-CNN V3, and
EfficientNet Mask R-CNN V3. The **Legacy** group keeps the earlier verified
checkpoints available for rollback. The legacy EfficientNet RetinaNet entry
is disabled because it produced no detections in its recorded evaluation.

Switch models after stopping inspection. A successful selection applies to
live inspection and media analysis and is remembered across restarts.

V4 starts with a detection confidence floor of 0.48. On the repository's
internal development set, this setting recovered more fish proposals with
a small drop in proposal precision. The direct rejection confidence floor
defaults to 0.50 and the live counting floor defaults to 0.70. These are
separate controls and the development sweep measured whole-fish detection.

Uploaded photos using MobileSAM can retry missing Head or Body detections
on a crop with verified ownership. The retry uses the same Model 2 checkpoint
and confidence floor. Photos with ambiguous or insufficient evidence can
still be Ungraded. Set `FISH_MODEL2_CROP_RETRY=0` to disable the retry or
`FISH_MODEL2_CROP_RETRY=1` to opt in for live inspection and uploaded video.

## Choose a dataset

Open **Dataset Annotation** and use the **Dataset** dropdown. **Tamban
Corrected** is the latest graded segmentation archive and the default
view. **Fish Defect Detection v5** is the latest detection archive. It
keeps its own detection labels and can be browsed or downloaded directly
from the ZIP. Older datasets remain under **Legacy** with their saved
annotations and revisions.

The source archives retain their original splits. Graded images open in
the annotation editor on demand. The learning profile keeps validation
and test data out of training.

If port 8000 is already occupied, stop that existing backend before restarting
with the command above. Do not run two backends on port 8000.

If `.venv\Scripts\python.exe` is missing, create a clean project environment
with an installed Python, then install the runtime requirements:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If the `py` launcher is unavailable, replace `py` with an installed Python
executable. Start the dashboard only through `run_dashboard.ps1` afterward.

To enable ByteTrack, install the optional assignment dependency in that same
environment. Otherwise the application uses IoU tracking:

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-bytetrack.txt
```

To verify the startup state from another PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/status |
  Select-Object inspection_status, camera_status, fps
```

`stopped`, `disconnected`, and `0.0 FPS` are normal before **Start inspection**.
They are not evidence of low inference performance. If camera index 0 is not
available, the dashboard now reports that error and returns to a clean stopped
state; select/connect the actual supported camera before retrying.

`LEMURU_CAMERA_INDEX` is read at backend startup. The Camera settings panel
shows the configured index and the bounded DirectShow/Media Foundation/default
open attempts; change the index only in the environment, then restart the
backend. The optional `LEMURU_DECISION_DEADLINE_SECONDS` setting has no default
and records timing telemetry only. Set it only after an independently approved
physical-conveyor acceptance limit exists; it never changes a count or grade.

Completed fish records are handed to SQLite through a bounded FIFO background
writer (default capacity: `FISH_EVENT_PERSISTENCE_QUEUE_CAPACITY=256`). Runtime
Diagnostics shows its depth, health, and any backpressure. At capacity, it
applies ordered backpressure rather than dropping a record or writing a newer
update ahead of an older one. Stop, reset, and policy rotation flush accepted
records before closing a session; if persistence has failed, the session stays
open and the inspection must not be treated as cleanly stopped.

To export a past durable run from the dashboard, choose **Export**, select
**Specific inspection run**, then choose the recorded run. The export is scoped
to that run's `session_id`, so its rows and recorded configuration stay
together. **Current session** remains the default for the active/latest run.

When a feed is running, Runtime Diagnostics also shows the current browser's
five-second MJPEG image-load rate. It is an observed browser event rate, not a
network/paint measurement; capture-to-display latency remains explicitly
unmeasured.

## Run Camera Capture independently

Camera Capture uses its own collection sessions and starts without loading
the inspection models. From the same V2 application folder, run
`.\run_capture.ps1` and open <http://127.0.0.1:8002/capture>. The launcher
accepts `-PythonPath` and `-Port`.

On a capture station with a camera dedicated to collection, run
`.\run_capture.ps1 -IsolatedDevice` to enable camera access. Otherwise, open
Camera Capture to review or export saved collection sessions.
