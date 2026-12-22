# Local Windows acceptance procedure

The 30-minute software tests use generated tracks and recorded video. A physical trial is still needed. Use a separate test session for setup and each acceptance run. Do not train, relabel historical records, or erase a previous run.

## 1. Verify the running service

Connect AC power and the USB camera, close applications holding that camera, and verify the conveyor is safe to operate. Keep the camera fixed. Use PowerShell on the Victus.

```powershell
Set-Location -LiteralPath 'C:\Users\User\Tamban_Thesis_Main_Repository_V2\Thesis\sardinella-lemuru-ml'
git rev-parse --show-toplevel
Get-PnpDevice -PresentOnly -Class Camera
Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue
$base = 'http://127.0.0.1:8000'
$status = Invoke-RestMethod "$base/api/status/live"
$status | Select-Object inspection_status,camera_status,tracker_backend,tracker_warning,active_model1_id,active_model2_id
$status.model_info.detector | Select-Object device,image_size,checkpoint_sha256_full
$status.model_info.quality | Select-Object device,image_size,checkpoint_sha256_full
$status.durable_session
```

Open [the V2 dashboard](http://127.0.0.1:8000/) in one tab and refresh once. The audit left the server running in Stopped state, with camera released. If the service already responds, reuse it. Verify ByteTrack, no tracker warning, CUDA on both models, `fish_parent_detector` and `yolo26_v3_seg`. Match [hashes](checkpoints.csv). The 768 YOLO26m part detector cannot supply segmentation masks.

## 2. Launch only if the backend is down

The settings below describe a left-to-right conveyor. For right-to-left use `right_to_left`. For `top_to_bottom` or `bottom_to_top` select `horizontal`. Position and hysteresis are fractions of the applicable image dimension. The ROI contains normalized left, top, right, bottom coordinates. Keep adequate upstream and downstream travel visible. Use the console that launched the app to stop it with Ctrl+C after Stop Inspection and a drained save queue. If the hidden audit instance must be replaced, stop inspection, verify drainage, and use the next normal Windows restart before changing launch settings. Avoid a second server against the same data.

```powershell
Set-Location -LiteralPath 'C:\Users\User\Tamban_Thesis_Main_Repository_V2\Thesis\sardinella-lemuru-ml'
$py = 'C:\Users\User\AppData\Local\Python\pythoncore-3.14-64\python.exe'
& $py -c "import sys,torch,lap; print(sys.executable,torch.__version__,torch.cuda.is_available(),lap.__version__)"
$env:FISH_PAUSE_ANNOTATION_AUTOTRAIN = '1'
$env:FISH_STRICT_MODEL_INTEGRITY = '1'
$env:FISH_REQUIRE_BYTETRACK = '1'
$env:LEMURU_HOST = '127.0.0.1'
$env:LEMURU_PORT = '8000'
$env:LEMURU_LINE_ORIENTATION = 'vertical'
$env:LEMURU_LINE_POSITION = '0.65'
$env:LEMURU_LINE_HYSTERESIS = '0.008'
$env:LEMURU_CONVEYOR_DIRECTION = 'left_to_right'
$env:FISH_INSPECTION_ROI = '0,0,1,1'
$env:FISH_LOST_RECOVERY_SECONDS = '1.5'
$env:FISH_RUNTIME_TELEMETRY = '1'
$env:FISH_RAW_PREVIEW_ENABLED = '1'
.\run_dashboard.ps1 -PythonPath $py
```

Check the environment for previous model path, database, quality profile and camera overrides before launch. Leave the V2 defaults intact unless deliberately testing another selection. The strict tracker option above makes missing ByteTrack a startup fault. In ordinary fallback mode a warning must identify the actual backend. The training pause also defers eager annotation reference preparation. Existing references remain available on demand. Leave other required grading features enabled.

## 3. Set up and run

1. From **Live Inspection**, open **Setup** and choose the USB camera by verified device, since the stored index 1 may move. Observe the camera readback in **Camera controls**. Check that the belt is lit evenly, the fish is fully visible and the line is perpendicular to travel. Confirm the selected quality model is loaded and both camera and detector are ready after **Start Inspection**. Wait for warm-up.
2. Use **View raw preview** to check camera motion. Switch back to the processed feed for overlays aligned with inference. Inspect **Runtime diagnostics** for processing FPS, latest-frame age, software drops, queue depth, tracker status, persistence errors and actual model identities. A raw preview is intentionally free of stale overlays. Diagnostic masks can increase latency. Record exactly which overlays and frame size were used.
3. Confirm **Reset Session** while running. Confirm the displayed ID changes, prior history remains, every class and total is zero, and previous latest result and overlays clear. Cancel another reset and verify the ID stays. Stop drains the session. Start after ordinary Stop opens a new run. Reset while stopped reserves the ID used by the next Start. Reloading the tab, reopening it, returning from a hidden tab or recovering a short capture failure resumes viewing the existing active run. There is no separate pause/resume of an ended run.
4. Observe an empty moving belt for five minutes. Hold one fish stationary for 60 seconds near the line and then move it across once. Include a stop on the line and small oscillations. Expect zero events before the crossing and one Fish #1 afterwards. Return an already counted fish briefly into view and check for duplicates. A fish already downstream at startup cannot prove it crossed. For a prolonged outage, clear the field before restarting the belt.
5. Refresh and reopen the tab while one fish approaches. Check for the same ID, count and model. Pause the belt safely, briefly disconnect the camera, reconnect and check diagnostics. If retries expire, archive the interrupted session, verify the queue is drained and start a fresh run. Recheck camera selection if Windows changed its index. Save a diagnostics download for each unexpected interruption.
6. Reset for an independently recorded **100-specimen** run. Number specimens separately from the app and record continuous reference video. Include fast, slow, side-by-side, trailing, briefly occluded and overlapping inputs. Keep the correct direction throughout. Independently label each fish's grade and visibility before consulting predictions. Include legitimately Ungraded fish in counting. Log each physical crossing time, corresponding operator number and any miss or duplicate. Offset errors can cancel in the total.
7. Keep the system running continuously for at least 30 minutes. Record temperature or power throttling, VRAM, Windows RAM, interruptions and throughput at regular intervals. Use **Download session diagnostics** during the run and immediately after any anomaly. This export contains a bounded recent window. For a manual download choose a unique destination.

```powershell
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss_fff'
Invoke-WebRequest -UseBasicParsing "$base/api/debug/live.json" -OutFile "$HOME\Downloads\tamban_diagnostic_$stamp.json"
nvidia-smi
```

8. Before Stop, record the session ID, class totals and latest number. After **Stop Inspection** wait for `event_persistence_drained=true` and `event_persistence_failed=false`. Verify history and exported rows by session and persistent ID. Try **Current session**, **Latest completed session**, **Specific inspection run** and **Multiple sessions**. Check the previewed dates, IDs and counts. Confirm empty scopes report no completed fish. Compare CSV, Excel and ZIP `summary/fish.csv` plus `provenance/sessions.json`. Record manual reviews separately.
9. Score total completed = A + B + C + Rejected + Ungraded. Report duplicate events per 100 real crossings, unmatched specimens, actual processed FPS and preview FPS separately. Compute Ungraded fraction using only independently verified gradable specimens as the denominator and report classification accuracy alongside it. Target 98-102 total, fewer than two duplicates per 100, zero empty or stationary false counts, zero unintended resets or missing saves, 10+ processed FPS and 20+ raw preview FPS where supported, and below 10% Ungraded on that labeled subset. A pass requires the independent reference.

