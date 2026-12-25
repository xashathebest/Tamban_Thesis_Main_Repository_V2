const $ = (id) => document.getElementById(id);
const unwrappedFetch = window.fetch.bind(window);
let lanEnabled = false, lanReady = false, lanCsrf = null;
window.fetch = (input, options = {}) => {
  const url = new URL(typeof input === "string" ? input : input.url, window.location.href);
  const method = String(options.method || (input instanceof Request ? input.method : "GET")).toUpperCase();
  if (lanEnabled && lanCsrf && url.origin === window.location.origin && url.pathname.startsWith("/api/") && !["GET", "HEAD", "OPTIONS"].includes(method)) {
    const headers = new Headers(options.headers || (input instanceof Request ? input.headers : undefined));
    headers.set("X-CSRF-Token", lanCsrf); options = { ...options, headers };
  }
  return unwrappedFetch(input, options);
};

const elements = {
  shell: $("app-shell"), sidebarToggle: $("sidebar-toggle"),
  pageTitle: $("page-title"), pageSubtitle: $("page-subtitle"),
  cameraPill: $("camera-pill"), modelPill: $("model-pill"), devicePill: $("device-pill"),
  alert: $("alert"), alertTitle: $("alert-title"), alertCopy: $("alert-copy"), alertDetails: $("alert-details"),
  liveBadge: $("live-badge"), inspectionState: $("inspection-state"), liveCameraSelect: $("live-camera-select"), start: $("start-button"), stop: $("stop-button"), reset: $("reset-button"),
  video: $("video-feed"), placeholder: $("video-placeholder"), placeholderTitle: $("placeholder-title"), placeholderCopy: $("placeholder-copy"), liveMediaStage: $("live-media-stage"), liveFishTargets: $("live-fish-targets"),
  feedFps: $("feed-fps"), feedResolution: $("feed-resolution"), previewMode: $("preview-mode-button"), previewDescription: $("preview-mode-description"),
  resultEmpty: $("result-empty"), resultActive: $("result-active"), resultEmptyTitle: $("result-empty-title"), resultEmptyCopy: $("result-empty-copy"),
  decision: $("decision"), resultFish: $("result-fish"), resultLabel: $("result-label"), confidence: $("confidence"), confidenceBar: $("confidence-bar"), resultProcessing: $("result-processing"), resultTime: $("result-time"), latestFeatures: $("latest-feature-list"), classificationPolicy: $("classification-policy"),
  latestVerdictDetails: $("latest-verdict-details"), latestVerdictStatus: $("latest-verdict-status"), latestVerdictReason: $("latest-verdict-reason"), latestDetectionConfidence: $("latest-detection-confidence"), latestModel2Evidence: $("latest-model2-evidence"), latestCoverage: $("latest-coverage"), latestEffectiveWeights: $("latest-effective-weights"),
  uploadMode: $("upload-mode-button"), closeUpload: $("close-upload-button"), uploadWorkspace: $("upload-workspace"), uploadInput: $("upload-input"), selectUpload: $("select-upload-button"), uploadFileName: $("upload-file-name"), analyze: $("analyze-button"), uploadStatus: $("upload-status"), uploadProgress: $("upload-analysis-progress"), uploadImage: $("upload-result-image"), uploadVideo: $("upload-result-video"), uploadResults: $("upload-results"), uploadMediaStage: $("upload-media-stage"), uploadFishTargets: $("upload-fish-targets"),
  uploadAnalysisProfile: $("upload-analysis-profile"), inspectMasks: $("inspect-upload-masks"),
  maskPreview: $("upload-mask-preview"), maskPreviewCanvas: $("upload-mask-canvas"), maskPreviewStatus: $("upload-mask-status"), maskPreviewShow: $("upload-mask-show"), maskPreviewModel1: $("upload-mask-model1"), maskPreviewModel2: $("upload-mask-model2"), maskPreviewOpacity: $("upload-mask-opacity"), maskPreviewOpacityValue: $("upload-mask-opacity-value"), maskPreviewFish: $("upload-mask-fish"), maskPreviewZoom: $("upload-mask-zoom"), maskPreviewCancel: $("upload-mask-cancel"), maskPreviewLegend: $("upload-mask-legend"),
  maskPreviewBoxes: $("upload-display-boxes"), maskPreviewMasks: $("upload-display-masks"), maskPreviewCracks: $("upload-mask-cracks"), maskPreviewMeasurements: $("upload-mask-measurements"), maskPreviewEvidence: $("upload-mask-evidence"), maskPreviewCrackDetails: $("upload-crack-details"),
  brightnessView: $("upload-brightness-view"), crackRedOverlay: $("upload-crack-overlay"), crackRejections: $("upload-crack-rejections"), featureCoverage: $("upload-feature-coverage"), surfaceFeatureMonitor: $("upload-surface-monitor"), surfaceExport: $("upload-surface-export"), surfaceComparison: $("upload-surface-comparison"), crackOriginalFigure: $("upload-crack-original-figure"), crackOriginalCanvas: $("upload-crack-original"), surfaceCaption: $("upload-surface-caption"),
  maskPreviewAssociation: $("upload-association-debug"), maskPreviewAssociationStatus: $("upload-association-debug-status"), maskPreviewAssociationLegend: $("upload-association-debug-legend"), maskPreviewOverlayStatus: $("upload-mask-overlay-status"),
  maskPreviewViewport: $("upload-mask-viewport"),
  maskPreviewLoading: $("upload-mask-loading"),
  liveDisplayBoxes: $("live-display-boxes"), liveDisplayMasks: $("live-display-masks"),
  fishZoomModal: $("fish-zoom-modal"), fishZoomClose: $("fish-zoom-close"), fishZoomViewport: $("fish-zoom-viewport"), fishZoomCanvas: $("fish-zoom-canvas"), fishZoomTitle: $("fish-zoom-title"), fishZoomSubtitle: $("fish-zoom-subtitle"), fishZoomLevel: $("fish-zoom-level"), fishZoomDetails: $("fish-zoom-details"), fishZoomChoices: $("fish-zoom-choices"), fishZoomIn: $("fish-zoom-in"), fishZoomOut: $("fish-zoom-out"), fishZoomReset: $("fish-zoom-reset"), fishZoomOriginal: $("fish-zoom-original"), fishZoomAnnotations: $("fish-zoom-annotations"), fishZoomModel1: $("fish-zoom-model1"), fishZoomModel2: $("fish-zoom-model2"), fishZoomMask: $("fish-zoom-mask"), fishZoomCracks: $("fish-zoom-cracks"),
  fishZoomMeasurements: $("fish-zoom-measurements"),
  kpiGrid: $("kpi-grid"), featureCounterGrid: $("feature-counter-grid"), threshold: $("threshold"), openConfidence: $("open-confidence-button"),
  resultsDashboard: $("recent-inspections"), resultsSource: $("results-source"), resultsCounts: $("results-counts"), resultsGroups: $("results-groups"), resultsSummary: $("results-summary"), resultsExportCsv: $("results-export-csv"), resultsExportPdf: $("results-export-pdf"),
  historyEmpty: $("history-empty"), historyWrap: $("history-table-wrap"), historyBody: $("history-body"), historySession: $("history-session"), historySearch: $("history-search"), historyGrade: $("history-grade"), historyFeature: $("history-feature"), historyConfidence: $("history-confidence"), historyVerdict: $("history-verdict-status"), historyPrev: $("history-prev"), historyNext: $("history-next"), historyPage: $("history-page"),
  reviewEmpty: $("review-empty"), reviewWrap: $("review-table-wrap"), reviewBody: $("review-body"), reviewPrev: $("review-prev"), reviewNext: $("review-next"), reviewPage: $("review-page"),
  exportButton: $("export-button"), exportModal: $("export-modal"), exportForm: $("export-form"), closeExport: $("close-export-button"), cancelExport: $("cancel-export-button"), dateRange: $("date-range"), exportSessionRange: $("export-session-range"), exportSession: $("export-session"), exportSessionStatus: $("export-session-status"), exportStartDate: $("export-start-date"), exportEndDate: $("export-end-date"),
  settingsButton: $("settings-button"), settingsDrawer: $("settings-drawer"), closeSettings: $("close-settings-button"), scrim: $("scrim"),
  cameraCalibrationDrawer: $("camera-calibration-drawer"), closeCameraCalibration: $("close-camera-calibration-button"),
  exposureMode: $("camera-exposure-mode"), exposureEv: $("camera-exposure-ev"), exposureValue: $("camera-exposure-value"),
  exposureReset: $("camera-exposure-reset"), exposureSource: $("camera-exposure-source"), exposureStatus: $("camera-exposure-status"),
  cameraDeviceName: $("camera-device-name"), cameraConnection: $("camera-connection"), cameraLockBadge: $("camera-lock-badge"), cameraCaptureResolution: $("camera-capture-resolution"), cameraProcessingResolution: $("camera-processing-resolution"), cameraHardwareFps: $("camera-hardware-fps"), cameraBackend: $("camera-backend"), cameraProfileName: $("camera-profile-name"), cameraLockState: $("camera-lock-state"),
  calibrationMode: $("calibration-mode-toggle"), cameraControlNote: $("camera-control-note"), cameraControlList: $("camera-control-list"), imageStatistics: $("image-statistics-section"), statFrameBrightness: $("stat-frame-brightness"), statFishBrightness: $("stat-fish-brightness"), statBackgroundBrightness: $("stat-background-brightness"), statContrast: $("stat-contrast"), cameraConditionWarning: $("camera-condition-warning"),
  cameraReset: $("camera-reset-button"), cameraLoadProfile: $("camera-load-profile-button"), cameraSaveProfile: $("camera-save-profile-button"), cameraLock: $("camera-lock-button"), cameraCalibrationMessage: $("camera-calibration-message"),
  cameraDeviceSelect: $("camera-device-select"), cameraDeviceRefresh: $("camera-device-refresh-button"), cameraDeviceNote: $("camera-device-note"),
  cameraProfileConfirmation: $("camera-profile-confirmation"), cameraRecordEmptyReference: $("camera-record-empty-reference-button"), cameraRecordFishReference: $("camera-record-fish-reference-button"), cameraOperatorName: $("camera-operator-name"), cameraInstallationDeviceIdentity: $("camera-install-device-identity"), cameraInstallationHeight: $("camera-install-camera-height"), cameraInstallationAngle: $("camera-install-camera-angle"), cameraInstallationConveyor: $("camera-install-conveyor-position"), cameraInstallationLighting: $("camera-install-lighting-position"), cameraConfirmProfile: $("camera-confirm-profile-button"),
  slider: $("confidence-slider"), settingsThreshold: $("settings-threshold"), confidenceMinus: $("confidence-minus"), confidencePlus: $("confidence-plus"), resetConfidence: $("reset-confidence-button"),
  qualitySlider: $("quality-confidence-slider"), settingsQualityThreshold: $("settings-quality-threshold"), qualityConfidenceMinus: $("quality-confidence-minus"), qualityConfidencePlus: $("quality-confidence-plus"), resetQualityConfidence: $("reset-quality-confidence-button"),
  detectorModelName: $("detector-model-name"), detectorModelStatus: $("detector-model-status"), detectorCheckpoint: $("detector-checkpoint"), detectorDevice: $("detector-device"), detectorThreshold: $("detector-threshold"),
  segmenterModelName: $("segmenter-model-name"), segmenterModelStatus: $("segmenter-model-status"), segmenterCheckpoint: $("segmenter-checkpoint"), segmenterDevice: $("segmenter-device"), segmenterInference: $("segmenter-inference"),
  settingsResolution: $("settings-resolution"), settingsFps: $("settings-fps"), settingsQualityMode: $("settings-quality-mode"), settingsQualityInterval: $("settings-quality-interval"), settingsQualityRoiPadding: $("settings-quality-roi-padding"),
  runtimeDiagnostics: $("runtime-diagnostics"), runtimeDiagnosticsNote: $("runtime-diagnostics-note"), runtimeDiagnosticsValues: $("runtime-diagnostics-values"), debugRuntimeEnabled: $("debug-runtime-enabled"), debugPause: $("debug-pause-button"), hardNegativeList: $("hard-negative-list"),
  debugModel2Raw: $("debug-model2-raw"), debugModel2Associated: $("debug-model2-associated"), debugModel2Rejected: $("debug-model2-rejected"), debugModel2Labels: $("debug-model2-labels"), debugRoiBoundary: $("debug-roi-boundary"),
};

const overlayControls = {
  part_overlays: [$("toggle-part-overlays"), $("settings-part-overlays")], damage_overlays: [$("toggle-damage-overlays")], fish_ids: [$("toggle-fish-ids"), $("settings-fish-ids")],
  grades: [$("toggle-grades"), $("settings-grades")], confidence: [$("toggle-confidence")],
  features: [$("toggle-features"), $("settings-features")], outlines: [$("toggle-outlines"), $("settings-outlines")],
  model2_raw_boxes: [$("debug-model2-raw")], model2_associated_boxes: [$("debug-model2-associated")],
  model2_rejected_boxes: [$("debug-model2-rejected")], model2_labels: [$("debug-model2-labels")], roi_boundary: [$("debug-roi-boundary")],
};
const viewMeta = {
  live: ["Live Inspection", "Sardinella lemuru quality inspection"],
  history: ["Inspection History", "Saved inspection sessions and fish records"],
  review: ["Review Queue", "Fish awaiting an operator decision"],
  analytics: ["Analytics", "Automatic grading and inspection performance"],
  model: ["Models", "Inference configuration and readiness"],
};
const theme = getComputedStyle(document.documentElement);
const gradeColors = Object.fromEntries(
  [["Class A", "--grade-a"], ["Class B", "--grade-b"], ["Class C", "--grade-c"], ["Rejected", "--grade-rejected"], ["Ungraded", "--grade-ungraded"]]
    .map(([name, token]) => [name, theme.getPropertyValue(token).trim()])
);
// The backend treats these as an exclusive partition of every counted fish.
const maskGradeColors = Object.freeze({"Class A": "#087664", "Class B": "#175cba", "Class C": "#b54d0a", "Rejected": "#b52e40", "Ungraded": "#546c7a"});
const sessionGradeBuckets = ["Class A", "Class B", "Class C", "Rejected", "Ungraded"];

let latestStatus = null;
let analyticsSnapshot = null;
let analyticsSnapshotKey = null;
let analyticsRequestInFlight = false;
let analyticsController = null;
let streamAttached = false;
let streamReady = false;
let streamRetryAt = 0;
let streamFailures = 0;
let heartbeatFailures = 0;
let heartbeatRetryAt = 0;
let exportChoices = [];
let latestCompletedId = null;
const retiredSessions = new Set();
let renderedLiveResults = null;
let rawPreview = false;
let selectedUpload = null;
let uploadInFlight = false;
let uploadSelectionVersion = 0;
let uploadRequestVersion = 0;
let uploadController = null;
let uploadTimer = null;
let uploadTimerPrefix = "Analyzing";
let uploadStartedAt = 0;
let uploadPreviewUrl = null;
let uploadFrameTimer = null;
let uploadFramePositions = null;
let uploadAnnotatedSource = null;
const uploadMaskPreview = {data: null, image: null, file: null, version: 0, controller: null, inFlight: false, timer: null, startedAt: 0, analysisToken: null, analysisFile: null, mainMedia: null, selectedCrack: null};
const fishZoom = { image: null, detection: null, detections: [], source: "", crop: null, scale: 1, panX: 0, panY: 0, dragging: false, lastX: 0, lastY: 0, previousFocus: null, frameId: null, nativeWidth: null, nativeHeight: null };
let fishZoomRequestVersion = 0;
let exportInFlight = false;
let exportSessionsLoading = false;
let exportSessionsError = "";
let exportSessionsRequestVersion = 0;
let selectedView = "live";
let historyState = { page: 1, totalPages: 1 };
let reviewState = { page: 1, totalPages: 1 };
let defaultConfidence = 0.5;
let defaultQualityConfidence = 0.25;
let statusRequestInFlight = false;
let statusController = null;
let cameraCalibrationStatus = null;
let exposureRequestInFlight = false, exposurePending = null, exposureTimer = null;
let exposureRevision = 0, exposureLastRefresh = 0;
let exposureRefreshInFlight = false;
let controlRequestInFlight = false;
let controlRevision = 0;
let previewImageLoadTimes = [];
let activePanel = null;
let panelTrigger = null;
let historyRequestVersion = 0;
let reviewRequestVersion = 0;
let historyRequestKey = null;
let reviewRequestKey = null;
let historyController = null;
let reviewController = null;
let historyLoadedRevision = null;
let reviewLoadedRevision = null;
let cameraRenderKey = null;
let alertRenderKey = null;
let latestEvidenceKey = null;
let recentHistoryKey = null;
let resultsFilter = "All";
let resultsEvents = [];
let resultsSource = "live";
let renderedResultsSource = "live";
let resultsPageSize = 50;
let resultsEvidence = null;
const resultDatasets = {live: {scope: "", rows: [], metadata: {}}, upload: {scope: "", rows: [], metadata: {}}};
const resultsSelection = {live: null, upload: null};
const resultDisclosureStates = new Map();
const resultsHomeAnchor = document.createComment("Unified inspection results location");
elements.resultsDashboard.before(resultsHomeAnchor);
mountResultsDashboard();
let historyRowsKey = null;
let reviewRowsKey = null;
const modelSelectors = {
  model1: {role: "model1_fish_detector", label: "Model 1", ids: ["model1-selector"], statusIds: ["model1-selector-status"], models: []},
  model2: {role: "model2_part_quality", label: "Model 2", ids: ["model2-selector", "live-model-selector"], statusIds: ["model2-selector-status", "live-model-selector-status"], models: []},
};
let segmentationRuntime = null;
let modelSupportKey = "";
let modelSelectorLoading = false;
let modelSelectorChanging = false;
const cameraControlTimers = new Map();
const kpiCards = new Map();
const secondaryKpiCards = new Map();
const featureComponents = {
  model2: "Model 2", size: "Size / H-W ratio", crack: "Crack Detection",
  color: "Color / HSV", texture: "Texture", mobilesam: "MobileSAM / Masks",
};
let featureComponent = null;
let featureMonitorKey = "";
const PREVIEW_IMAGE_LOAD_WINDOW_MS = 5000;
const PREVIEW_IMAGE_LOAD_SAMPLE_LIMIT = 300;
// Match the shipped Model 2 operating point before the first status refresh.
elements.qualitySlider.value = "25";
elements.settingsQualityThreshold.textContent = "25%";

function titleCase(value) { return String(value || "unknown").replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase()); }
function stateClass(value) {
  if (["healthy", "ready", "connected", "running"].includes(value)) return "healthy";
  if (["starting", "connecting", "checking", "attention"].includes(value)) return "warning";
  if (["errored", "error", "unavailable"].includes(value)) return "error";
  return "neutral";
}
function formatTime(value) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "—" : parsed.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
function formatPercent(value) { return value == null || Number.isNaN(Number(value)) ? "—" : `${Number(value).toFixed(1)}%`; }
function formatMs(value) { return value == null ? "—" : `${Number(value).toFixed(0)} ms`; }
function setCompactStatus(element, label, value, state) {
  const nextClass = `compact-status ${stateClass(state)}`;
  if (element.className !== nextClass) element.className = nextClass;
  const name = element.querySelector("b");
  const reading = element.querySelector("em");
  if (name.textContent !== label) name.textContent = label;
  if (reading.textContent !== value) reading.textContent = value;
}
function setText(id, value) { const element = $(id); if (element) element.textContent = value; }
function renderSystemSummary(text, state) {
  const label = $("system-summary");
  const indicator = $("system-indicator");
  if (label.textContent !== text) label.textContent = text;
  if (indicator.dataset.state !== state) indicator.dataset.state = state;
}
function hasEvents(data) { return Number(data?.counters?.total || 0) > 0; }
function resetBrowserPreviewImageLoads() { previewImageLoadTimes = []; }
function pruneBrowserPreviewImageLoads(now) {
  const cutoff = now - PREVIEW_IMAGE_LOAD_WINDOW_MS;
  let firstCurrent = 0;
  while (firstCurrent < previewImageLoadTimes.length && previewImageLoadTimes[firstCurrent] < cutoff) firstCurrent += 1;
  if (firstCurrent) previewImageLoadTimes.splice(0, firstCurrent);
  if (previewImageLoadTimes.length > PREVIEW_IMAGE_LOAD_SAMPLE_LIMIT) previewImageLoadTimes.splice(0, previewImageLoadTimes.length - PREVIEW_IMAGE_LOAD_SAMPLE_LIMIT);
}
function recordBrowserPreviewImageLoad(now = performance.now()) {
  if (!Number.isFinite(now)) return;
  if (previewImageLoadTimes.length && now < previewImageLoadTimes.at(-1)) resetBrowserPreviewImageLoads();
  previewImageLoadTimes.push(now); pruneBrowserPreviewImageLoads(now);
}
function browserPreviewImageLoadFps(now = performance.now()) {
  if (!Number.isFinite(now)) return null;
  pruneBrowserPreviewImageLoads(now);
  if (previewImageLoadTimes.length < 2) return null;
  const duration = previewImageLoadTimes.at(-1) - previewImageLoadTimes[0];
  return duration > 0 ? ((previewImageLoadTimes.length - 1) * 1000) / duration : null;
}
function browserPreviewImageLoadText() {
  const fps = browserPreviewImageLoadFps();
  return fps == null ? "Not measured (waiting for recent image loads)" : `${fps.toFixed(1)} FPS (recent load events)`;
}
function detachStream() {
  elements.video.removeAttribute("src"); streamAttached = false; streamReady = false; resetBrowserPreviewImageLoads();
}

function fishZoomBox(value) {
  if (!Array.isArray(value) || value.length !== 4 || value.some((part) => !Number.isFinite(Number(part)))) return null;
  const [left, top, right, bottom] = value.map(Number);
  return right > left && bottom > top ? [left, top, right, bottom] : null;
}
function fishZoomId(fish) { return fish?.track_id ?? fish?.id ?? fish?.fish_id ?? "?"; }
// Selection and mask ownership use fishZoomId. Session numbers belong to
// inspection events. Upload IDs are local to their image or video.
function operatorFishLabel(fish, source = fish?._inspection_source) {
  const number = fish?.fish_number;
  if (Number.isSafeInteger(number) && number > 0) return `Fish #${number}`;
  if (fish?.grade_state === "review_required") return "Needs Review";
  if ((source === "live" || fish?.live_track || fish?._active_result || fish?.counted === false) &&
      (fish?.grade_locked || fish?.analysis?.grade_lock?.locked)) return "Finalized";
  if (source === "live" || fish?.live_track || fish?._active_result || fish?.counted === false ||
      fish?.grade_state === "pending" || fish?.fish_number === null) return "Analyzing";
  if (source === "history" || (fish?.session_id && source !== "upload")) return "Inspection";
  return fish?.fish_label || `Fish #${fishZoomId(fish)}`;
}
function fishZoomGrade(fish) {
  if (fish?.grade_state === "pending" && !fish.grade_locked && !fish.analysis?.grade_lock?.locked)
    return globalThis.TambanProvisional?.read(fish)?.grade ? "Provisional" : "Pending";
  return typeof aiFinalGrade === "function" ? aiFinalGrade(fish) : fish?.quality || fish?.final_grade || fish?.final_class || fish?.grade || "Ungraded";
}
function fishZoomConfidence(fish) { return fish?.quality_confidence ?? fish?.final_confidence ?? fish?.detector_confidence ?? fish?.current_confidence; }
function fishZoomMedia(kind) {
  if (kind === "live") return elements.video;
  return !elements.uploadVideo.classList.contains("hidden") ? elements.uploadVideo : elements.uploadImage;
}
function fishZoomGeometry(media, stage, nativeSource = null) {
  const width = nativeSource?.width || media?.naturalWidth || media?.videoWidth || 0;
  const height = nativeSource?.height || media?.naturalHeight || media?.videoHeight || 0;
  if (!width || !height || !stage) return null;
  const mediaRect = media.getBoundingClientRect(); const stageRect = stage.getBoundingClientRect();
  const style = typeof getComputedStyle === "function" ? getComputedStyle(media) : {};
  const inset = name => parseFloat(style[name]) || 0;
  const leftInset = inset("borderLeftWidth") + inset("paddingLeft"), topInset = inset("borderTopWidth") + inset("paddingTop");
  const contentWidth = mediaRect.width - leftInset - inset("borderRightWidth") - inset("paddingRight");
  const contentHeight = mediaRect.height - topInset - inset("borderBottomWidth") - inset("paddingBottom");
  const scale = (style.objectFit === "cover" ? Math.max : Math.min)(contentWidth / width, contentHeight / height);
  return scale > 0 ? {width, height, scale, left: mediaRect.left - stageRect.left + leftInset + (contentWidth - width * scale) / 2, top: mediaRect.top - stageRect.top + topInset + (contentHeight - height * scale) / 2} : null;
}
function fishZoomPoint(event, media, stage, nativeSource = null) {
  const geometry = fishZoomGeometry(media, stage, nativeSource);
  if (!geometry) return null;
  const rect = stage.getBoundingClientRect();
  return [(event.clientX - rect.left - geometry.left) / geometry.scale, (event.clientY - rect.top - geometry.top) / geometry.scale];
}
function fishZoomHits(event, kind, detections) {
  const media = fishZoomMedia(kind); const stage = kind === "live" ? elements.liveMediaStage : elements.uploadMediaStage;
  const nativeSource = kind === "upload" && uploadMaskPreview.file === selectedUpload ? maskPreviewSource(uploadMaskPreview.data) : null;
  const point = fishZoomPoint(event, media, stage, nativeSource);
  if (!point) return [];
  return detections.filter((fish) => {
    const box = fishZoomBox(fish?.bbox); return box && point[0] >= box[0] && point[0] <= box[2] && point[1] >= box[1] && point[1] <= box[3];
  });
}
function renderFishClickTargets(kind, detections) {
  const stage = kind === "live" ? elements.liveMediaStage : elements.uploadMediaStage;
  const targetLayer = kind === "live" ? elements.liveFishTargets : elements.uploadFishTargets;
  const media = fishZoomMedia(kind);
  if (!stage || !targetLayer || !media) return;
  if (kind === "live") globalThis.ViewerUI?.syncLiveTracks?.(detections);
  if (kind === "upload" && (media.classList?.contains("hidden") || (elements.maskPreviewViewport && !elements.maskPreviewViewport.classList.contains("hidden")))) {
    targetLayer.replaceChildren();
    return;
  }
  const nativeSource = kind === "upload" && uploadMaskPreview.file === selectedUpload ? maskPreviewSource(uploadMaskPreview.data) : null;
  const geometry = fishZoomGeometry(media, stage, nativeSource);
  if (!geometry) {
    targetLayer.replaceChildren();
    return;
  }
  if (kind === "upload" && typeof uploadFramePositions !== "undefined" && uploadFramePositions !== null) {
    if (media.complete === false) { targetLayer.replaceChildren(); return; }
    const records = new Map(detections.map(fish => [String(fishZoomId(fish)),fish]));
    detections = uploadFramePositions.flatMap(position => {
      const fish = records.get(String(position.track_id));
      return fish ? [{...fish,bbox:position.bbox}] : [];
    });
  }
  const previous = new Map([...targetLayer.children].map(target => [target.dataset.fishId, target]));
  for (const fish of detections) {
    const box = fishZoomBox(fish?.bbox);
    if (!box) continue;
    const id = String(fishZoomId(fish));
    let target = previous.get(id);
    previous.delete(id);
    if (!target) {
      target = document.createElement("button");
      target.type = "button";
      target.className = "fish-click-target";
      target.dataset.fishId = id;
      const zoom = event => {
        event.stopPropagation();
        if (kind === "upload" && typeof openMaskPreviewFishZoom === "function" && uploadMaskPreview.file === selectedUpload) {
          const entry = maskPreviewEntries(uploadMaskPreview.data).find(item => String(item.id) === id);
          if (entry && uploadMaskPreview.image) { void openMaskPreviewFishZoom(entry); return; }
        }
        void openFishZoom(kind, target.inspectionPeers, target.inspectionFish);
      };
      target.addEventListener("click", (event) => {
        if (kind === "live") { zoom(event); return; }
        event.stopPropagation();
        selectInspectionFish(fishZoomId(target.inspectionFish), {revealCard: true});
      });
      if (kind === "upload") {
        target.addEventListener("dblclick", zoom);
        target.addEventListener("keydown", event => {
          if ((event.shiftKey && event.key === "Enter") || event.key.toLowerCase() === "z") {
            event.preventDefault();
            zoom(event);
          }
        });
      }
      targetLayer.append(target);
    }
    target.inspectionPeers = detections;
    target.inspectionFish = fish;
    const grade = fishZoomGrade(fish);
    target.dataset.grade = grade;
    target.dataset.label = `${operatorFishLabel(fish, kind)} · ${grade}`;
    target.style.borderColor = gradeColors[grade] || gradeColors.Ungraded;
    const provisional = globalThis.TambanProvisional?.read(fish,grade === "Provisional" ? undefined : grade);
    target.setAttribute("aria-label", ["Inspect "+target.dataset.label,provisional?.label].filter(Boolean).join(", "));
    if (kind === "upload" && globalThis.TambanProvisional) {
      target.replaceChildren();
      if (provisional && document.getElementById("media-grade-overlay")?.checked !== false) {
        const label = document.createElement("span");
        label.className = "provisional-overlay";
        label.textContent = target.dataset.label;
        globalThis.TambanProvisional.badge(label,provisional);
        target.append(label);
      }
    }
    const [left, top, right, bottom] = box;
    target.style.left = `${geometry.left + left * geometry.scale}px`; target.style.top = `${geometry.top + top * geometry.scale}px`;
    target.style.width = `${Math.max(18, (right - left) * geometry.scale)}px`; target.style.height = `${Math.max(18, (bottom - top) * geometry.scale)}px`;
    if (kind === "live" && typeof resultsSelection !== "undefined") {
      const selected = resultsSelection.live === target.dataset.fishId;
      target.classList.toggle("is-result-selected", selected);
      target.setAttribute("aria-pressed", String(selected));
    }
  }
  for (const target of previous.values()) target.remove();
  if (kind === "upload") globalThis.TambanProvisional?.placeOverlays(targetLayer);
}
function captureFishZoomFrame(media) {
  const width = media.naturalWidth || media.videoWidth; const height = media.naturalHeight || media.videoHeight;
  if (!width || !height) return null;
  const source = document.createElement("canvas"); source.width = width; source.height = height;
  source.getContext("2d").drawImage(media, 0, 0, width, height);
  return source.toDataURL("image/png");
}
function fishZoomImage(url) {
  return new Promise((resolve, reject) => {
    const image = new Image(); image.onload = () => resolve(image); image.onerror = () => reject(new Error("The selected inspection frame could not be displayed.")); image.src = url;
  });
}
function fishZoomAnalysis(fish) {
  if (fish?.analysis && typeof fish.analysis === "object") return fish.analysis;
  return fish?.quality_analysis && typeof fish.quality_analysis === "object" ? fish.quality_analysis : {};
}
function segmentationEvidenceRows(event) {
  const analysis = fishZoomAnalysis(event);
  const segmentation = analysis.segmentation || {};
  const isExperimental = segmentation.backend === "mobilesam_experimental" || segmentation.experimental === true;
  const reasons = Array.isArray(segmentation.reasons) ? segmentation.reasons.filter(Boolean).join("; ") : segmentation.reason || "";
  const score = segmentation.mask_score_unvalidated ?? segmentation.mask_score;
  const timings = segmentation.timings || {};
  const ms = value => typeof value === "number" && Number.isFinite(value) && value >= 0 ? `${Number(value.toFixed(3))} ms` : "Unavailable: not recorded";
  const ownership = String(segmentation.ownership_status || "unavailable").replaceAll("_", " ");
  const fusion = analysis.supporting_feature_fusion || {};
  const featureLabels = {size: "size", crack: "crack", color: "color", texture: "texture"};
  const applied = Object.entries(fusion.components || {}).filter(([name, feature]) => featureLabels[name]
    && feature.used_in_final_decision === true && /whole_fish|owned_body|exclusive/.test(feature.measurement_method || ""));
  let gradingEffect = "None recorded for this verdict";
  if (analysis.head_integrity?.used_for_grading === true) gradingEffect = "Owned silhouette corroborated the Head integrity decision";
  if (applied.length) gradingEffect = `Grading used ${applied.map(([name]) => featureLabels[name]).join(", ")} measurements from owned pixels${fusion.feature_observation_frame_id == null ? "" : ` (frame ${fusion.feature_observation_frame_id})`}`;
  return [
    ["Segmentation backend", segmentation.backend || "Not recorded"],
    ["Mask state", segmentation.status || "Unavailable"],
    ["Ownership checks", ownership],
    ["Ownership interpretation", isExperimental ? "Experimental candidate; engineering checks do not independently validate fish identity" : "No MobileSAM candidate was recorded"],
    ["Model mask score", typeof score === "number" && Number.isFinite(score) ? `${Number(score.toFixed(4))}; not fish-ownership confidence` : "Unavailable"],
    ["Validation", isExperimental ? "Not independently validated (experimental)" : segmentation.validation_status || "Not validated"],
    ["Reliability explanation", reasons || "Review source pixels and neighboring fish before interpreting the candidate"],
    ["Shared image embedding", ms(timings.embedding_ms ?? timings.image_embedding_ms ?? segmentation.shared_embedding_ms)],
    ["Candidate decoding", ms(timings.mask_decode_ms ?? timings.prompt_ms)],
    ["Checkpoint fingerprint", segmentation.checkpoint_sha256 || segmentation.checkpointsha || "Unavailable"],
    ["Mask effect on grading", gradingEffect],
    ["Shadow ownership", segmentation.shadow_association ? "Recorded for comparison; not applied to the active verdict" : "Unavailable: no shadow association recorded"],
  ];
}
function segmentationCompletionNote(fish) {
  const records = Array.isArray(fish) ? fish : [];
  if (!records.length) return " · No fish detected";
  const unavailable = records.filter(item => /unavailable|error|missing|disabled/i.test(String(item.analysis?.segmentation?.status || "unavailable"))).length;
  if (unavailable) return ` · Masks unavailable for ${unavailable}/${records.length}`;
  const unreliable = records.filter(item => /unreliable|ambiguous|conflict|reject/i.test(String(item.analysis?.segmentation?.ownership_status || item.analysis?.segmentation?.status || ""))).length;
  return unreliable ? ` · ${unreliable} mask${unreliable === 1 ? " needs" : "s need"} review` : "";
}
function segmentationOverlayEvidence(fish, frameId, width, height) {
  const segmentation = fish?.analysis?.segmentation || fish?.quality_analysis?.segmentation || {};
  const overlay = segmentation.mask_overlay || {};
  const unavailable = reason => ({contours: [], frame_matches: false, reason});
  const number = value => typeof value === "number" && Number.isFinite(value);
  const parent = segmentation.parent_track_id ?? segmentation.parent_id ?? overlay.parent_id;
  if (parent == null || String(parent) !== String(fishZoomId(fish))) return unavailable("Candidate parent identity is missing or does not match this fish");
  if (overlay.coordinate_space !== "original_frame") return unavailable("Original-frame mask coordinates were not recorded");
  const nativeWidth = overlay.frame_width_px ?? overlay.frame_width;
  const nativeHeight = overlay.frame_height_px ?? overlay.frame_height;
  if (![nativeWidth, nativeHeight, width, height].every(number) || width <= 0 || height <= 0 || nativeWidth !== width || nativeHeight !== height) return unavailable("Candidate and displayed source dimensions do not match");
  const sourceFrame = overlay.frame_id ?? segmentation.frame_id;
  if (sourceFrame == null || frameId == null || String(sourceFrame) !== String(frameId)) return unavailable("Matching source frame unavailable; candidate overlay withheld");
  const recorded = overlay.contours;
  const polygons = Array.isArray(recorded) && Array.isArray(recorded[0]) && number(recorded[0][0]) ? [recorded] : recorded;
  const validPolygons = items => Array.isArray(items) ? items.slice(0, 64).filter(polygon => Array.isArray(polygon) && polygon.length >= 3 && polygon.length <= 4096
    && polygon.every(point => Array.isArray(point) && point.length === 2 && point.every(number) && point[0] >= 0 && point[1] >= 0 && point[0] <= width && point[1] <= height)) : [];
  const contours = validPolygons(polygons);
  return {contours, conflict_contours: validPolygons(overlay.conflict_contours), frame_matches: true, reason: contours.length ? "Candidate contours; not validated anatomical boundaries" : "No valid candidate contour was recorded"};
}
function segmentationSnapshotObservation(fish, frameId) {
  const analysis = fish?.analysis || fish?.quality_analysis || {}; const segmentation = analysis.segmentation || {};
  const sourceFrame = segmentation.mask_overlay?.frame_id ?? segmentation.frame_id;
  if (sourceFrame == null || frameId == null || String(sourceFrame) !== String(frameId)) return fish;
  const validBox = box => Array.isArray(box) && box.length === 4 && box.every(value => typeof value === "number" && Number.isFinite(value)) && box[0] >= 0 && box[1] >= 0 && box[2] > box[0] && box[3] > box[1];
  const box = segmentation.source_parent_bbox;
  const sameGradeFrame = String(analysis.inspection_source?.frame_id ?? "") === String(frameId);
  const parts = Array.isArray(segmentation.source_parts) ? segmentation.source_parts.filter(part => validBox(part?.bbox) && (!part.coordinate_space || part.coordinate_space === "original_frame")) : sameGradeFrame ? fish.parts || [] : [];
  return {...fish, bbox: validBox(box) ? box : sameGradeFrame ? fish.bbox : null, parts};
}
function fishZoomDetailRows(fish) {
  const confidence = fishZoomConfidence(fish); const analysis = fishZoomAnalysis(fish); const box = fishZoomBox(fish?.bbox);
  const association = fish?.association || analysis.association || {};
  const damage = analysis.surface_damage || analysis.structural_evidence || {};
  const damageText = surfaceDamageEvidence({analysis: {surface_damage: damage}}).state;
  const associationText = association.status === "AMBIGUOUS"
    ? `Ambiguous${Array.isArray(association.reasons) && association.reasons.length ? ` · ${association.reasons.join(", ")}` : ""}`
    : association.status || "Not recorded";
  const debug = analysis.model2_debug;
  const unassignedCount = debug && Array.isArray(debug.unassigned_detections) ? debug.unassigned_detections.length : 0;
  const ownershipNote = unassignedCount
    ? `${unassignedCount} region${unassignedCount === 1 ? "" : "s"} excluded — ownership conflicts with neighboring fish.`
    : "Only assigned anatomical evidence is used.";
  const segmentation = analysis.segmentation;
  const maskRows = segmentation ? [["Candidate mask", `${segmentation.backend || "Unknown backend"}: ${String(segmentation.ownership_status || segmentation.status || "unavailable").replaceAll("_", " ")}`], ["Mask validation", "Experimental; not independently validated for fish ownership"]] : [];
  const grade = fishZoomGrade(fish);
  const pending = grade === "Pending" || grade === "Provisional";
  return [["Fish", operatorFishLabel(fish, typeof fishZoom !== "undefined" ? fishZoom.source : undefined)], [pending ? "Inspection state" : "Final grade", grade], ...(globalThis.TambanProvisional?.rows(globalThis.TambanProvisional.read(fish,pending ? undefined : grade)) || []), ["Confidence", Number.isFinite(Number(confidence)) ? formatPercent(Number(confidence) * 100) : "—"], ["Dimensions", box ? `${Math.round(box[2] - box[0])} × ${Math.round(box[3] - box[1])} px` : "—"], ["Association", associationText], ["Ownership evidence", ownershipNote], ["Structural damage", damageText], ...maskRows];
}
function renderFishZoomDetails(fish) {
  if (globalThis.ViewerUI) {
    const source = {width: fishZoom.nativeWidth, height: fishZoom.nativeHeight, frameId: fishZoom.frameId};
    const event = {...fish, analysis: fishZoomAnalysis(fish)};
    globalThis.ViewerUI.showEvidence(elements.fishZoomDetails, event, {source, mode: "snapshot"});
    if (fishZoom.source === "upload") globalThis.TambanLearning?.appendAction(elements.fishZoomDetails, fish, refreshUploadLearning);
    return;
  }
  elements.fishZoomDetails.replaceChildren();
  const rows = fishZoomDetailRows(fish);
  if (fishZoomAnalysis(fish).segmentation?.backend === "mobilesam_experimental") rows.push(["Candidate overlay", segmentationOverlayEvidence(fish, fishZoom.frameId, fishZoom.nativeWidth, fishZoom.nativeHeight).reason]);
  if (typeof inspectionFishEvidenceEntry === "function" && typeof measurementOverlayEvidence === "function" && typeof crackOverlayEvidence === "function") {
    const source = {width: fishZoom.nativeWidth, height: fishZoom.nativeHeight, frameId: fishZoom.frameId};
    const entry = inspectionFishEvidenceEntry(fish);
    const geometry = measurementOverlayEvidence(entry, source), cracks = crackOverlayEvidence(entry, source);
    const number = value => typeof value === "number" && Number.isFinite(value) && value >= 0 ? String(Number(value.toFixed(3))) : "Unavailable";
    rows.push(["Geometry", geometry.status], ["Geometry reliability", geometry.reason]);
    for (const [label, key] of [["Length (px)", "fish_length_px"], ["Maximum Body width (px)", "max_body_width_px"], ["Representative Body width (px)", "representative_body_width_px"], ["Body width / fish length", "relative_width_ratio"]]) {
      const value = geometry.values?.[key], numeric = typeof value === "number" && Number.isFinite(value) && value > 0;
      const reliability = geometry.status === "Unavailable" ? "Estimated diagnostic; overlay unavailable" : geometry.status;
      rows.push([label, numeric ? `${number(value)} · ${reliability}` : "Unavailable"]);
    }
    rows.push(["Crack evidence", cracks.candidates.length ? `${cracks.candidates.length} localized candidate${cracks.candidates.length === 1 ? "" : "s"}; click an outline to inspect` : cracks.reason]);
    const selected = cracks.candidates.find(item => item.id === fishZoom.selectedCrackId);
    if (selected) {
      const location = selected.location || {}, [left, top, right, bottom] = selected.bbox;
      rows.push(["Selected candidate", `#${selected.index + 1}`], ["Original-image location", `x ${number(left)}, y ${number(top)}`],
        ["Candidate bounds (px)", `${number(right - left)} × ${number(bottom - top)}`],
        ["Estimated extent (px)", number(location.estimated_length_px)],
        ["Severity", selected.severity || "Unassessed"], ["Validation", selected.status],
        ["Interpretation", "Surface-line candidate; a visible outline does not establish a biological crack."]);
    }
  }
  rows.forEach(([label, value]) => {
    const row = document.createElement("div"); row.className = "fish-zoom-detail-row";
    row.append(Object.assign(document.createElement("span"), {textContent: label}), Object.assign(document.createElement("strong"), {textContent: value})); elements.fishZoomDetails.append(row);
  });
  if (typeof appendDecisionFusionPanel === "function") appendDecisionFusionPanel(elements.fishZoomDetails, {analysis: fishZoomAnalysis(fish)});
  if (typeof appendAnatomicalVerificationPanel === "function") appendAnatomicalVerificationPanel(elements.fishZoomDetails, {analysis: fishZoomAnalysis(fish)});
}
function refreshUploadLearning() {
  const data = resultDatasets.upload;
  if (!data?.rows) return;
  recentHistoryKey = null;
  renderResultsDashboard(data.rows, {source: "upload", complete: true, metadata: data.metadata, scope: data.scope});
  renderFishClickTargets("upload", data.rows);
  if (uploadMaskPreview.data) renderMaskPreview();
  if (fishZoom.detection && fishZoom.source === "upload") renderFishZoomDetails(fishZoom.detection);
}
function fishZoomRelativeBox(box, crop) { const value = fishZoomBox(box); return value && [value[0] - crop[0], value[1] - crop[1], value[2] - crop[0], value[3] - crop[1]]; }
function drawFishZoomOverlay(context, fish, crop, width, height) {
  const analysis = fishZoomAnalysis(fish); const mainBox = fishZoomRelativeBox(fish?.bbox, crop);
  const segmentation = analysis.segmentation || {};
  const experimental = segmentation.backend === "mobilesam_experimental" || segmentation.experimental === true;
  const candidate = experimental ? segmentationOverlayEvidence(fish, fishZoom.frameId, fishZoom.nativeWidth, fishZoom.nativeHeight) : null;
  const annotations = elements.fishZoomAnnotations.checked && (!experimental || candidate.frame_matches);
  if (annotations && elements.fishZoomModel1?.checked !== false && mainBox) { context.strokeStyle = "#c0ee96"; context.lineWidth = Math.max(2, width / 280); context.strokeRect(mainBox[0], mainBox[1], mainBox[2] - mainBox[0], mainBox[3] - mainBox[1]); }
  if (annotations && elements.fishZoomModel2?.checked !== false && Array.isArray(fish?.parts)) fish.parts.forEach((part) => {
    const box = fishZoomRelativeBox(part.bbox, crop); if (!box) return;
    context.strokeStyle = gradeColors[part.grade || part.quality] || "#65c7e5"; context.lineWidth = Math.max(1, width / 420); context.strokeRect(box[0], box[1], box[2] - box[0], box[3] - box[1]);
  });
  // Raw/unassigned detections remain in diagnostic evidence. They are not
  // this parent's anatomy and must not be painted into its normal viewer.
  if (elements.fishZoomMask.checked) {
    if (experimental) {
      const unreliable = /unreliable|ambiguous|conflict|reject|unavailable/i.test(String(segmentation.ownership_status || segmentation.status));
      const color = fish._maskColor, opacity = typeof fishZoom.maskOpacity === "number" ? Math.max(0, Math.min(.8, fishZoom.maskOpacity)) : .22;
      context.fillStyle = color || (unreliable ? "#ffb454" : "#65c7e5");
      context.strokeStyle = color || (unreliable ? "#ffb454" : "#65c7e5"); context.lineWidth = Math.max(1, width / 420);
      context.beginPath(); candidate.contours.forEach(polygon => { polygon.forEach((point, index) => { if (index) context.lineTo(point[0] - crop[0], point[1] - crop[1]); else context.moveTo(point[0] - crop[0], point[1] - crop[1]); }); context.closePath(); });
      context.globalAlpha = opacity; context.fill("evenodd"); context.globalAlpha = 1; context.stroke();
      context.strokeStyle = "#ff536b"; context.setLineDash([5, 3]);
      (candidate.conflict_contours || []).forEach(polygon => { context.beginPath(); polygon.forEach((point, index) => { if (index) context.lineTo(point[0] - crop[0], point[1] - crop[1]); else context.moveTo(point[0] - crop[0], point[1] - crop[1]); }); context.closePath(); context.stroke(); }); context.setLineDash([]);
    } else {
      const mask = analysis.fish_mask?.polygon || analysis.fish_mask?.points || analysis.mask?.polygon || analysis.mask?.points;
      if (Array.isArray(mask) && mask.length > 2) {
        context.fillStyle = "rgb(101 199 229 / 22%)"; context.beginPath(); mask.forEach((point, index) => { const x = Array.isArray(point) ? point[0] : point.x; const y = Array.isArray(point) ? point[1] : point.y; if (index) context.lineTo(x - crop[0], y - crop[1]); else context.moveTo(x - crop[0], y - crop[1]); }); context.closePath(); context.fill();
      }
    }
  }
  if (typeof inspectionFishEvidenceEntry === "function") {
    const source = {width: fishZoom.nativeWidth, height: fishZoom.nativeHeight, frameId: fishZoom.frameId};
    const entry = inspectionFishEvidenceEntry(fish, !experimental || candidate.frame_matches);
    const line = Math.max(1, width / 420), font = Math.max(9, width / 38);
    // Both views draw the same original-frame evidence. The existing modal
    // transform handles image scaling/pan; only the native crop origin differs.
    context.save(); context.translate(-crop[0], -crop[1]);
    if (elements.fishZoomMeasurements?.checked && typeof measurementOverlayEvidence === "function" && typeof drawInspectionMeasurements === "function") {
      drawInspectionMeasurements(context, measurementOverlayEvidence(entry, source), source, line, font);
    }
    if (elements.fishZoomCracks?.checked && typeof crackOverlayEvidence === "function" && typeof drawInspectionCracks === "function") {
      drawInspectionCracks(context, crackOverlayEvidence(entry, source), line, font, fishZoom.selectedCrackId);
    }
    context.restore();
  }
}
function renderFishZoom() {
  if (!fishZoom.image || !fishZoom.crop) return;
  const canvas = elements.fishZoomCanvas; const viewport = elements.fishZoomViewport; const rect = viewport.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1; const viewWidth = Math.max(240, rect.width); const viewHeight = Math.max(220, rect.height);
  canvas.width = Math.round(viewWidth * dpr); canvas.height = Math.round(viewHeight * dpr); canvas.style.width = `${viewWidth}px`; canvas.style.height = `${viewHeight}px`;
  const context = canvas.getContext("2d"); context.setTransform(dpr, 0, 0, dpr, 0, 0); context.fillStyle = "#071d2b"; context.fillRect(0, 0, viewWidth, viewHeight);
  const [left, top, right, bottom] = fishZoom.crop; const cropWidth = right - left; const cropHeight = bottom - top;
  const baseScale = Math.min(viewWidth / cropWidth, viewHeight / cropHeight) * .9; const drawScale = baseScale * fishZoom.scale;
  const drawWidth = cropWidth * drawScale; const drawHeight = cropHeight * drawScale;
  const x = (viewWidth - drawWidth) / 2 + fishZoom.panX; const y = (viewHeight - drawHeight) / 2 + fishZoom.panY;
  fishZoom.drawTransform = {x, y, scale: drawScale, viewWidth, viewHeight};
  context.imageSmoothingEnabled = true; context.imageSmoothingQuality = "high";
  const sourceScaleX = fishZoom.image.naturalWidth / (fishZoom.nativeWidth || fishZoom.image.naturalWidth);
  const sourceScaleY = fishZoom.image.naturalHeight / (fishZoom.nativeHeight || fishZoom.image.naturalHeight);
  if (elements.fishZoomOriginal.checked) context.drawImage(fishZoom.image, left * sourceScaleX, top * sourceScaleY, cropWidth * sourceScaleX, cropHeight * sourceScaleY, x, y, drawWidth, drawHeight);
  else { context.fillStyle = "#172b29"; context.fillRect(x, y, drawWidth, drawHeight); }
  context.save(); context.translate(x, y); context.scale(drawScale, drawScale);
  context.beginPath(); context.rect(0, 0, cropWidth, cropHeight); context.clip();
  drawFishZoomOverlay(context, fishZoom.detection, fishZoom.crop, cropWidth, cropHeight);
  context.restore();
  elements.fishZoomLevel.textContent = `${Math.round(fishZoom.scale * 100)}%`;
}
function fishFocusPlan(source, bbox, viewport) {
  const box = fishZoomBox(bbox);
  if (!box || ![source?.width, source?.height, viewport?.width, viewport?.height].every(value => typeof value === "number" && Number.isFinite(value) && value > 0)) return null;
  const pad = Math.max(8, Math.max(box[2] - box[0], box[3] - box[1]) * .12);
  const bounds = [Math.max(0, box[0] - pad), Math.max(0, box[1] - pad), Math.min(source.width, box[2] + pad), Math.min(source.height, box[3] + pad)];
  if (bounds[2] <= bounds[0] || bounds[3] <= bounds[1]) return null;
  const base = Math.min(viewport.width / source.width, viewport.height / source.height);
  const zoom = Math.max(1, Math.min(16, Math.min(viewport.width / (bounds[2] - bounds[0]), viewport.height / (bounds[3] - bounds[1])) * .94 / base));
  const scale = base * zoom;
  const maxX = Math.max(0, (source.width * scale - viewport.width) / 2), maxY = Math.max(0, (source.height * scale - viewport.height) / 2);
  const x = (source.width / 2 - (bounds[0] + bounds[2]) / 2) * scale;
  const y = (source.height / 2 - (bounds[1] + bounds[3]) / 2) * scale;
  return {zoom, x: Math.max(-maxX, Math.min(maxX, x)), y: Math.max(-maxY, Math.min(maxY, y)), bounds};
}
function selectFishZoom(fish) {
  const id = String(fishZoomId(fish));
  if (typeof resultsSelection !== "undefined" && resultsSelection[fishZoom.source] !== id) {
    if (fishZoom.source === "live") syncResultsSelection("live", id);
    else if (fishZoom.source === "upload") selectInspectionFish(id);
  }
  const displayed = segmentationSnapshotObservation(fish, fishZoom.frameId);
  fishZoom.selectedCrackId = null; fishZoom.drawTransform = null;
  fishZoom.detection = displayed; const box = fishZoomBox(displayed?.bbox);
  if (!box) { fishZoom.crop = null; elements.fishZoomTitle.textContent = operatorFishLabel(fish, fishZoom.source); elements.fishZoomSubtitle.textContent = "Matching mask-frame bounding box unavailable; overlay withheld"; renderFishZoomDetails(displayed); return; }
  const width = fishZoom.nativeWidth || fishZoom.image.naturalWidth, height = fishZoom.nativeHeight || fishZoom.image.naturalHeight;
  const viewport = elements.fishZoomViewport.getBoundingClientRect();
  const focus = fishFocusPlan({width, height}, box, {width: Math.max(240, viewport.width), height: Math.max(220, viewport.height)});
  fishZoom.crop = focus?.bounds || null; fishZoom.scale = 1; fishZoom.panX = 0; fishZoom.panY = 0;
  elements.fishZoomTitle.textContent = operatorFishLabel(fish, fishZoom.source); elements.fishZoomSubtitle.textContent = `${fishZoom.source === "live" ? "Live frame frozen for inspection" : "Selected inspection frame"} · pipeline continues normally`;
  renderFishZoomDetails(displayed); renderFishZoom();
}
function selectFishZoomCrackPoint(event) {
  if (!elements.fishZoomCracks?.checked || !fishZoom.crop || !fishZoom.drawTransform || fishZoom.suppressCrackClick
      || typeof inspectionFishEvidenceEntry !== "function" || typeof crackOverlayEvidence !== "function") return;
  const bounds = elements.fishZoomCanvas.getBoundingClientRect(), transform = fishZoom.drawTransform;
  if (!bounds.width || !bounds.height || transform.scale <= 0) return;
  const x = fishZoom.crop[0] + ((event.clientX - bounds.left) * transform.viewWidth / bounds.width - transform.x) / transform.scale;
  const y = fishZoom.crop[1] + ((event.clientY - bounds.top) * transform.viewHeight / bounds.height - transform.y) / transform.scale;
  if (x < fishZoom.crop[0] || x > fishZoom.crop[2] || y < fishZoom.crop[1] || y > fishZoom.crop[3]) return;
  const source = {width: fishZoom.nativeWidth, height: fishZoom.nativeHeight, frameId: fishZoom.frameId};
  const evidence = crackOverlayEvidence(inspectionFishEvidenceEntry(fishZoom.detection), source);
  const tolerance = 5 * Math.max(transform.viewWidth / bounds.width, transform.viewHeight / bounds.height) / transform.scale;
  const selected = typeof crackCandidateAtPoint === "function" ? crackCandidateAtPoint(evidence.candidates, x, y, tolerance)
    : evidence.candidates.filter(item => x >= item.bbox[0] && x <= item.bbox[2] && y >= item.bbox[1] && y <= item.bbox[3])
      .sort((a, b) => (a.bbox[2] - a.bbox[0]) * (a.bbox[3] - a.bbox[1]) - (b.bbox[2] - b.bbox[0]) * (b.bbox[3] - b.bbox[1]))[0];
  if (!selected) return;
  fishZoom.selectedCrackId = selected.id;
  renderFishZoomDetails(fishZoom.detection); renderFishZoom();
  globalThis.ViewerUI?.showSnapshotSurface?.();
}
async function openFishZoom(kind, detections, selected, options = {}) {
  const requestVersion = ++fishZoomRequestVersion;
  const media = fishZoomMedia(kind); let temporaryUrl = null;
  const analysis = fishZoomAnalysis(selected); const segmentation = analysis.segmentation || {}; const overlay = segmentation.mask_overlay || {};
  const matchingPreview = typeof overlay.source_preview_image === "string" && /^data:image\/(jpeg|png|webp);base64,/.test(overlay.source_preview_image) ? overlay.source_preview_image : null;
  const stillSource = kind === "upload" && selectedUpload && !isVideoUpload(selectedUpload);
  const cached = options.source;
  const frame = cached?.image || matchingPreview || (kind === "live"
    ? captureFishZoomFrame(media)
    : (elements.uploadVideo.classList.contains("hidden")
      ? (selectedUpload && !isVideoUpload(selectedUpload) ? (temporaryUrl = URL.createObjectURL(selectedUpload)) : uploadAnnotatedSource)
      : captureFishZoomFrame(media)));
  if (!frame) return;
  try {
    fishZoom.image = null; fishZoom.detection = null;
    elements.fishZoomCanvas.width = 0; elements.fishZoomCanvas.height = 0;
    const image = cached?.image || await fishZoomImage(frame);
    if (requestVersion !== fishZoomRequestVersion) return;
    if (cached && (![cached.width, cached.height].every(value => typeof value === "number" && Number.isFinite(value) && value > 0) || cached.frameId == null)) throw new Error("Matching native image coordinates are unavailable for this fish.");
    if (elements.fishZoomModal.classList.contains("hidden")) fishZoom.previousFocus = document.activeElement;
    fishZoom.image = image; fishZoom.source = kind; fishZoom.detections = detections;
    fishZoom.frameId = cached ? cached.frameId : matchingPreview || stillSource ? overlay.frame_id ?? segmentation.frame_id ?? analysis.inspection_source?.frame_id ?? null : null;
    fishZoom.nativeWidth = cached ? cached.width : matchingPreview ? overlay.frame_width_px ?? overlay.frame_width ?? fishZoom.image.naturalWidth : fishZoom.image.naturalWidth;
    fishZoom.nativeHeight = cached ? cached.height : matchingPreview ? overlay.frame_height_px ?? overlay.frame_height ?? fishZoom.image.naturalHeight : fishZoom.image.naturalHeight;
    if (options.layers) {
      for (const [key, control] of [["mask", elements.fishZoomMask], ["boxes", elements.fishZoomModel1], ["parts", elements.fishZoomModel2], ["measurements", elements.fishZoomMeasurements], ["cracks", elements.fishZoomCracks]]) if (control && typeof options.layers[key] === "boolean") control.checked = options.layers[key];
      if (elements.fishZoomAnnotations) elements.fishZoomAnnotations.checked = true;
      fishZoom.maskOpacity = options.layers.opacity;
    }
    elements.fishZoomModal.classList.remove("hidden"); document.body.classList.add("panel-open"); selectFishZoom(selected);
    elements.fishZoomChoices.replaceChildren();
    if (detections.length > 1) {
      elements.fishZoomChoices.classList.remove("hidden"); detections.forEach((fish) => { const button = document.createElement("button"); button.type = "button"; button.className = "button quiet"; button.textContent = `${operatorFishLabel(fish, kind)} · ${fishZoomGrade(fish)}`; button.addEventListener("click", () => {
        if (cached) selectInspectionFish(fishZoomId(fish), {revealCard: true});
        void openFishZoom(kind, detections, fish, {...options, layers: null});
      }); elements.fishZoomChoices.append(button); });
    } else elements.fishZoomChoices.classList.add("hidden");
    elements.fishZoomClose.focus({preventScroll: true});
  } catch (error) { elements.uploadStatus.textContent = error instanceof Error ? error.message : "Fish detail unavailable."; }
  finally { if (temporaryUrl) URL.revokeObjectURL(temporaryUrl); }
}
function closeFishZoom() {
    fishZoomRequestVersion += 1;
  elements.fishZoomModal.classList.add("hidden");
  if (typeof updateScrim === "function") updateScrim(); else document.body.classList.remove("panel-open");
  fishZoom.image = null;
    fishZoom.detection = null; fishZoom.frameId = null; fishZoom.nativeWidth = null; fishZoom.nativeHeight = null;
  if (fishZoom.previousFocus?.focus) fishZoom.previousFocus.focus({preventScroll: true});
}
function handleFishZoomKeydown(event) {
  if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); closeFishZoom(); return; }
  if (event.key !== "Tab") return;
  event.stopPropagation();
  const controls = [...elements.fishZoomModal.querySelectorAll('button, input, select, [tabindex="0"]')].filter(control => !control.disabled && control.getClientRects().length);
  const first = controls[0], last = controls.at(-1);
  if (!first) return;
  if (event.shiftKey && (document.activeElement === first || !elements.fishZoomModal.contains(document.activeElement))) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && (document.activeElement === last || !elements.fishZoomModal.contains(document.activeElement))) { event.preventDefault(); first.focus(); }
}

function attachStream() {
  if (streamAttached || performance.now() < streamRetryAt) return;
  resetBrowserPreviewImageLoads();
  elements.video.src = `/api/video-feed${rawPreview ? "/raw" : ""}?t=${Date.now()}`;
  streamAttached = true;
}
elements.video.addEventListener("load", () => {
  if (!streamAttached) return;
  streamReady = true;
  streamFailures = 0; streamRetryAt = 0;
  if (latestStatus?.inspection_status === "running") { recordBrowserPreviewImageLoad(); elements.placeholder.classList.add("hidden"); }
});
elements.video.addEventListener("error", () => {
  if (!streamAttached) return;
  console.warn("MJPEG stream interrupted", latestStatus?.durable_session?.session_id);
  streamRetryAt = performance.now() + Math.min(8000, 350 * 2 ** Math.min(streamFailures++, 5));
  cameraRenderKey = null;
  detachStream();
  elements.placeholder.classList.remove("hidden");
  elements.placeholderTitle.textContent = "Camera feed interrupted";
  elements.placeholderCopy.textContent = "Reconnecting to the inspection feed…";
});

function renderAlert(data) {
  const modelIssue = data.model_status !== "ready";
  const segmenterIssue = data.runtime_mode !== "part_preview" && ["unavailable", "error"].includes(data.segmenter_status);
  const inspectionIssue = data.inspection_status === "errored";
  const visible = selectedView === "live" && (modelIssue || segmenterIssue || inspectionIssue);
  elements.alert.classList.toggle("hidden", !visible);
  if (!visible) return;
  if (modelIssue) {
    elements.alertTitle.textContent = "Detection Model unavailable";
    elements.alertCopy.textContent = "The Model 1 detector could not be initialized. See details for the cause.";
    elements.alertDetails.textContent = data.message || "No diagnostic details supplied.";
  } else if (segmenterIssue) {
    elements.alertTitle.textContent = "Quality Model unavailable";
    elements.alertCopy.textContent = "Fish detection can continue, but fish are recorded as Ungraded until Model 2 is available.";
    elements.alertDetails.textContent = data.segmenter_message || "No diagnostic details supplied.";
  } else if (inspectionIssue) {
    elements.alertTitle.textContent = "Inspection unavailable";
    elements.alertCopy.textContent = "The camera or inspection worker needs attention.";
    elements.alertDetails.textContent = data.message || "No diagnostic details supplied.";
  }
}

function cameraPresentation(data) {
  const inspection = data.inspection_status;
  const active = ["starting", "running", "stopping"].includes(inspection);
  const frames = data.live_frame_status;
  const camera = frames?.camera_state || (data.camera_status === "connecting" ? "loading" : data.camera_status === "connected" ? "active" : "disconnected");
  const reportedAi = frames?.ai_state || (inspection === "running" ? "running" : active ? "waiting" : "stopped");
  const ai = !active ? "stopped" : camera !== "active" ? "waiting" : reportedAi;
  const rate = value => typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : 0;
  const cameraLabel = camera === "active" ? "Preview active" : camera === "loading" ? "Loading" : camera === "stalled" ? "No recent frames" : data.camera_status === "error" ? "Error" : "Disconnected";
  const aiFps = active && camera === "active" && ai === "running" ? rate(frames?.processing_fps ?? data.fps) : 0;
  const captureFps = active && camera === "active" ? rate(frames?.capture_fps) : 0;
  const badge = inspection === "errored" ? "CAMERA / AI ERROR" : inspection === "stopping" ? "STOPPING"
    : camera === "stalled" ? "CAMERA STALLED" : inspection === "starting" ? "CONNECTING"
    : inspection === "running" && camera === "active" ? ai === "paused" ? "PREVIEW" : ai === "running" ? "INSPECTING" : "AI WAITING" : "STOPPED";
  const state = inspection === "errored" ? "error" : camera === "stalled" || (active && ai === "waiting") ? "attention" : active && camera === "active" ? "healthy" : active ? "starting" : "neutral";
  return {active, camera, ai, cameraLabel, aiFps, captureFps, badge, state, resolution: frames?.capture_resolution || data.frame_size};
}

function renderCamera(data) {
  const inspection = data.inspection_status;
  const presentation = cameraPresentation(data);
  elements.previewMode.classList.toggle("hidden", !data.raw_preview_available);
  if (!data.raw_preview_available && rawPreview) { rawPreview = false; detachStream(); }
  elements.previewMode.textContent = rawPreview ? "View processed feed" : "View raw preview";
  elements.previewMode.setAttribute("aria-pressed", String(rawPreview));
  const previewRate = browserPreviewImageLoadText();
  elements.previewDescription.textContent = rawPreview
    ? `Raw camera preview, without AI annotations. This browser's image-load rate: ${previewRate}. Capture-to-display latency is not measured.`
    : `Processed feed with AI annotations. This browser's image-load rate: ${previewRate}. Capture-to-display latency is not measured.`;
  elements.video.alt = rawPreview ? "Raw local webcam preview without AI annotations" : "Annotated local webcam feed";
  const running = ["starting", "running", "stopping"].includes(inspection);
  const preview = data.runtime_mode === "part_preview";
  setCompactStatus($("connection-pill"), "Server", "Online", "ready");
  $("part-preview-banner").classList.toggle("hidden", !preview);
  elements.shell.dataset.runtimeMode = data.runtime_mode || "whole_fish";
  setCompactStatus(elements.cameraPill, "Camera", presentation.cameraLabel, presentation.state);
  const qualityStatus = data.model_info?.quality?.status || data.segmenter_status;
  const modelState = data.model_status !== "ready" ? data.model_status : qualityStatus;
  setCompactStatus(elements.modelPill, preview ? "Part model" : "M1 / M2", preview ? titleCase(data.model_status) : `${titleCase(data.model_status)} / ${titleCase(qualityStatus)}`, preview ? data.model_status : modelState);
  const device = data.model_info?.detector?.device ?? "—";
  const deviceKey = String(device).trim().toLowerCase();
  const recognizedDevice = deviceKey === "cpu" || deviceKey === "cuda" || /^\d+$/.test(deviceKey) || /^cuda:\d+$/.test(deviceKey);
  setCompactStatus(elements.devicePill, "Device", String(device).toUpperCase(), recognizedDevice ? "healthy" : "neutral");
  const cameraConnected = data.camera_status === "connected";
  const modelsReady = data.model_status === "ready" && (preview || qualityStatus === "ready");
  renderSystemSummary(!modelsReady ? "Model attention" : cameraConnected ? "System ready" : "Camera disconnected", !modelsReady ? "warning" : cameraConnected ? "healthy" : "neutral");
  const compute = data.device_report?.model1_compute || data.model_info?.detector?.diagnostics?.compute;
  const deviceDetail = [compute?.device_name, compute?.backend === "cpu" ? compute.fallback_reason : null].filter(Boolean).join(" · ");
  const deviceDetails = $("system-device-details");
  if (deviceDetails.textContent !== deviceDetail) deviceDetails.textContent = deviceDetail;
  elements.inspectionState.className = `inspection-state ${stateClass(inspection)}`;
  elements.inspectionState.classList.toggle("hidden", inspection === "stopped");
  elements.inspectionState.replaceChildren(document.createElement("i"), document.createTextNode(titleCase(inspection)));
  elements.liveBadge.className = `live-badge ${stateClass(inspection)}`;
  elements.liveBadge.textContent = presentation.badge;
  elements.start.disabled = controlRequestInFlight || running || data.model_status !== "ready";
  elements.stop.disabled = controlRequestInFlight || !["starting", "running"].includes(inspection);
  if (data.camera_status === "reconnecting") elements.liveBadge.textContent = "RECONNECTING";
  else if (inspection === "running" && presentation.ai === "waiting") elements.liveBadge.textContent = "PROCESSING DELAYED";
  else if (inspection === "errored" && /camera/i.test(data.message || "")) elements.liveBadge.textContent = "CAMERA UNAVAILABLE";
  $("live-camera-metrics").classList.toggle("hidden", !running);
  elements.reset.disabled = controlRequestInFlight || ["starting", "stopping"].includes(inspection);
  updateUploadControls();
  if (running) attachStream();
  else if (streamAttached) detachStream();
  elements.placeholder.classList.toggle("hidden", inspection === "running" && streamReady);
  elements.placeholderTitle.classList.remove("hidden");
  elements.placeholderCopy.classList.remove("hidden");
  if (inspection === "starting") {
    elements.placeholderTitle.textContent = "Starting inspection";
    elements.placeholderCopy.textContent = "Opening the local camera and preparing inference.";
  } else if (inspection === "stopping") {
    elements.placeholderTitle.textContent = "Stopping inspection";
    elements.placeholderCopy.textContent = "Waiting for the camera and inference worker to finish.";
  } else if (inspection === "errored") {
    elements.placeholderTitle.textContent = "Inspection needs attention";
    elements.placeholderCopy.textContent = data.message || "Check the status message, then start inspection again.";
  } else if (inspection === "running" && !streamReady) {
    elements.placeholderTitle.textContent = "Connecting to inspection camera…";
    elements.placeholderCopy.textContent = rawPreview ? "Waiting for the first raw camera frame." : "Waiting for the first processed camera frame.";
  } else {
    elements.placeholderTitle.textContent = data.model_status === "ready" ? "Ready for inspection" : "Waiting for the inspection model";
    elements.placeholderCopy.textContent = data.model_status === "ready"
      ? "Start inspection to open the camera and track fish."
      : "Check system status for model availability.";
  }
  const fps = presentation.aiFps;
  elements.feedFps.title = `${presentation.captureFps.toFixed(1)} camera FPS · AI processing rates are measured separately`;
  elements.feedFps.textContent = running ? `${fps.toFixed(1)} AI FPS` : "— AI FPS";
  const frameSize = presentation.resolution;
  elements.feedResolution.textContent = Array.isArray(frameSize) ? `${frameSize[0]} × ${frameSize[1]}` : "—";
  const throughput = finiteNumber(data.system_performance?.fish_per_minute);
  const rate = $("feed-throughput");
  rate.classList.toggle("hidden", inspection !== "running" || throughput == null);
  if (!rate.classList.contains("hidden")) rate.textContent = `${throughput.toLocaleString([], {maximumFractionDigits: 1})} fish/min`;
  elements.settingsResolution.textContent = elements.feedResolution.textContent;
  elements.settingsFps.textContent = running ? `${fps.toFixed(1)} FPS` : "—";
}

function analysisFor(event) { return event?.analysis && typeof event.analysis === "object" ? event.analysis : {}; }

// Evidence-aware verdict helpers. Values in persisted records are fractions; the
// fallback also accepts legacy percentage fields so old sessions remain readable.
const MANUAL_GRADE_CHOICES = ["A", "B", "C", "Rejected"];
function finiteNumber(value) { if (value == null || value === "") return null; const number = Number(value); return Number.isFinite(number) ? number : null; }
function asFraction(value) { const number = finiteNumber(value); return number == null ? null : Math.abs(number) > 1 ? number / 100 : number; }
function scoreText(value) { const fraction = asFraction(value); return fraction == null ? "-" : formatPercent(fraction * 100); }
function eventValue(event, ...keys) {
  const topLevel = event && typeof event === "object" ? event : {}; const analysis = analysisFor(event);
  for (const source of [topLevel, analysis]) for (const key of keys) {
    if (Object.prototype.hasOwnProperty.call(source, key) && source[key] !== null && source[key] !== undefined && source[key] !== "") return source[key];
  }
  return undefined;
}
function model1Confidence(event) { const model1 = analysisFor(event).model1_detection; return model1 && typeof model1 === "object" && model1.confidence != null ? model1.confidence : eventValue(event, "model1_detection_confidence", "detection_confidence", "final_confidence", "confidence_percent"); }
function weightedFinalSupport(event) {
  if (typeof aiFinalGrade === "function" && aiFinalGrade(event) === "Ungraded") return null;
  const verdict = event?.analysis?.final_verdict;
  if (verdict?.schema === "inspection_verdict_v1") {
    return verdict.grade === aiFinalGrade(event) && Number.isFinite(verdict.support) ? verdict.support : null;
  }
  const active = event?.analysis?.supporting_feature_fusion;
  if (active && Object.prototype.hasOwnProperty.call(active,"final_support")) return Number.isFinite(active.final_support) ? active.final_support : null;
  const fusion = event?.analysis?.feature_fusion;
  if (fusion?.schema_version === "feature_fusion_v1" && ["Class A", "Class B", "Class C", "Rejected", "Ungraded"].includes(fusion.final_grade)) return typeof fusion.final_support === "number" && Number.isFinite(fusion.final_support) ? fusion.final_support : null;
  return eventValue(event, "final_support", "final_score", "quality_confidence");
}
function model2BestEvidence(event) {
  const analysis = analysisFor(event);
  const model = analysis.model2_only || analysis.supporting_feature_fusion?.model2_baseline;
  return {grade: model?.grade || eventValue(event, "best_evidence_class"),
    score: model?.top_support ?? eventValue(event, "best_evidence_score")};
}
function aiFinalGrade(event) {
  const lock = event?.analysis?.grade_lock;
  if (lock?.locked && ["Class A","Class B","Class C","Rejected"].includes(lock.grade)) return lock.grade;
  const verdict = event?.analysis?.final_verdict;
  if (verdict?.schema === "inspection_verdict_v1" && ["Class A","Class B","Class C","Rejected","Ungraded"].includes(verdict.grade)) return verdict.grade;
  const fusion = event?.analysis?.feature_fusion;
  if (fusion?.schema_version === "feature_fusion_v1" && ["Class A", "Class B", "Class C", "Rejected", "Ungraded"].includes(fusion.final_grade)) return fusion.final_grade;
  const active = event?.analysis?.inspection_evidence;
  if (active?.schema_version === "inspection_evidence_v1" && ["Class A","Class B","Class C","Rejected","Ungraded"].includes(active.final_grade)) return active.final_grade;
  const grade = event?.ai_final_grade ?? event?.analysis?.ai_final_grade ?? event?.analysis?.final_grade
    ?? event?.final_grade ?? event?.quality ?? event?.grade;
  return ["Class A", "Class B", "Class C", "Rejected", "Ungraded"].includes(grade) ? grade : "Ungraded";
}
function manualGrade(event) { return eventValue(event, "manual_grade"); }
function verdictStatus(event) {
  if (typeof anatomicalReviewHeld === "function" && anatomicalReviewHeld(event)) return "NEEDS_REVIEW";
  return String(eventValue(event, "verdict_status") || "NOT_AVAILABLE").toUpperCase();
}
function anatomicalReviewHeld(event) {
  const analysis = analysisFor(event);
  if (analysis.inspection_evidence?.schema_version === "inspection_evidence_v1" && analysis.verdict_status === "AUTO_GRADED" && analysis.inspection_evidence.final_grade !== "Ungraded") return false;
  const verification = analysisFor(event).anatomical_verification;
  if (verification?.status === "UNCERTAIN") return true;
  if (verification?.status === "MISSING" && verification.automatic_rejection === true) return false;
  if (verification?.status === "PRESENT") return false;
  const head = analysisFor(event).structural_evidence?.regions?.Head;
  return head?.state === "confirmed_absent" || head?.conflict === true;
}
function anatomicalVerificationRows(event) {
  const candidate = event?.analysis?.anatomical_verification;
  const evidence = candidate && typeof candidate === "object" && !Array.isArray(candidate) ? candidate : {};
  const status = ["PRESENT", "MISSING", "UNCERTAIN", "UNAVAILABLE"].includes(evidence.status) ? evidence.status : "UNAVAILABLE";
  const confidence = value => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1 ? `${(value * 100).toFixed(1)}%` : "Not recorded";
  const reviewReason = evidence.review_reason || (status === "UNCERTAIN" ? evidence.reason : null) || (event?.analysis?.verdict_status === "NEEDS_REVIEW" ? event.analysis.verdict_reason_text : null);
  const supportingEvidence = records => (Array.isArray(records) ? records : []).filter(record => record && typeof record === "object" && !Array.isArray(record)).map(record =>
    [["review_id", "Review"], ["reviewer", "reviewer"], ["source", "type"], ["source_id", "source"], ["fish_id", "Fish"], ["frame_id", "frame"]]
      .filter(([key]) => record[key] != null && record[key] !== "").map(([key, label]) => `${label}: ${record[key]}`).join("; ")).filter(Boolean).join(" | ") || "No independent review evidence recorded";
  const rows = [
    ["Head / Body anatomy", status],
    ["Anatomical verification result", status === "UNCERTAIN" ? "NEEDS REVIEW" : status === "MISSING" && evidence.automatic_rejection === true ? "REJECTED: independently confirmed missing anatomy" : status === "PRESENT" ? "Required anatomy verified; normal grading gates apply" : "UNAVAILABLE"],
    ["Anatomical source track", evidence.fish_id ?? "Not recorded"], ["Anatomical frame ID", evidence.frame_id ?? "Not recorded"],
    ["Secondary verification", evidence.activated === true ? "Activated: Model 2 did not establish Head or Body" : evidence.activated === false && status === "PRESENT" ? "Not activated; primary Model 2 verification used" : evidence.activated === false && status === "UNAVAILABLE" ? "Not activated; primary verification unavailable" : evidence.activated === false && status === "UNCERTAIN" ? "Not activated; primary detection association requires review" : evidence.activated === false ? "Not activated" : "Not recorded"],
  ];
  for (const region of ["Head", "Body", "Tail"]) {
    const primary = evidence.primary?.[region] || {}, part = evidence.parts?.[region] || {};
    const unavailable = primary.status === "unavailable";
    const detection = unavailable ? "UNAVAILABLE" : primary.detected === true ? "DETECTED" : primary.status ? String(primary.status).replaceAll("_", " ").toUpperCase() : primary.detected === false ? "NOT DETECTED" : "UNAVAILABLE";
    rows.push([`Model 2 ${region}`, `${detection}; confidence ${confidence(unavailable ? null : primary.confidence)}${region === "Tail" ? "; optional" : ""}`]);
    rows.push([`Model 2 ${region} association`, primary.detected !== true ? "No accepted detection to associate" : primary.association_valid === true ? `Verified for Fish ${primary.fish_id ?? "(ID not recorded)"}; frame ${primary.frame_id ?? "(ID not recorded)"}` : primary.association_valid === false ? "UNVERIFIED; detection cannot establish anatomy for this fish and frame" : "Not recorded"]);
    if (region === "Tail") continue;
    rows.push([`${region} anatomical state`, ["PRESENT", "MISSING", "UNCERTAIN", "CONFIRMED_ABSENT", "OCCLUDED_OR_OUT_OF_FRAME"].includes(part.state) ? part.state : "UNAVAILABLE"],
      [`${region} verification source`, part.source ? String(part.source).replaceAll("_", " ") : "Not recorded"],
      [`${region} verification confidence`, confidence(part.confidence)],
      [`${region} verification reason`, part.reason || "Anatomical verification was not recorded for this observation."],
      [`${region} supporting independent evidence`, supportingEvidence(part.evidence)]);
  }
  const integrity = event?.analysis?.head_integrity;
  if (integrity?.state) {
    const view = integrity.endpoint_review || {};
    const contact = value => value === true ? "Touches frame" : value === false ? "Inside frame" : "Unresolved";
    rows.push(["Head endpoint", view.anterior_margin_underexposed ? "Inside frame, dark margin obscures visibility" : contact(view.head_contact)], ["Tail endpoint", contact(view.tail_contact)],
      ["Head candidate review", integrity.candidate_review
        ? [integrity.candidate_review.reason?.replaceAll("_", " "),
           integrity.candidate_review.shape_prediction && `Contour resembles a ${integrity.candidate_review.shape_prediction}`,
           integrity.candidate_review.semantic_pixels && `${integrity.candidate_review.semantic_pixels.Head} Head and ${integrity.candidate_review.semantic_pixels.Tail} Tail pixels out of ${integrity.candidate_review.owned_pixels} owned pixels`].filter(Boolean).join(" · ")
        : "No candidate review recorded"],
      ["Head integrity decision", integrity.summary],
      ["Head absence gates withheld", (integrity.failed_rejection_gates || []).map(g => g.reason.replaceAll("_", " ")).join(", ") || "None"],
      ["Final decision", [event.analysis.verdict_reason_code, event.analysis.verdict_reason_text].filter(Boolean).join(" \u00b7 ")]);
    const retry = event.analysis.quality_inference?.association?.crop_recovery;
    if (retry?.anatomy_verifier) rows.push(["Anatomy model (diagnostic only)", retry.anatomy_verifier.status],
      ["Isolated part recovery", [retry.status, retry.reason].filter(Boolean).join(" \u00b7 ").replaceAll("_", " ")]);
  }
  rows.push(["Automatic anatomical rejection", evidence.automatic_rejection === true ? "Applied" : evidence.automatic_rejection === false ? "Not applied" : "Not recorded"],
    ["Anatomical rejection reason", evidence.rejection_reason || "None recorded"],
    ["Evidence supporting rejection", evidence.automatic_rejection === true ? ["Head", "Body"].filter(region => ["MISSING", "CONFIRMED_ABSENT"].includes(evidence.parts?.[region]?.state)).map(region => `${region}: ${evidence.parts[region].source === "head_integrity_v2" ? evidence.parts[region].reason : supportingEvidence(evidence.parts[region].evidence)}`).join(" | ") || "No supporting evidence recorded" : "No anatomical rejection applied"],
    ["Reason for NEEDS REVIEW", reviewReason || "None recorded"],
    ["Anatomical uncertainty causes", Array.isArray(evidence.uncertainty_causes) && evidence.uncertainty_causes.length ? evidence.uncertainty_causes.map(cause => String(cause).replaceAll("_", " ")).join("; ") : "None recorded"],
    ["Verification explanation", evidence.reason || "Anatomical verification was not recorded for this observation."],
    ["MobileSAM / silhouette diagnostic", evidence.geometry?.reason || "No geometry diagnostic recorded"],
    ["Geometry evidence limitation", "Diagnostic only; silhouette geometry is not independently validated to prove anatomical presence or absence."],
    ["Tail policy", "Optional; Tail absence never triggers anatomical rejection"]);
  return rows;
}
function appendAnatomicalVerificationPanel(container, event) {
  const panel = document.createElement("section"); panel.className = "anatomical-verification-panel";
  panel.append(Object.assign(document.createElement("h3"), {textContent: "Head / Body anatomical verification"}));
  appendResultTable(panel, ["Anatomical evidence", "Recorded result"], anatomicalVerificationRows(event));
  container.append(panel);
}
function readableVerdictStatus(value) {
  const labels = { AUTO_GRADED: "Automatically graded", NEEDS_REVIEW: "Needs review", NOT_AVAILABLE: "Verdict status unavailable" };
  return labels[String(value || "").toUpperCase()] || titleCase(value);
}
function conveyorTiming(event) {
  const value = analysisFor(event).conveyor_timing;
  return value && typeof value === "object" && !Array.isArray(value) ? value : null;
}
function readableDecisionDeadlineStatus(value) {
  const labels = { met: "Met", missed: "Missed", not_configured: "Not configured" };
  return labels[String(value || "").toLowerCase()] || "Not recorded";
}
function verdictReason(event) {
  const stored = eventValue(event, "reason_codes");
  const codes = Array.isArray(stored) ? stored.map(String).filter(Boolean) : typeof stored === "string" ? stored.split(",").map((item) => item.trim()).filter(Boolean) : [];
  const code = String(eventValue(event, "verdict_reason_code") || codes[0] || "");
  if (code && !codes.includes(code)) codes.unshift(code);
  return { code, codes, label: codes.join(", ") || code, text: eventValue(event, "verdict_reason_text") };
}
function needsReview(event) { return verdictStatus(event) === "NEEDS_REVIEW"; }
function observedRegions(event) {
  const stored = eventValue(event, "observed_regions");
  if (Array.isArray(stored)) return stored.map((region) => titleCase(region)).filter(Boolean);
  if (typeof stored === "string" && stored.trim()) return stored.split(",").map((region) => titleCase(region.trim())).filter(Boolean);
  const parts = analysisFor(event).part_results || {};
  return ["Body", "Head", "Tail"].filter((region) => parts[region]?.present === true);
}
function coverageText(event) { return scoreText(eventValue(event, "coverage_percentage", "original_weight_coverage", "coverage")); }
function effectiveWeightText(event) {
  const weights = eventValue(event, "effective_weights");
  if (!weights || typeof weights !== "object" || Array.isArray(weights)) return "-";
  const entries = Object.entries(weights).filter(([, value]) => asFraction(value) != null && asFraction(value) > 0);
  return entries.length ? entries.map(([region, weight]) => `${titleCase(region)} ${scoreText(weight)}`).join("; ") : "-";
}
function partFor(event, region) {
  const parts = analysisFor(event).part_results;
  return parts && typeof parts === "object" ? (parts[region] || parts[region.toLowerCase()] || {}) : {};
}
function partStatus(part) {
  if (part && part.visibility_state) return titleCase(String(part.visibility_state).replaceAll("_", " "));
  if (part && part.status) return titleCase(part.status);
  return part?.present ? "Observed" : "Unknown / not observed";
}
function partContribution(part, grade) {
  const contributions = part?.contributions;
  return contributions && typeof contributions === "object" ? contributions[grade] : undefined;
}
function topStatistics(part) {
  const temporal = part?.temporal_statistics;
  return temporal && typeof temporal === "object" && temporal.top_grade_statistics && typeof temporal.top_grade_statistics === "object" ? temporal.top_grade_statistics : {};
}
function latestFeatureRows(event) {
  const rows = ["Body", "Head", "Tail"].map((region) => {
    const part = partFor(event, region);
    if (!part.present) return [region, partStatus(part), "unmeasured"];
    return [region, `${part.grade || "Unknown"} · ${scoreText(part.grade_confidence)}`, "detected"];
  });
  const analysis = analysisFor(event), measuredBrightness = analysis.brightness || {};
  const primaryColor = analysis.whole_fish_feature_measurements?.features?.color;
  const primaryBrightness = primaryColor?.raw_measurements?.mean_value;
  const brightness = measuredBrightness.mean_brightness;
  const brightnessMeasured = measuredBrightness.status === "measured" && typeof brightness === "number" && Number.isFinite(brightness) && brightness >= 0 && brightness <= 100;
  if (primaryColor) {
    const reliable = primaryColor.measurement_reliable === true && typeof primaryBrightness === "number" && Number.isFinite(primaryBrightness) && primaryBrightness >= 0 && primaryBrightness <= 1;
    rows.push(["Brightness", reliable ? `${scoreText(primaryBrightness)} (HSV value)` : "Not measured", reliable ? "detected" : "unmeasured"]);
  } else {
    rows.push(["Brightness", brightnessMeasured ? `${brightness.toFixed(1)}% (HSV value; whole owned mask; ${measuredBrightness.measurement_reliability})` : `Not measured: owned whole-fish mask unavailable${measuredBrightness.reason ? ` · ${measuredBrightness.reason}` : ""}`, brightnessMeasured ? "detected" : "unmeasured"]);
  }
  if (measuredBrightness.status === "measured") {
    rows.push(["Median brightness", Number.isFinite(measuredBrightness.median_brightness) ? `${measuredBrightness.median_brightness.toFixed(1)}%` : "Not measured", "detected"]);
    rows.push(["Brightness variation", Number.isFinite(measuredBrightness.brightness_std) ? `${measuredBrightness.brightness_std.toFixed(1)} percentage points` : "Not measured", "detected"]);
  }
  const oiliness = analysisFor(event).oiliness || {}, shine = oiliness.highlight_fraction_percent;
  const oilinessMeasured = oiliness.status === "measured" && typeof shine === "number" && Number.isFinite(shine) && shine >= 0 && shine <= 100;
  rows.push(["Oiliness (shine proxy)", oilinessMeasured ? `${shine.toFixed(2)}% highlighted surface · ${oiliness.measurement_reliability || "estimated mask"}` : `Not measured · ${oiliness.reason || "Owned whole-fish mask unavailable"}`, oilinessMeasured ? "detected" : "unmeasured"]);
  const damageEvidence = surfaceDamageEvidence(event);
  rows.push(["Cracks", damageEvidence.state, damageEvidence.suspected || damageEvidence.validated ? "detected" : "unmeasured"]);
  const patches = analysisFor(event).surface_damage?.body_openings;
  if (patches) rows.push(["Belly review", patches.status === "unavailable" ? "Unavailable" :
    patches.status === "review_required" ? `${patches.candidates.length} dark body patches · cause unverified` :
    "No large dark patches detected", patches.status === "review_required" ? "detected" : "unmeasured"]);
  const damage = damageEvidence.damage;
  if (damage.structure_counts) {
    const counts = damage.structure_counts;
    rows.push(["Surface shape", `${counts.split_like} split-like · ${counts.line_only} uniform lines · ${counts.inconclusive} inconclusive`, "unmeasured"]);
  }
  if (damage.confirmed_count != null) {
    rows.push(["Crack candidates", `${damage.confirmed_count} confirmed · ${damage.suspected_count} suspected · ${damage.rejected_count} rejected hypotheses`, "detected"]);
    rows.push(["Candidate crack length", damage.total_crack_length_px == null ? "Unavailable" : `${damage.total_crack_length_px.toFixed(2)} px skeleton`, "detected"]);
    rows.push(["Candidate area / density", damage.crack_area_px == null ? "Unavailable" : `${damage.crack_area_px} px² / ${(damage.crack_density*100).toFixed(2)}%`, "detected"]);
    rows.push(["Detection reliability", damage.detection_reliability || "Unavailable", "unmeasured"]);
  }
  return rows;
}
function surfaceDamageEvidence(event) {
  const analysis = event?.analysis || {};
  const nativeSurface = analysis.surface_damage;
  const damage = (nativeSurface?.crack_review ? nativeSurface : analysis.whole_fish_surface_damage || nativeSurface) || {};
  const finite = (value) => typeof value === "number" && Number.isFinite(value);
  const bounds = damage.crop_bounds;
  const validBounds = bounds == null || (Array.isArray(bounds) && bounds.length === 4 && bounds.every(finite) && bounds[0] >= 0 && bounds[1] >= 0 && bounds[2] > bounds[0] && bounds[3] > bounds[1]);
  const limits = !Array.isArray(bounds) ? null : damage.coordinate_space === "original_frame" ? bounds : [0, 0, bounds[2] - bounds[0], bounds[3] - bounds[1]];
  const locations = validBounds && Array.isArray(damage.locations) ? damage.locations.filter((item) => {
    if (!item || typeof item !== "object" || ![item.x, item.y, item.width, item.height].every(finite)) return false;
    const right = item.x + item.width; const bottom = item.y + item.height;
    return item.x >= 0 && item.y >= 0 && item.width > 0 && item.height > 0 && finite(right) && finite(bottom)
      && (!limits || (item.x >= limits[0] && item.y >= limits[1] && right <= limits[2] && bottom <= limits[3]));
  }) : [];
  const provenance = damage.validation_provenance;
  const recordedProvenance = typeof provenance === "string" ? Boolean(provenance.trim()) : Boolean(provenance && typeof provenance === "object" && Object.keys(provenance).length);
  const validated = ["suspected", "validated"].includes(damage.status) && locations.length > 0 && damage.validation_status === "validated" && damage.mask_validated_for_cracks === true && recordedProvenance;
  const suspected = damage.status === "suspected" && locations.length > 0;
  const state = validated ? "Validated Damage" : suspected ? "Suspected Damage" : "No reliable evidence";
  return {damage, locations, validated, suspected, state};
}
function surfaceDamageRows(event) {
  const {damage, locations, validated, suspected, state} = surfaceDamageEvidence(event);
  const structural = event.analysis?.feature_fusion?.structural || {};
  const confirmed = structural.status === "confirmed" && structural.severity_validated === true && structural.source_bound === true && Boolean(structural.validation_provenance && Object.keys(structural.validation_provenance).length);
  const numeric = (value) => typeof value === "number" && Number.isFinite(value) ? String(Number(value.toFixed(3))) : "Unavailable";
  return [
    ["Evidence state", confirmed ? "Confirmed structural evidence" : state],
    ["Validation", confirmed || validated ? "Validated with recorded provenance" : "Not validated for crack classification"],
    ["Severity", confirmed ? structural.severity : validated ? damage.severity || "Unassessed" : "Unassessed; requires expert reference labels"],
    ["Heuristic strength (0-1)", suspected || validated ? `${numeric(damage.confidence)}; not a damage probability` : "Unavailable: no reliable candidate"],
    ["Estimated straight-line support extent", (suspected || validated) && typeof damage.estimated_length_px === "number" && Number.isFinite(damage.estimated_length_px) ? `${numeric(damage.estimated_length_px)} px` : "Unavailable: no reliable candidate"],
    ["Length interpretation", damage.length_method ? String(damage.length_method).replaceAll("_", " ") : "Unvalidated image extent; full biological crack length is not measured"],
    ["Candidate locations", locations.length ? locations.map((item) => `x${numeric(item.x)}, y${numeric(item.y)}, ${numeric(item.width)} x ${numeric(item.height)} px`).join("; ") : "No reliable evidence"],
    ["Location coordinates", damage.coordinate_space || "Unavailable: coordinate provenance not recorded"],
    ["Parent crop in original frame", Array.isArray(damage.crop_bounds) ? damage.crop_bounds.join(", ") : "Unavailable: parent crop was not recorded"],
    ["Mask source", damage.mask_source || "Unavailable: no foreground mask recorded"],
    ["Explanation", damage.reason || "Structural damage evidence was not recorded for this observation."],
    ["Automatic grade effect", confirmed && structural.used_for_grading === true ? String(structural.contribution_reason || "Validated structural rule applied").replaceAll("_", " ") : "None; supporting diagnostic evidence"],
  ];
}
function textureEvidenceRows(event) {
  const analysis = event?.analysis || {};
  const texture = analysis.supporting_image_measurements?.texture || {};
  const mask = analysis.fish_mask || analysis.surface_damage?.mask_metadata || {};
  const sampling = texture.mask_metadata?.sampling || mask.sampling || {};
  const estimatedMask = texture.foreground_estimated === true;
  const unavailable = texture.missing_value_reason || "Texture analysis was not recorded for this observation";
  return [
    ["Texture analysis", texture.status === "measured" ? estimatedMask ? "Measured native-pixel texture; foreground support is estimated" : "Measured diagnostic features" : `Unavailable: ${String(unavailable).replaceAll("_", " ")}`],
    ["Texture mask source", texture.source || mask.source || "Unavailable: no foreground mask recorded"],
    ["Foreground mask status", mask.status || "Unavailable: mask provenance not recorded"],
    ["Foreground sampling", estimatedMask ? "Bounded CPU working grid lifted to native pixels; native boundary is not validated" : sampling.mode === "native" ? "Native ROI grid" : "Unavailable: sampling provenance was not recorded"],
    ["Crack validation", "Texture and foreground segmentation do not validate damage classification"],
  ];
}
function inspectionPerformanceRows(event, metadata = {}) {
  const performance = event?.analysis?.performance || {};
  const frame = event?.analysis?.frame_performance || metadata.frame_performance || {};
  const legacyFrame = metadata.performance || {};
  const context = frame.mask_context || legacyFrame.mask_context || performance.mask_context || {};
  const report = performance.compute_report || frame.compute_report || legacyFrame.compute_report || {};
  const number = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0 ? `${Number(value.toFixed(3))} ms` : "Unavailable: stage timing was not recorded";
  const count = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0 ? String(value) : "Unavailable: count was not recorded";
  const rows = [
    ["Fish observation scope", performance.scope || performance.timing_scope || "Legacy stage scope; shared model calls may cover several fish"],
    ["Shared frame Model 1 inference", number(frame.model1_inference_ms ?? performance.model1_inference_ms)],
    ["Model 2 inference", `${number(performance.model2_inference_ms)}; ${performance.model2_inference_scope || "scope not recorded"}`],
    ["Fish color extraction", number(performance.color_processing_ms)],
    ["Fish texture extraction", number(performance.texture_processing_ms)],
    ["Fish geometry and width analysis", number(performance.geometry_processing_ms)],
    ["Fish structural damage analysis", number(performance.structural_damage_ms ?? performance.damage_processing_ms)],
    ["Fish grading policy, excluding features", number(performance.grading_policy_ms)],
    ["Fish grading engine, enclosing features", number(performance.grading_engine_ms)],
    ["Legacy HSV/evidence-preparation timing", number(performance.hsv_processing_ms)],
    ["Recorded frame-scope wall time", number(frame.total_processing_ms ?? legacyFrame.total_processing_ms ?? performance.total_processing_ms)],
    ["Shared frame segmentation pipeline", number(frame.segmentation_processing_ms ?? context.segmentation_ms)],
    ["Shared frame GrabCut", number(frame.foreground_grabcut_ms)],
    ["Shared frame mask preprocessing", number(frame.mask_preprocessing_ms)],
    ["Shared frame mask-cache lookup", number(frame.mask_cache_lookup_ms ?? context.lookup_ms)],
    ["Shared frame annotation rendering", number(frame.annotation_rendering_ms)],
    ["Shared frame JPEG encoding", number(frame.jpeg_encoding_ms)],
    ["Segmentation backend", frame.segmentation_backend || "Unavailable: backend was not recorded; CUDA inference does not imply GPU segmentation"],
    ["Frame segmentation attempts", count(context.segmentation_calls)],
    ["Frame actual CPU GrabCut invocations", count(context.grabcut_executions)],
    ["Frame mask-cache hits", count(context.cache_hits)],
    ["Frame mask-cache misses", count(context.cache_misses)],
    ["Frame feature-cache hits", count(context.feature_cache_hits)],
    ["Frame mask-projection fallbacks", count(context.projection_fallbacks)],
    ["Frame native ROI pixels processed", count(context.native_pixels_processed)],
    ["Frame CPU working-grid pixels processed", count(context.working_pixels_processed)],
    ["Frame bounded-mask executions", count(context.downsized_calls)],
    ["Frame rejected masks", count(context.segmentation_rejections)],
    ["Frame segmentation failures", count(context.generation_failures)],
    ["Frame segmentation-setting fallbacks", count(context.settings_fallbacks)],
  ];
  const gpu = frame.gpu_memory || {};
  const bytes = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0 ? `${Number((value / 1048576).toFixed(2))} MiB` : "Unavailable: GPU memory was not measured";
  rows.push(["Recorded process GPU allocation", bytes(gpu.allocated_bytes ?? gpu.current_allocated_bytes)]);
  rows.push(["Recorded process GPU peak allocation", bytes(gpu.peak_allocated_bytes)]);
  rows.push(["GPU memory scope", gpu.scope || gpu.measurement_scope || gpu.reason || "Unavailable: per-process memory scope was not recorded; device-wide training usage is not attributed to this fish"]);
  rows.push(["GPU peak memory scope", gpu.peak_scope || "Unavailable: peak scope was not recorded; a process-lifetime peak is not a per-inspection peak"]);
  const device = report.device;
  rows.push(["Inference device", device ? `${device}${report.device_name ? ` (${report.device_name})` : ""}` : "Unavailable: inspection compute report was not recorded"]);
  rows.push(["FP16", typeof report.fp16_enabled === "boolean" ? report.fp16_enabled ? "Enabled" : "Off" : "Unavailable: precision status was not recorded"]);
  rows.push(["Hardware / precision explanation", report.fallback_reason || report.fp16_reason || (device ? "Recorded inspection compute configuration" : "Inspect live runtime diagnostics for current hardware status")]);
  const full = legacyFrame;
  const fps = full.processing_fps;
  rows.push(["Upload processing speed", typeof fps === "number" && Number.isFinite(fps) && fps >= 0 ? `${Number(fps.toFixed(2))} FPS` : "Unavailable: measured upload processing rate was not recorded; source/capture FPS is not throughput"]);
  rows.push(["Upload elapsed time", number(full.total_processing_ms ?? full.wall_time_ms ?? full.total_ms)]);
  rows.push(["Timing scope", frame.timing_scope || performance.timing_scope || full.timing_scope || "Recorded host stage durations; frame inference may be shared by several fish. Capture-to-display latency is not measured."]);
  rows.push(["Timing interpretation", "Frame costs are shared across fish. Grading-engine and legacy HSV durations can enclose feature work; do not sum nested stages or add repeated frame totals. A missing FPS value is not inferred from inference-only latency."]);
  const hasTiming = [performance, frame, legacyFrame].some((group) => Object.entries(group).some(([key, value]) => key.endsWith("_ms") && typeof value === "number" && Number.isFinite(value) && value >= 0));
  return hasTiming || Object.keys(context).length ? rows : [["Stage timings", "Unavailable: stage durations and cache activity were not recorded for this observation"], ...rows.filter(([label]) => ["Inference device", "FP16", "Hardware / precision explanation", "Upload processing speed", "Timing scope", "Timing interpretation"].includes(label))];
}
function bodyWidthRows(event) {
  const width = event?.analysis?.body_width || {};
  const fishGeometry = event?.analysis?.fish_geometry || {};
  const physical = fishGeometry.physical_calibration || {};
  const sampling = fishGeometry.sampling || {};
  const estimated = ["bounded_working_grid", "mobilesam_candidate"].includes(sampling.mode) && sampling.estimated === true;
  const samEstimated = estimated && sampling.mode === "mobilesam_candidate";
  const candidates = fishGeometry.candidate_measurements || {};
  const measured = fishGeometry.status === "measured" && !estimated;
  const physicalApplied = measured && physical.validated === true && physical.status === "Applied";
  const wholeBox = pixelBox(event?.bbox || event?.analysis?.model1_detection?.bbox);
  const bodyParts = (event?.parts || []).filter((part) => (part.region || part.part) === "Body");
  const bodyPart = bodyParts.reduce((best, part) => !best || Number(part.confidence ?? part.evidence_score ?? 0) > Number(best.confidence ?? best.evidence_score ?? 0) ? part : best, null);
  const bodyBox = pixelBox(bodyPart?.bbox);
  const numberText = (value) => typeof value === "number" && Number.isFinite(value) ? String(Number(value.toFixed(4))) : "Unavailable";
  const dimensions = (x, y) => typeof x === "number" && Number.isFinite(x) && typeof y === "number" && Number.isFinite(y) ? `${numberText(x)} x ${numberText(y)} px` : "Unavailable";
  const reference = Array.isArray(width.normal_reference_range) && width.normal_reference_range.length === 2 ? width.normal_reference_range.map(numberText).join(" - ") : "Not calibrated";
  const reasons = Array.isArray(width.reliability_reasons) ? width.reliability_reasons.filter(Boolean).map((reason) => String(reason).replaceAll("_", " ")).join("; ") : "";
  const points = typeof width.class_c_supporting_points === "number" && Number.isFinite(width.class_c_supporting_points) ? `${numberText(width.class_c_supporting_points)} / 10` : width.score_status || "Unavailable";
  const contributed = width.score_contributed === true ? "Yes" : width.score_contributed === false ? "No" : "Unavailable";
  const geometryReasons = Array.isArray(fishGeometry.reasons) ? fishGeometry.reasons.filter(Boolean).map((reason) => String(reason).replaceAll("_", " ")).join("; ") : "No per-fish silhouette measurement recorded";
  const geometryNumber = (value) => measured ? numberText(value) : "Unavailable";
  const estimateText = (value) => typeof value === "number" && Number.isFinite(value) && value > 0 ? numberText(value) : "Unavailable";
  const estimateRows = estimated && Object.keys(candidates).length ? [
    [samEstimated ? "Estimated fish length (px; experimental SAM)" : "Estimated fish length (px; sampled mask)", estimateText(candidates.fish_length_px)],
    [samEstimated ? "Estimated maximum body width (px; experimental SAM)" : "Estimated maximum body width (px; sampled mask)", estimateText(candidates.max_body_width_px)],
    ["Estimated relative body width ratio", estimateText(candidates.relative_width_ratio)],
    ["Estimate interpretation", samEstimated ? "Native-pixel estimates from an experimental MobileSAM candidate; fish ownership and anatomical boundaries are not validated. Excluded from centimeters and width grading." : "Native-pixel estimates from a bounded CPU foreground grid; not validated anatomical measurements. Reliability restrictions still apply. Excluded from centimeters and width grading."],
  ] : [];
  const samplingRows = samEstimated ? [
    ["Original-frame candidate mask grid", Array.isArray(sampling.native_shape) ? dimensions(sampling.native_shape[1], sampling.native_shape[0]) : "Unavailable"],
    ["Candidate mask ownership", "Not independently validated; native resolution does not validate fish identity or anatomical boundaries"],
  ] : estimated ? [
    ["Native ROI mask grid", Array.isArray(sampling.native_shape) ? dimensions(sampling.native_shape[1], sampling.native_shape[0]) : "Unavailable"],
    ["CPU working mask grid", Array.isArray(sampling.working_shape) ? dimensions(sampling.working_shape[1], sampling.working_shape[0]) : "Unavailable"],
    ["Boundary sampling footprint", Array.isArray(sampling.boundary_sampling_footprint_native_px) ? `${numberText(sampling.boundary_sampling_footprint_native_px[0])} x ${numberText(sampling.boundary_sampling_footprint_native_px[1])} native pixels per working-grid pixel` : "Unavailable"],
    ["Sampling uncertainty interpretation", sampling.uncertainty_interpretation || "Working-grid footprint is not a validated anatomical error bound"],
  ] : [];
  const physicalRows = physicalApplied && typeof fishGeometry.fish_length_cm === "number" && Number.isFinite(fishGeometry.fish_length_cm) && typeof fishGeometry.max_body_width_cm === "number" && Number.isFinite(fishGeometry.max_body_width_cm)
    ? [["Physical length (cm)", numberText(fishGeometry.fish_length_cm)], ["Physical maximum body width (cm)", numberText(fishGeometry.max_body_width_cm)]] : [];
  return [
    ["Measured fish length (px)", geometryNumber(fishGeometry.fish_length_px)],
    ["Maximum body width (px)", geometryNumber(fishGeometry.max_body_width_px)],
    ["Relative body width ratio", geometryNumber(fishGeometry.relative_width_ratio)],
    ...estimateRows,
    ...samplingRows,
    ["Fish measurement status", fishGeometry.status || "unavailable"],
    ["Fish measurement reliability", [fishGeometry.reliability || "Unavailable", geometryReasons].filter(Boolean).join(": ")],
    ["Measurement validation", !estimated && fishGeometry.measurement_validated === true ? "Validated" : "Not validated for anatomical measurement or width grading"],
    ["Body measurement source", fishGeometry.body_region_source === "associated_body_segmentation" ? "Associated Body segmentation" : fishGeometry.body_region_source === "associated_body_bbox_longitudinal_region" ? "Silhouette across the associated Body detection" : "Unavailable"],
    ["Fish measurement method", String(fishGeometry.method || "Unavailable").replaceAll("_", " ")],
    ["Fish orientation (degrees)", geometryNumber(fishGeometry.orientation_degrees)],
    ["Measurement overlay", measured && fishGeometry.visualization?.measured === true ? `${fishGeometry.visualization.status === "validated" ? "Validated" : "Estimated"} axes recorded; enable Show Measurements to inspect` : fishGeometry.candidate_visualization?.status === "estimated" ? "Estimated native-image geometry recorded; enable Show Measurements to inspect supported axes" : "Unavailable: no supported measurement endpoints recorded"],
    ["Physical calibration", samEstimated ? "Not applied: experimental mask ownership and anatomical boundary are not validated" : estimated ? "Not applied: sampled foreground boundary is not validated" : [physical.status || "Not calibrated", physical.reason ? String(physical.reason).replaceAll("_", " ") : ""].filter(Boolean).join(": ")],
    ...physicalRows,
    ["Silhouette measurement used for grading", !estimated && fishGeometry.used_for_grading === true ? "Yes" : "No"],
    ["Whole-fish bounding box", dimensions(width.whole_fish_width_px ?? wholeBox?.width, width.whole_fish_height_px ?? wholeBox?.height)],
    ["Body bounding box", dimensions(width.body_width_px ?? bodyBox?.width, width.body_height_px ?? bodyBox?.height)],
    ["Bounding-box interpretation", "Axis-aligned approximations; separate from silhouette length and perpendicular body width"],
    ["Whole-fish measured ROI", dimensions(width.whole_fish_roi_width_px, width.whole_fish_roi_height_px)],
    ["Body measured ROI", dimensions(width.body_roi_width_px, width.body_roi_height_px)],
    ["Relative width proxy", numberText(width.relative_width_proxy)],
    ["Proxy measurement source", String(width.relative_width_proxy_source || "Not recorded").replaceAll("_", " ")],
    ["Measurement status", width.measurement_status || (width.status === "measured" ? "Measured" : "Missing Detection")],
    ["Orientation", width.orientation || "Unknown"],
    ["Measurement reliability", [width.reliability || "Unavailable", reasons].filter(Boolean).join(": ")],
    ["Calibration status", width.calibration_status || (width.score_status === "Calibrated" ? "Calibrated" : "Not Calibrated")],
    ["Normal reference range", reference],
    ["Width abnormality", width.width_abnormality || "Unavailable"],
    ["Class C supporting points", points],
    ["Contributed to final grade", [contributed, width.contribution_reason ? String(width.contribution_reason).replaceAll("_", " ") : ""].filter(Boolean).join(": ")],
    ["Actual combined-score contribution", numberText(event?.analysis?.geometric_support?.applied_score_shift ?? width.applied_body_score_shift)],
  ];
}
function acknowledgeLiveDisplay(session, event, grade, node) {
  if (!session || !event?.fish_number || !grade || !globalThis.requestAnimationFrame || document.hidden) return;
  const seen = acknowledgeLiveDisplay.seen ??= new Map();
  const key = JSON.stringify([session, event.track_id, grade]);
  if (seen.has(key)) return;
  if (seen.size >= 2048) seen.delete(seen.keys().next().value);
  seen.set(key, true);
  requestAnimationFrame(() => {
    if (document.hidden || !node.isConnected || !node.getClientRects().length) {
      seen.delete(key);
      return;
    }
    // A render opportunity is observable. The server timestamps receipt on its own clock.
    performance.clearMarks?.("tamban-verdict-displayed");
    performance.mark?.("tamban-verdict-displayed", {detail: {session, track: event.track_id, grade}});
    const query = new URLSearchParams({session_id: session, track_id: event.track_id, grade});
    fetch(`/api/status/displayed?${query}`, {method: "POST"}).catch(() => seen.delete(key));
  });
}
function renderLatest(data) {
  const evidenceKey = JSON.stringify([data.durable_session?.session_id ?? data.session_id, data.latest_event || data.current_detection, data.runtime_mode]);
  if (latestEvidenceKey === evidenceKey) return;
  latestEvidenceKey = evidenceKey;
  const event = data.latest_event || data.current_detection; const hasEvent = Boolean(event); const liveTrack = Boolean(event?.live_track); const status = verdictStatus(event); const aiGrade = aiFinalGrade(event); const support = weightedFinalSupport(event); const evidence = model2BestEvidence(event); const reason = verdictReason(event);
  elements.resultEmpty.classList.toggle("hidden", hasEvent); elements.resultActive.classList.toggle("hidden", !hasEvent); elements.latestVerdictDetails.classList.toggle("hidden", !hasEvent);
  const reviewed = Boolean(event?.manual_override && event?.manual_grade);
  const provisional = reviewed ? null : globalThis.TambanProvisional?.read(event,aiGrade);
  const locked = event?.grade_locked === true || event?.analysis?.grade_lock?.locked === true;
  const pending = !locked && (event?.grade_state === "pending" ||
    (liveTrack && !event?.grade_state && !event?.counted && !event?.fish_number));
  const progress = provisional?.grade ? "Provisionally Graded"
    : event?.analysis?.observation_count > 0 ? "Collecting Evidence"
    : event?.lifecycle === "Candidate" ? "Detecting" : "Analyzing";
  const outcome = pending ? progress : reviewed ? "Manually Reviewed"
    : aiGrade === "Ungraded" ? "Needs Review" : aiGrade === "Rejected" ? "Rejected" : "Automatically Graded";
  const latestBadge = globalThis.document?.getElementById?.("latest-provisional");
  latestBadge?.replaceChildren();
  if (data.runtime_mode !== "part_preview") globalThis.TambanProvisional?.badge(latestBadge,provisional);
  const verdictClass = pending ? "neutral" : aiGrade === "Rejected" ? "error" : aiGrade === "Ungraded" || needsReview(event) ? "warning" : "healthy";
  elements.decision.className = `decision ${hasEvent ? verdictClass : "neutral"}`;
  const save = event?.persistence?.state;
  const saveLabel = save === "failed" ? " · Save failed" : save === "pending" ? " · Saving" : "";
  elements.decision.textContent = hasEvent ? outcome + saveLabel : "Waiting";
  if (save === "failed") elements.decision.className = "decision error";
  const session = event?.session_id ?? data.session_id ?? data.durable_session?.session_id;
  if (!pending && data.runtime_mode !== "part_preview" && typeof acknowledgeLiveDisplay === "function")
    acknowledgeLiveDisplay(session, event, aiGrade, elements.decision);
  const previousAudit = elements.latestFeatures.querySelector?.(".decision-audit[open]");
  const auditKey = JSON.stringify([event?.session_id ?? data.session_id,event?.track_id ?? event?.id]);
  const keepAuditOpen = previousAudit?.dataset.observation === auditKey;
  elements.latestFeatures.replaceChildren();
  $("result-panel").style.setProperty("--grade-color", gradeColors[pending ? "Ungraded" : aiGrade] || gradeColors.Ungraded);
  if (data.runtime_mode === "part_preview") {
    elements.resultEmpty.classList.remove("hidden");
    elements.resultActive.classList.add("hidden");
    elements.latestVerdictDetails.classList.add("hidden");
    elements.resultEmptyTitle.textContent = "Part evidence preview";
    elements.resultEmptyCopy.textContent = "Raw part detections do not establish a whole-fish grade.";
    elements.decision.textContent = "Research";
    elements.decision.className = "decision warning";
    elements.latestFeatures.replaceChildren();
    elements.classificationPolicy.textContent = "Fish counting and final grading are disabled in this mode.";
    return;
  }
  elements.resultEmptyTitle.textContent = "No fish inspected yet";
  elements.resultEmptyCopy.textContent = "The latest automatic grade will appear here.";
  if (!hasEvent) return;
  if (typeof appendAnatomicalVerificationPanel === "function") appendAnatomicalVerificationPanel(elements.latestFeatures, event);
  if (typeof latestFeatureRows === "function") appendResultTable(elements.latestFeatures, ["Surface feature", "Recorded result"], latestFeatureRows(event).filter(([name]) => ["Brightness", "Oiliness (shine proxy)", "Cracks"].includes(name)).map(row => row.slice(0, 2)));
  const latestAudit = globalThis.TambanProvisional?.renderAudit?.(elements.latestFeatures,event,aiGrade);
  if (latestAudit) {
    latestAudit.dataset.observation = auditKey;
    latestAudit.open = keepAuditOpen;
  }
  elements.resultFish.textContent = event.fish_number ? operatorFishLabel(event, "live") : (pending ? "Active fish" : "Inspection");
  elements.resultLabel.textContent = pending ? (provisional?.grade ? "Provisional" : "Analyzing") : reviewed ? event.manual_grade : aiGrade;
  const verdictLabel = elements.resultLabel.closest(".grade-readout")?.querySelector("span");
  if (verdictLabel) verdictLabel.textContent = pending ? "Inspection state" : "Final grade";
  const finalSupport = pending || reviewed || aiGrade === "Ungraded" ? null : support;
  elements.confidence.textContent = scoreText(finalSupport); elements.confidenceBar.style.width = `${Math.max(0, Math.min(100, (asFraction(finalSupport) || 0) * 100))}%`;
  const confidenceLabel = elements.confidence.closest("div")?.querySelector("dt"); if (confidenceLabel) confidenceLabel.textContent = provisional?.grade ? "Provisional support" : "Weighted final support";
  if (provisional?.grade) elements.confidence.textContent = provisional.percent;
  const anatomy = globalThis.document?.getElementById?.("latest-owned-parts");
  const usable = globalThis.document?.getElementById?.("latest-usable-count");
  if (anatomy) anatomy.textContent = observedRegions(event).join(", ") || "None recorded";
  const observations = event.analysis?.temporal_stability?.evidence_bearing_frame_count ?? event.analysis?.observation_count;
  if (usable) usable.textContent = Number.isInteger(observations) ? String(observations) : "Unavailable";
  elements.resultProcessing.textContent = formatMs(event.processing_time_ms); elements.resultTime.textContent = liveTrack ? "Live track" : formatTime(event.timestamp);
  elements.latestVerdictStatus.textContent = outcome; elements.latestVerdictReason.textContent = provisional
    ? [provisional.primary, provisional.otherReasons].filter(Boolean).join(" · ")
    : reason.text || reason.label || "No decision reason recorded.";
  elements.latestDetectionConfidence.textContent = scoreText(model1Confidence(event)); elements.latestModel2Evidence.textContent = `${evidence.grade || "-"} ${scoreText(evidence.score)}`; elements.latestCoverage.textContent = `${coverageText(event)} (${observedRegions(event).join(" / ") || "no regions"})`; elements.latestEffectiveWeights.textContent = effectiveWeightText(event);
  elements.classificationPolicy.textContent = "";
}

function kpiCard(label, value, note, emphasis = false, cache = kpiCards) {
  let record = cache.get(label);
  if (!record) {
    const card = document.createElement("article");
    const labelEl = document.createElement("span"); labelEl.className = "kpi-label"; labelEl.append(document.createElement("i"), document.createTextNode(label));
    const valueEl = document.createElement("strong");
    const noteEl = document.createElement("small");
    card.append(labelEl, valueEl, noteEl);
    record = { card, valueEl, noteEl };
    cache.set(label, record);
  }
  record.card.className = `kpi-card${emphasis ? " emphasis" : ""}`;
  record.card.style.setProperty("--grade-color", gradeColors[label] || theme.getPropertyValue("--ocean-700").trim());
  const nextValue = String(value);
  if (record.valueEl.textContent !== nextValue) record.valueEl.textContent = nextValue;
  if (record.noteEl.textContent !== note) record.noteEl.textContent = note;
  return record.card;
}

function reconcileCards(container, cache, cards, makeCard) {
  const wanted = new Set(cards.map(([name]) => name));
  for (const [name, record] of cache) {
    if (!wanted.has(name)) {
      record.card.remove();
      cache.delete(name);
    }
  }
  if (!container) return;
  cards.forEach((cardData, index) => {
    const card = makeCard(cardData);
    if (container.children[index] !== card) container.insertBefore(card, container.children[index] || null);
  });
}
function renderKpis(data) {
  const counters = data.counters || {}; const grades = data.quality_counters || {}; const total = Number(counters.total || 0);
  const processingTiming = data.runtime_diagnostics?.performance?.timings?.total_processing;
  const latency = processingTiming?.mean ?? data.analytics?.average_processing_time_ms;
  const cards = [
    ["Completed fish", total, "Current session", true],
    ["Processing FPS", `${Number(data.live_frame_status?.processing_fps ?? data.fps ?? 0).toFixed(1)}`, "AI-processed frames per second"],
    ["Latency", latency == null ? "Not measured" : `${Number(latency).toFixed(0)} ms`, "Average frame processing time"],
    ["Detection threshold", formatPercent(Number(data.detection_confidence_threshold) * 100), "Model 1 confidence"],
  ];
  elements.kpiGrid.querySelector(".metric-waiting")?.remove();
  if (data.runtime_mode === "part_preview") {
    cards[0] = ["Fish detected", "—", "Counting disabled in part preview", true];
  }
  reconcileCards(elements.kpiGrid, kpiCards, cards, ([label, value, note, emphasis]) => kpiCard(label, value, note, Boolean(emphasis)));
  reconcileCards($("secondary-kpi-grid"), secondaryKpiCards, [], ([label, value, note]) => kpiCard(label, value, note, false, secondaryKpiCards));
  elements.threshold.textContent = formatPercent(Number(data.detection_confidence_threshold) * 100);
}

function featureUseFor(event, component) {
  const analysis = analysisFor(event);
  const evidence = analysis.inspection_evidence;
  const record = evidence?.utilization?.[component];
  if (record) {
    const field = component === "size" ? evidence.geometry : evidence[component];
    const fusion = analysis.supporting_feature_fusion?.components?.[component];
    return {...record,
      reliability: field?.measurement_reliability ?? field?.detection_reliability ?? field?.reliability,
      calibration: fusion?.reference_validated ?? fusion?.calibration_validated ?? field?.calibration_status ?? (component === "size" ? analysis.body_width?.calibration_status : undefined)};
  }
  const fusion = decisionFusionEvidence(event);
  const key = component === "crack" ? "cracks" : component;
  const feature = fusion?.features?.[key];
  if (!feature) return null;
  return {
    calculated: feature.extracted,
    eligible: feature.eligible,
    applied: feature.used_for_grading,
    policy_weight: fusion.configured_weights?.[key],
    effective_weight: fusion.effective_weights?.[key],
    actual_weighted_contribution: feature.weighted_class_contributions,
    reason: feature.reasons?.join(" · "),
    reliability: feature.reliability,
    calibration: feature.calibration_validated,
  };
}
function renderFeatureCounters() {
  const panel = $("feature-monitor");
  if (!panel.open || panel.classList.contains("hidden")) return;
  const {rows, scope} = resultDatasets[resultsSource];
  const features = Object.entries(featureComponents).map(([key, name]) => {
    const records = rows.map(event => ({event, use: featureUseFor(event, key)})).filter(({use}) => use);
    return {key, name, records, calculated: records.filter(({use}) => use.calculated === true).length,
      eligible: records.filter(({use}) => use.eligible === true).length, applied: records.filter(({use}) => use.applied === true).length,
      weights: [...new Set(records.map(({use}) => use.policy_weight).filter(Number.isFinite))]};
  });
  const selection = resultsSelection[resultsSource];
  const observationRows = resultsSource === "live" ? Object.entries(latestStatus?.feature_counters || {}) : [];
  const detail = features.find(({key}) => key === featureComponent);
  const visibleRecords = detail?.records.slice(-10).reverse() || [];
  const selectedRecord = detail?.records.find(({event}) => String(fishZoomId(event)) === selection);
  if (selectedRecord && !visibleRecords.includes(selectedRecord)) visibleRecords.unshift(selectedRecord);
  const signature = JSON.stringify([scope, rows.length, featureComponent, selection, observationRows,
    features.map(({key, records, calculated, eligible, applied, weights}) => [key, records.length, calculated, eligible, applied, weights]),
    visibleRecords.map(({event, use}) => [fishZoomId(event), use.applied, use.effective_weight, use.actual_weighted_contribution, use.reason, use.reliability, use.calibration])]);
  if (signature === featureMonitorKey) return;
  featureMonitorKey = signature;
  const grid = elements.featureCounterGrid;
  const focusedComponent = grid.contains(document.activeElement) ? document.activeElement.dataset.feature : null;
  grid.replaceChildren();
  const empty = $("feature-empty");
  empty.classList.toggle("hidden", rows.length > 0);
  const detailPanel = $("feature-monitor-detail");
  detailPanel.replaceChildren();
  detailPanel.classList.toggle("hidden", !rows.length || !detail);
  if (rows.length) for (const {key, name, records, calculated, eligible, applied, weights} of features) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "feature-counter";
    card.dataset.feature = key;
    card.setAttribute("aria-pressed", String(key === featureComponent));
    const mask = key === "mobilesam";
    const policy = mask ? "Measurement support" : weights.length === 1 ? `Policy ${scoreText(weights[0])}` : weights.length > 1 ? "Policy varies" : "Policy not recorded";
    const used = mask ? eligible : applied;
    const utilization = records.length ? Math.round(100 * used / rows.length) : null;
    const progress = document.createElement("progress");
    progress.max = 100;
    progress.value = utilization ?? 0;
    progress.hidden = utilization == null;
    progress.setAttribute("aria-label", `${name} utilization`);
    card.append(Object.assign(document.createElement("span"), {textContent: name}),
      Object.assign(document.createElement("small"), {textContent: policy}),
      Object.assign(document.createElement("strong"), {textContent: utilization == null ? "Not recorded" : `${used} ${mask ? "supported" : "applied"} · ${utilization}%`}),
      progress,
      Object.assign(document.createElement("small"), {textContent: records.length
        ? `${calculated} calculated · ${eligible} eligible${records.length < rows.length ? ` · ${rows.length - records.length} unrecorded` : ""}`
        : "No utilization data"}));
    card.addEventListener("click", () => {
      featureComponent = featureComponent === key ? null : key;
      renderFeatureCounters();
    });
    grid.append(card);
  }
  if (focusedComponent) grid.querySelector(`[data-feature="${focusedComponent}"]`)?.focus({preventScroll: true});
  if (rows.length && detail) {
    const mask = detail.key === "mobilesam";
    detailPanel.append(Object.assign(document.createElement("h3"), {textContent: detail.name}));
    const note = mask ? "Mask utilization tracks measurement support. Direct grading weight is zero."
      : "Utilization is the share of completed fish with a recorded application. Effective weights and contributions come from individual decisions.";
    detailPanel.append(Object.assign(document.createElement("p"), {className: "muted", textContent: note}));
    if (visibleRecords.length) {
      if (detail.records.length > visibleRecords.length) detailPanel.append(Object.assign(document.createElement("p"), {
        className: "muted", textContent: "Recent recorded uses and the selected fish. Open any inspection result to see its full evidence.",
      }));
      appendResultTable(detailPanel, ["Fish", "Use", "Effective weight", "Contribution", "Reliability", "Calibration", "Reason"], visibleRecords.map(({event, use}) => [
        operatorFishLabel(event, resultsSource),
        use.applied ? (mask ? "Supported applied evidence" : "Applied") : use.eligible ? (mask ? "Supported measurement" : "Eligible") : use.calculated ? "Calculated · excluded" : "Unavailable",
        mask ? "Measurement support" : Number.isFinite(use.effective_weight) ? scoreText(use.effective_weight) : "—",
        !mask && use.applied ? Object.entries(use.actual_weighted_contribution || {}).filter(([, value]) => Number.isFinite(value))
          .map(([grade, value]) => `${grade} ${(100 * value).toFixed(1)} pts`).join(" · ") || "—" : "—",
        typeof use.reliability === "number" ? scoreText(use.reliability) : use.reliability ? titleCase(String(use.reliability).replaceAll("_", " ")) : "—",
        use.calibration === true ? "Validated" : use.calibration === false ? "Unvalidated" : use.calibration || "—",
        use.reason || "—",
      ]));
    } else detailPanel.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "No recorded decisions for this component."}));
  }
  const legacy = $("feature-legacy");
  legacy.classList.toggle("hidden", !rows.length || !observationRows.length);
  $("feature-legacy-data").replaceChildren();
  if (!legacy.classList.contains("hidden") && legacy.open) {
    appendResultTable($("feature-legacy-data"), ["Feature", "Coverage", "Evidence"], observationRows.map(([name, info]) =>
      [name, info.available ? `${info.count || 0} / ${info.total ?? "—"} ${info.basis || "observed"}` : "Unavailable", info.source]));
  }
}

function detectedFeatures(event) {
  const regions = [...new Set((event?.parts || []).map((part) => part.region).filter(Boolean))];
  return regions.length ? regions.join(", ") : "No Model 2 regions";
}
function historyCell(value, className = "") {
  const cell = document.createElement("td");
  cell.textContent = value == null || value === "" ? "—" : String(value);
  if (className) cell.className = className;
  if (className === "grade-cell") cell.style.setProperty("--grade-color", gradeColors[value] || gradeColors.Ungraded);
  return cell;
}
function fishHistoryCell(event) {
  const cell = document.createElement("td");
  const button = document.createElement("button");
  button.type = "button";
  button.className = "history-open";
  button.textContent = operatorFishLabel(event);
  button.setAttribute("aria-label", `Open full analysis for ${button.textContent}`);
  button.addEventListener("click", () => openHistoryAnalysis(event));
  cell.append(button);
  return cell;
}
function labelHistoryRows(body) {
  const table = body.closest("table");
  table.setAttribute("role", "table");
  table.setAttribute("aria-label", body === elements.historyBody ? "Inspection history" : body === elements.reviewBody ? "Review queue" : "Recent inspections");
  const headings = [...table.querySelectorAll("thead th")].map((header) => header.textContent.trim());
  table.querySelectorAll("thead, tbody").forEach((group) => group.setAttribute("role", "rowgroup"));
  table.querySelectorAll("tr").forEach((row) => row.setAttribute("role", "row"));
  body.querySelectorAll("tr").forEach((row) => {
    [...row.children].forEach((cell, index) => {
      cell.dataset.label = headings[index] || "Detail";
      cell.setAttribute("role", "cell");
    });
  });
}
function resultGrade(event) {
  if (typeof anatomicalReviewHeld === "function" && anatomicalReviewHeld(event) && !manualGrade(event)) return "Ungraded";
  const grade = manualGrade(event) || aiFinalGrade(event);
  return sessionGradeBuckets.includes(grade) ? grade : "Ungraded";
}
function automaticResultGrade(event) {
  const grade = aiFinalGrade(event);
  return !anatomicalReviewHeld(event) && sessionGradeBuckets.includes(grade) ? grade : "Ungraded";
}
function resultValue(value) {
  if (value == null || value === "") return "—";
  if (typeof value === "number") return Number.isFinite(value) ? String(Math.round(value * 100) / 100) : "—";
  return String(value);
}
function resultEvidenceRows(event, grade = resultGrade(event)) {
  const analysis = event?.analysis && typeof event.analysis === "object" ? event.analysis : {};
  const detection = analysis.model1_detection && typeof analysis.model1_detection === "object" ? analysis.model1_detection : {};
  const weights = analysis.effective_weights || analysis.weighted_weights || {};
  const parts = Array.isArray(event?.parts) ? event.parts : [];
  const geometry = analysis.geometric_support || {};
  return [
    ["Grading method", analysis.decision_audit?.decision_method || analysis.verdict_source || "Not recorded"],
    ...(globalThis.TambanProvisional?.rows(globalThis.TambanProvisional.read(event,grade)) || []),
    ["Model 1 detection", scoreText(detection.confidence ?? event?.final_confidence)],
    ...["Body", "Head", "Tail"].map((region) => {
      const part = analysis.part_results?.[region];
      return [`Model 2 ${region}`, part?.present ? `${part.grade || "Observed"} · ${scoreText(part.grade_confidence)} part confidence` : partEvidenceText(parts, region)];
    }),
    ["Effective weights", Object.keys(weights).length ? Object.entries(weights).map(([key, value]) => `${key}: ${resultValue(value)}`).join(" · ") : effectiveWeightText(event)],
    ["Original weighted classification", geometry.original_grade || "Not recorded"],
    ["Original weighted support", scoreText(geometry.original_support)],
    ["Final combined support", scoreText(weightedFinalSupport(event))],
    ["Ungraded reason", grade === "Ungraded" ? (verdictReason(event).text || analysis.verdict_reason_text || "Evidence was missing or unreliable.") : "—"],
  ];
}
function partEvidenceText(parts, region) {
  const matches = parts.filter((part) => String(part?.region || "").toLowerCase() === region.toLowerCase());
  if (!matches.length) return "Not Detected";
  const best = matches.reduce((item, current) => Number(current?.evidence_score ?? current?.confidence ?? 0) > Number(item?.evidence_score ?? item?.confidence ?? 0) ? current : item);
  return `${best.grade || best.source_class_name || "Observed"} · ${scoreText(best.evidence_score ?? best.confidence)}`;
}
const measurementColumns = [["mean_hue_deg", "Hue (deg)"], ["mean_saturation", "Saturation (0–1)"], ["mean_value", "Brightness / HSV value (0–1)"], ["yellow_ratio_proxy", "Yellow proxy"], ["brown_ratio_proxy", "Brown proxy"], ["dark_patch_ratio_proxy", "Dark-area proxy"], ["discoloration_coverage_proxy", "Discoloration proxy"], ["specular_ratio_proxy", "Highlight proxy"]];
function measurementRegion(event, region) {
  const reading = event?.analysis?.supporting_image_measurements?.regions?.[region] || {};
  const part = (event?.parts || []).find((value) => (value.region || value.part) === region);
  const width = event?.analysis?.body_width || {};
  const frame = Array.isArray(reading.frame_rois) ? reading.frame_rois.at(-1) : null;
  const box = region === "Whole Fish" ? width.whole_fish_bbox || event.bbox || frame?.crop_local_bbox : region === "Body" ? width.body_bbox || part?.bbox || frame?.crop_local_bbox : part?.bbox || frame?.crop_local_bbox;
  return {reading, box, dimensions: pixelBox(box), values: reading.values || {}, status: reading.status === "measured" ? "Measured" : part || region === "Whole Fish" && box ? "Not measured" : "Not Detected"};
}
function measurementRows(event) {
  return ["Whole Fish", "Body", "Head", "Tail"].map((region) => {
    const item = measurementRegion(event, region);
    return [region, item.status, item.dimensions ? `${resultValue(item.dimensions.width)} x ${resultValue(item.dimensions.height)} px` : "Not Detected", ...measurementColumns.map(([key]) => item.reading.status === "measured" ? resultValue(item.values[key]) : "—")];
  });
}
function finalExplanationRows(event, {includeManual = true} = {}) {
  const analysis = event.analysis || {}; const geometry = analysis.geometric_support || {}; const width = analysis.body_width || {};
  const fusion = analysis.feature_fusion || {}; const structural = fusion.structural || {}; const eligibility = fusion.eligibility || {};
  const structuralValidated = structural.status === "confirmed" && structural.severity_validated === true && structural.source_bound === true && Boolean(structural.validation_provenance && Object.keys(structural.validation_provenance).length);
  const reason = verdictReason(event);
  const development = fusion.development_support;
  return [
    ...(fusion.decision_fusion ? decisionFusionSummaryRows(event) : []),
    ["Original weighted grade", fusion.primary_anatomical?.grade || fusion.original_grade || geometry.original_grade || "Not recorded"],
    ["Geometric support", typeof geometry.class_c_points === "number" ? `${resultValue(geometry.class_c_points)} / 10 points` : width.score_status || "Unavailable"],
    ["Geometric contribution", String(geometry.contribution_reason || width.contribution_reason || "Not recorded").replaceAll("_", " ")],
    ...(development ? [
      ["Development feature contribution", `${Number(development.total_score_shift || 0).toFixed(4)} normalized support; provisional thresholds, calibration pending.`],
      ...Object.entries(development.features || {}).map(([name, feature]) => [
        `Provisional ${name} contribution`, `${Number(feature.applied_shift || 0).toFixed(4)} normalized support; ${String(feature.reason || "unavailable").replaceAll("_", " ")}`,
      ]),
    ] : []),
    ["Structural contribution", structuralValidated && structural.used_for_grading === true ? `${structural.severity || "Reviewed damage"}: ${String(structural.contribution_reason || "Validated policy applied").replaceAll("_", " ")}` : String(structural.contribution_reason || "No validated structural grading contribution").replaceAll("_", " ")],
    ["Class A eligibility", structuralValidated && eligibility.rule_applied === true && eligibility.class_a_eligible === false ? `Restricted: ${eligibility.reason || "Validated structural eligibility rule"}` : "No validated structural eligibility restriction recorded"],
    ["Final combined AI grade", aiFinalGrade(event)],
    ["Width changed classification", geometry.width_changed_classification === true ? "Yes" : geometry.width_changed_classification === false ? "No" : "Not recorded"],
    ...(includeManual && manualGrade(event) ? [["Operator-reviewed final grade", manualGrade(event)]] : []),
    ["Decision reason", reason.text || (analysis.explanation || []).join(" ") || "Model 2 evidence and configured acceptance safeguards determine the final grade."],
    ...(aiFinalGrade(event) === "Ungraded" ? [["Next step", "Review the reason above and acquire a clear view with reliable Model 2 Body evidence; geometric support cannot bypass missing evidence."]] : []),
  ];
}
function decisionFusionEvidence(event) {
  return event?.analysis?.feature_fusion?.decision_fusion || null;
}
function decisionFusionState(fusion) {
  if (!fusion) return {label: "Fusion evidence not recorded", style: "unavailable"};
  if (fusion.decision_state === "ANATOMY_REJECTED") return {label: "Rejected: confirmed missing anatomy", style: "critical"};
  if (fusion.decision_state === "ANATOMY_UNCERTAIN") return {label: "Anatomy UNCERTAIN; review required", style: "minor"};
  if (fusion.decision_state === "CRITICAL_ANATOMICAL_DISAGREEMENT") return {label: "Critical anatomical disagreement", style: "critical"};
  if (fusion.mode === "experimental_body_features") return {label: "Experimental Body feature scoring active", style: "minor"};
  if (!fusion.agreement_validated) return {label: fusion.mode === "legacy_reviewed_rules" ? "Existing reviewed rules" : "Model 2-only fallback", style: "unavailable"};
  return ({AGREEMENT: {label: "Agreement", style: "agreement"}, MINOR_DISAGREEMENT: {label: "Minor disagreement", style: "minor"}, MAJOR_DISAGREEMENT: {label: "Major disagreement", style: "major"}})[fusion.decision_state] || {label: "Evidence unavailable", style: "unavailable"};
}
function decisionFusionSummaryRows(event) {
  const fusion = decisionFusionEvidence(event); if (!fusion) return [];
  const state = decisionFusionState(fusion);
  const modelLeaders = Array.isArray(fusion.model2_leading_grades) ? fusion.model2_leading_grades : [];
  const featureLeaders = Array.isArray(fusion.feature_only_leading_grades) ? fusion.feature_only_leading_grades : [];
  const combinedLeaders = Array.isArray(fusion.combined_leading_grades) ? fusion.combined_leading_grades : [];
  return [
    ["Original Model 2-only grade", fusion.model_only_prediction || "Not recorded"],
    ["Original Model 2 support", scoreText(fusion.model_only_support ?? fusion.model_only_verdict?.final_support)],
    [fusion.mode === "experimental_body_features" ? "Model 2 leading grade (uncalibrated)" : "Model 2 calibrated leading grades", fusion.mode === "experimental_body_features" ? fusion.model_only_prediction : modelLeaders.length > 1 ? `Tied: ${modelLeaders.join(" / ")}` : modelLeaders[0] || "Unavailable; calibrated leaders not recorded"],
    ["Original score uncertainty", (fusion.baseline_score_review_reasons || []).map(reason => ({UG_LOW_GRADE_SUPPORT: "Insufficient grade support", UG_LOW_MARGIN: "Close class tie"})[reason] || reason).join("; ") || "None recorded"],
    ["Score uncertainty resolved by features", fusion.resolved_score_review_reasons?.length ? "Yes; combined confidence and class margin passed" : "None resolved"],
    ["Model 2 configured / effective weight", `${scoreText(fusion.configured_weights?.model2)} / ${scoreText(fusion.effective_weights?.model2)}`],
    ["Feature-only supporting prediction", featureLeaders.length > 1 ? `Tied: ${featureLeaders.join(" / ")}` : fusion.feature_only_prediction || "Unavailable; no eligible calibrated supporting evidence"],
    ["Features distinguishing tied Model 2 grades", (fusion.tie_resolving_features || []).join(", ") || "None recorded"],
    ["Final fused prediction", fusion.final_fused_prediction || "Not recorded"],
    ["Classification changed", fusion.changed_prediction === true ? "Yes" : fusion.changed_prediction === false ? "No" : "Not recorded"],
    ["Final decision reasons", (fusion.final_reason_codes || fusion.review_reasons || []).join("; ") || "See recorded grading policy"],
    ["Score contribution target", combinedLeaders.length > 1 ? `Tied: ${combinedLeaders.join(" / ")}; automatic acceptance withheld` : fusion.contribution_target_grade ? `${fusion.contribution_target_grade}${fusion.review_required ? "; automatic acceptance withheld" : ""}` : "No calibrated feature contribution recorded"],
    ["Evidence Agreement", fusion.agreement_validated ? scoreText(fusion.evidence_agreement_score) : "Unavailable; supporting evidence is not calibrated or eligible"],
    ["Model-to-feature disagreement", fusion.agreement_validated ? scoreText(fusion.model_to_feature_disagreement) : "Unavailable"],
    ["Decision state", state.label],
    ["Decision confidence", `${scoreText(fusion.decision_confidence)}; ${String(fusion.confidence_kind || "support score").replaceAll("_", " ")}`],
    ["Automatic or human review", fusion.review_required || anatomicalReviewHeld(event) ? "Human review required" : "Automatic; recorded acceptance gates passed"],
    ["Independent Head-integrity review", anatomicalReviewHeld(event) ? "Automatic grading held; original AI prediction retained separately" : fusion.head_integrity?.reason || "No confirmed anatomical absence recorded"],
    ["Unavailable supporting budget", `${scoreText(fusion.unallocated_supporting_weight)}; actual source weights are shown above`],
    ["Conflict warnings", (fusion.disagreement_reasons || []).join(" ") || "No contradiction established by eligible evidence"],
    ["Excluded evidence / validation", (fusion.validation_reasons || []).join(" ") || "See individual feature validation below"],
    ["Human-review reasons", (fusion.review_reasons || []).join(", ") || "None"],
  ];
}
function decisionFusionFeatureRows(event) {
  const fusion = decisionFusionEvidence(event); if (!fusion) return [];
  const labels = {size: "Size / proportions", cracks: "Cracks", color: "Color / brightness", texture: "Texture"};
  return Object.entries(labels).map(([key, label]) => {
    const feature = fusion.features?.[key] || {};
    const target = fusion.contribution_target_grade;
    const amount = feature.weighted_class_contributions?.[target];
    const delta = feature.class_support_delta?.[target];
    const assessment = Array.isArray(feature.leading_grades) && feature.leading_grades.length > 1 ? `Tied: ${feature.leading_grades.join(" / ")}` : feature.assessment;
    let contribution = feature.used_for_grading ? "Contributed; amount not recorded" : "No contribution";
    if (feature.used_for_grading && !target && Object.keys(feature.weighted_class_contributions || {}).length) contribution = "Contributed; see class support table";
    if (feature.used_for_grading && target && typeof amount === "number" && Number.isFinite(amount)) {
      contribution = `${(amount * 100).toFixed(2)} support points to ${target}`;
      if (typeof delta === "number" && Number.isFinite(delta)) contribution += `; ${delta >= 0 ? "+" : ""}${(delta * 100).toFixed(2)} points vs Model 2`;
    }
    return [label, feature.eligible ? assessment || "Available" : "Ineligible; diagnostic only", scoreText(feature.reliability),
      scoreText(fusion.configured_weights?.[key]), scoreText(fusion.effective_weights?.[key]),
      contribution, (feature.reasons || []).join("; ") || (fusion.mode === "experimental_body_features" ? "Experimental annotation-trained score; accuracy improvement unvalidated" : "Validated reference and measurement checks passed")];
  });
}
function decisionFusionClassRows(event) {
  const fusion = decisionFusionEvidence(event); if (!fusion) return [];
  const points = value => typeof value === "number" && Number.isFinite(value) ? (value * 100).toFixed(2) : "Not recorded";
  return ["Class A", "Class B", "Class C", "Rejected"].map(grade => [grade,
    fusion.mode === "experimental_body_features" ? points(fusion.body_feature_scoring?.model_only_scores?.[grade]) : fusion.model2_class_probabilities ? points(fusion.model2_class_probabilities[grade]) : "Not calibrated",
    ...["size", "cracks", "color", "texture"].map(family => {
      const feature = fusion.features?.[family];
      if (!feature?.used_for_grading) return "No contribution";
      const delta = feature.class_support_delta?.[grade];
      return typeof delta === "number" && Number.isFinite(delta) ? `${delta > 0 ? "+" : ""}${points(delta)}` : "Not recorded";
    }),
    fusion.feature_only_class_support ? points(fusion.feature_only_class_support[grade]) : "Unavailable",
    points(fusion.per_class_combined_support?.[grade]),
  ]);
}
function decisionFusionMeasurementRows(event) {
  const fusion = decisionFusionEvidence(event); if (!fusion) return [];
  return Object.entries(fusion.features || {}).map(([family, feature]) => [family,
    feature.extracted === true ? "Extracted" : feature.extracted === false ? "Unavailable or incomplete" : "See recorded values",
    feature.calibration_validated === true ? "Validated reference" : "Unvalidated reference",
    feature.used_for_grading ? "Actively contributing" : feature.eligible ? "Eligible; not applied" : "Excluded",
    JSON.stringify(feature.measurements || {}), JSON.stringify(feature.class_support ?? null),
    JSON.stringify(feature.weighted_class_contributions || {})]);
}
function decisionFusionBadge(event) {
  const fusion = decisionFusionEvidence(event);
  const anatomyState = ["ANATOMY_REJECTED", "ANATOMY_UNCERTAIN"].includes(fusion?.decision_state);
  const state = !anatomyState && anatomicalReviewHeld(event) ? {label: "Critical anatomical disagreement", style: "critical"} : decisionFusionState(fusion);
  return Object.assign(document.createElement("span"), {className: `fusion-state fusion-state-${state.style}`, textContent: state.label});
}
function bodyFeatureEvidence(event) {
  const quality = event?.analysis?.frame_quality;
  const scoring = event?.analysis?.feature_fusion?.experimental_body_features;
  const observed = quality?.body_feature_scoring_observation;
  return scoring?.observation_retained && observed?.source_frame_id === scoring.measurement_frame_id
    && observed?.observation_frame_id === quality?.latest?.frame_id
    ? observed.measurements : quality?.latest?.body_feature_evidence;
}
function bodyFeatureEvidenceRows(event) {
  const body = bodyFeatureEvidence(event);
  if (!body) return [];
  const values = body.values || {}, openings = body.belly_openings || {};
  const scoring = event?.analysis?.feature_fusion?.experimental_body_features;
  const contributing = scoring ? scoring.used_for_grading === true : body.used_for_grading;
  const number = value => typeof value === "number" && Number.isFinite(value) ? value.toFixed(4) : "Unavailable";
  return [
    ["Body extraction", `${body.status || "Unavailable"}; ${body.reason || ""}`],
    ["Observation frame", body === event?.analysis?.frame_quality?.body_feature_scoring_observation?.measurements
      ? `Recorded frame ${body.metadata?.frame_id ?? "unknown"}; retained during stable sampling gap at frame ${event.analysis.frame_quality.latest.frame_id}`
      : String(body.metadata?.frame_id ?? "Not recorded")],
    ["Body region", body.metadata?.body_region_source || "Not recorded"],
    ["Maximum width / Body extent", number(values.body_max_width_to_extent)],
    ["Central median width / Body extent", number(values.body_median_width_to_extent)],
    ["90th percentile width / Body extent", number(values.body_p90_width_to_extent)],
    ["Central width / shoulder width", number(values.body_central_to_shoulders_ratio)],
    ["Positive middle bulge fraction", number(values.body_positive_bulge_area_fraction)],
    ["Side straightness residual", number(values.body_side_straightness_residual)],
    ["Dark pixel fraction (adaptive)", number(values["dark.dark_fraction"])],
    ["Dark region count", body.dark_regions?.values?.dark_component_count ?? "Unavailable"],
    ["Brightness (HSV V)", number(values["color.mean_value"])],
    ["Bright low-saturation fraction", number(values["color.specular_ratio_proxy"])],
    ["Yellow pixel proxy fraction", number(values["color.yellow_ratio_proxy"])],
    ["Texture entropy / homogeneity", `${number(values["texture.glcm_entropy"])} / ${number(values["texture.glcm_homogeneity"])}`],
    ["Enclosed opening proposals", `${openings.candidate_count ?? "Unavailable"}; ${openings.status || "Unavailable"}`],
    ["Confirmed belly defects", "Not established; proposals require localized review"],
    ["Grade contribution", contributing ? "Contributing experimental points; see class contribution table" : "Excluded; see feature scoring eligibility reasons"],
  ];
}
function appendBodyFeaturePanel(container, event) {
  const body = bodyFeatureEvidence(event);
  if (!body) return;
  const details = document.createElement("details");
  details.append(Object.assign(document.createElement("summary"), {textContent: "Body size, belly openings, color and texture"}));
  appendResultTable(details, ["Body measurement", "Recorded evidence"], bodyFeatureEvidenceRows(event));
  details.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "Body ratios use segmented pixels inside the assigned Body region. Brightness, sheen and texture do not establish grade or defect cause. No opening proposals does not mean an intact belly."}));
  details.addEventListener("toggle", () => {
    if (!details.open || details.querySelector("canvas")) return;
    const shape = body.body_mask?.shape;
    if (!Array.isArray(shape) || shape.length !== 2 || !shape.every(v => Number.isInteger(v) && v > 0 && v <= 16384)) return;
    const canvas = document.createElement("canvas"); canvas.width = Math.min(720, shape[1]); canvas.height = Math.max(1, Math.round(shape[0] * canvas.width / shape[1]));
    canvas.style.maxWidth = "100%"; canvas.setAttribute("aria-label", "Body mask, texture interior, yellow pixels, highlights, opening proposals and width lines");
    const ctx = canvas.getContext("2d"); if (!ctx) return;
    ctx.fillStyle = "#182526"; ctx.fillRect(0, 0, canvas.width, canvas.height); ctx.scale(canvas.width / shape[1], canvas.height / shape[0]);
    const draw = (mask, color) => {
      if (mask?.encoding !== "row_runs" || JSON.stringify(mask.shape) !== JSON.stringify(shape)) return;
      ctx.fillStyle = color;
      for (const run of mask.runs || []) if (Array.isArray(run) && run.length === 3 && run.every(Number.isFinite)) ctx.fillRect(run[1], run[0], run[2], 1);
    };
    draw(body.body_mask, "#748b89"); draw(body.texture_region, "#3c7775");
    draw(body.color_masks?.yellow_proxy, "#efd24c"); draw(body.color_masks?.specular_proxy, "#ffffff"); draw(body.belly_openings?.binary_mask, "#ee7192");
    draw(body.dark_regions?.binary_mask, "#a86cdb");
    ctx.strokeStyle = "#51e8ff"; ctx.lineWidth = Math.max(1, shape[1] / canvas.width);
    for (const line of [body.geometry?.width_axis, body.geometry?.representative_width_axis, ...(body.geometry?.shape_measurement_axes || []).map(section => section.axis)]) {
      if (!Array.isArray(line) || line.length !== 2 || !line.every(point => Array.isArray(point) && point.length === 2 && point.every(Number.isFinite))) continue;
      ctx.beginPath(); ctx.moveTo(...line[0]); ctx.lineTo(...line[1]); ctx.stroke();
    }
    details.append(canvas, Object.assign(document.createElement("p"), {className: "muted", textContent: "Gray: Body foreground; teal: texture interior; yellow: yellow pixel proxy; white: highlights; pink: unconfirmed mask voids; purple: dark regions of unknown cause; cyan: width sections. Dark pixels are not confirmed cracks."}));
  });
  container.append(details);
}
function supportingFeatureRows(event) {
  const components = event?.analysis?.supporting_feature_fusion?.components || {};
  const names = {model2:"Model 2",size:"Size / anatomy",crack:"Cracks",color:"Color / HSV",texture:"Texture"};
  const percent = value => Number.isFinite(value) ? scoreText(value) : "Unavailable";
  return Object.entries(components).flatMap(([key, c]) => {
    const label = names[key] || key;
    return [[`${label} weight`, `${percent(c.configured_weight)} configured, ${percent(c.effective_weight)} effective, ${percent(c.applied_weight)} applied`],
      [`${label} weighted class evidence`, JSON.stringify(c.actual_weighted_contribution || c.weighted_contribution || {})],
      [`${label} actual influence`, JSON.stringify(c.actual_influence || {used: c.used_in_final_decision === true, reason: c.exclusion_reason || null})],
      [`${label} recorded values`, JSON.stringify(c.raw_measurements || {})]];
  });
}
function appendDecisionFusionPanel(container, event) {
  globalThis.InspectionUI?.append(container, event);
  const active = event.analysis?.supporting_feature_fusion;
  if (active?.components) {
    const panel = document.createElement("section"); panel.className = "decision-fusion-panel";
    panel.append(Object.assign(document.createElement("h3"), {textContent:"Recorded grading evidence"}));
    const trace = event.analysis.grade_trace || {};
    const crack = trace.crack_hypothesis;
    if (crack) {
      const limited = crack.decision_rule === "experimental_single_crack_class_b_v1";
      const pool = !limited && crack.surface_pool_factor != null ? " Crack and texture share a single surface budget." : "";
      const usage = limited ? "Class A changed to Class B by the experimental size rule." : `${scoreText(crack.applied_weight)} applied to the score.`;
      let span = "";
      if (Number.isFinite(crack.largest_span_px)) {
        span = Number.isFinite(crack.span_width_fraction)
          ? ` Candidate #${crack.largest_candidate_number} spans ${crack.largest_span_px.toFixed(2)} px, or ${(100 * crack.span_width_fraction).toFixed(2)}% of the measured width. The Class B cutoff is ${(100 * crack.class_b_width_fraction).toFixed(2)}% (${crack.class_b_cutoff_px.toFixed(2)} px).`
          : " Reliable width unavailable. The Class B size rule was skipped.";
      }
      panel.append(Object.assign(document.createElement("p"), {className:"muted",
        textContent: `Crack hypothesis \u00b7 ${crack.candidate_count} ${crack.candidate_count === 1 ? "candidate" : "candidates"}, score ${crack.hypothesis_score.toFixed(3)} out of 1. ${usage}${span} Damage remains unverified.${pool}`}));
    }
    appendResultTable(panel,["Decision stage","Grade and support"],[
      ["Model 2", `${trace.model2_grade ?? active.original_grade ?? "Unavailable"} · ${scoreText(trace.model2_support ?? active.original_support)}`],
      ["Feature-assisted", crack?.decision_rule === "experimental_single_crack_class_b_v1" ? "Class B by crack size rule" : trace.assisted_grade ? `${trace.assisted_grade} · ${scoreText(trace.assisted_support)}` : "No supporting mixture applied"],
      ["Features changed grade", trace.feature_changed_grade ? "Yes" : "No"],
      ["Weight profile", active.configuration?.policy_id || "Recorded policy"],
      ["Final result", `${event.analysis.final_grade} · ${event.analysis.verdict_reason_text || active.reason || ""}`],
      ["Score interpretation","Evidence support, not a calibrated probability"]
    ]);

    appendResultTable(panel,["Feature","Configured","Effective","Applied","A / B / C / Rejected support contribution","Measurement","Reason"],Object.entries(active.components||{}).map(([name,c])=>[name,scoreText(c.configured_weight),scoreText(c.effective_weight),c.decision_rule ? "Rule" : scoreText(c.applied_weight),["Class A","Class B","Class C","Rejected"].map(g=>scoreText(c.actual_weighted_contribution?.[g])).join(" / "),c.measurement_method||c.measurement_source||"Model 2",c.decision_rule||c.exclusion_reason||c.reason||"Applied"]));
    appendResultTable(panel,["Anatomy","Presence / quality"],Object.entries(active.anatomical_presence||{}).map(([region,state])=>[region,state.state]));
    const details = document.createElement("details"); details.className = "result-evidence-section";
    details.append(Object.assign(document.createElement("summary"),{textContent:"Recorded contribution details"}));
    appendResultTable(details,["Evidence","Recorded result"],supportingFeatureRows(event)); panel.append(details);
    panel.append(Object.assign(document.createElement("p"),{className:"muted",textContent:active.interpretation || "Recorded contributions follow this observation's configured grading policy."}));
    container.append(panel); return;
  }
  const fusion = decisionFusionEvidence(event);
  const panel = document.createElement("section"); panel.className = "decision-fusion-panel";
  panel.append(Object.assign(document.createElement("h3"), {textContent: "Intelligent grading explanation"}), decisionFusionBadge(event));
  if (!fusion) {
    panel.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "This historical record has no calibrated fusion evidence. Its original AI prediction is retained."}));
    container.append(panel); return;
  }
  appendResultTable(panel, ["Comparison / decision", "Recorded evidence"], decisionFusionSummaryRows(event));
  appendResultTable(panel, ["Feature", "Assessment", "Reliability", "Configured weight", "Effective weight", "Score contribution", "Exact eligibility reasons"], decisionFusionFeatureRows(event));
  appendResultTable(panel, ["Feature", "Extraction", "Calibration", "Decision use", "Measured values", "Feature class support", "Actual weighted contributions"], decisionFusionMeasurementRows(event));
  appendBodyFeaturePanel(panel, event);
  appendResultTable(panel, ["Class", fusion.mode === "experimental_body_features" ? "Model 2 raw support" : "Model 2 calibrated support", "Size change", "Cracks change", "Color change", "Texture change", "Feature-only support", "Combined support"], decisionFusionClassRows(event));
  panel.append(Object.assign(document.createElement("p"), {className: "muted", textContent: fusion.mode === "calibrated_fusion"
    ? "Values are support points out of 100. Add each feature change to calibrated Model 2 support to obtain combined support. Combined support must also pass the recorded acceptance checks."
    : fusion.mode === "experimental_body_features"
      ? "Annotation-trained color/texture support changes Body scores before Head/Body/Tail grading. Points and changes are shown above. These experimental scores are not calibrated whole-fish probabilities; improved accuracy is not yet established."
      : "No calibrated supporting features contributed. Combined support retains the recorded Model 2 or reviewed-policy scores."}));
  panel.append(Object.assign(document.createElement("p"), {className: "muted", textContent: `${fusion.score_interpretation || ""} ${fusion.evidence_note || "Agreement measures consistency; it does not prove correctness."}`}));
  container.append(panel);
}
function geometryStructuralRows(event) {
  if (event.analysis?.inspection_evidence?.geometry && globalThis.InspectionUI) return InspectionUI.geometryRows(event.analysis.inspection_evidence);
  const analysis = event.analysis || {}, geometry = analysis.fish_geometry || {}, width = analysis.body_width || {};
  const sampling = geometry.sampling || {}, estimated = sampling.estimated === true;
  const measured = geometry.status === "measured" && !estimated;
  const values = measured ? geometry : geometry.candidate_measurements || {};
  const numeric = value => typeof value === "number" && Number.isFinite(value) ? String(Number(value.toFixed(4))) : "Unavailable";
  const read = key => `${numeric(values[key])}${typeof values[key] === "number" && !measured ? " (estimate; unvalidated)" : ""}`;
  return [
    ["Anatomical length (px)", read("fish_length_px")], ["Maximum Body width (px)", read("max_body_width_px")],
    ["Representative central Body width (px)", read("representative_body_width_px")],
    ["Body width / fish length", read("relative_width_ratio")],
    ["Body width / Body length", read("body_width_to_length_ratio")],
    ["Whole-fish oriented length / width", read("whole_fish_length_to_width_ratio")],
    ["Body profile width variability (CV)", read("body_width_profile_cv")],
    ["Normal reference range", Array.isArray(width.normal_reference_range) && width.normal_reference_range.length === 2 ? width.normal_reference_range.map(numeric).join(" – ") : "Not calibrated"],
    ["Width abnormality", width.abnormality_status || width.score_status || "Not calibrated"],
    ["Class C supporting points", typeof width.class_c_supporting_points === "number" ? `${numeric(width.class_c_supporting_points)} / 10` : "Not calibrated"],
    ["Measurement reliability", `${geometry.reliability || "Unavailable"}${Array.isArray(geometry.reasons) && geometry.reasons.length ? `: ${geometry.reasons.join("; ").replaceAll("_", " ")}` : ""}`],
    ["Body-region validation", geometry.body_region_validated === true && !estimated ? "Reviewed Body support recorded" : "Body anatomy not independently validated"],
    ["Units", "Pixels and dimensionless image ratios; centimeters require validated physical calibration"],
  ];
}
function appendResultTable(parent, headers, rows) {
  const scroll = document.createElement("div"); scroll.className = "result-table-scroll"; scroll.tabIndex = 0;
  const table = document.createElement("table"); table.className = "compact-results-table";
  const thead = document.createElement("thead"); const headRow = document.createElement("tr"); headers.forEach((header) => { const cell = document.createElement("th"); cell.textContent = header; headRow.append(cell); }); thead.append(headRow);
  const body = document.createElement("tbody"); rows.forEach((values) => { const row = document.createElement("tr"); values.forEach((value) => { const cell = document.createElement("td"); cell.textContent = resultValue(value); row.append(cell); }); body.append(row); }); table.append(thead, body); scroll.append(table); parent.append(scroll);
}
function resultIdentity(event, scope = "current", index = 0) {
  const identifier = event.track_id ?? event.id ?? event.fish_id;
  return `${event.session_id || scope}:${identifier == null ? `detection-${index}` : identifier}`;
}
function mergeResultEvidence(previous, current) {
  if (!previous) return {...current};
  const merge = (left, right) => {
    const result = {...left};
    Object.entries(right || {}).forEach(([key, value]) => {
      if (value && typeof value === "object" && !Array.isArray(value) && left?.[key] && typeof left[key] === "object" && !Array.isArray(left[key])) result[key] = merge(left[key], value);
      else if (value !== undefined) result[key] = value;
    });
    return result;
  };
  const result = merge(previous, current);
  if ((previous.grade_locked || previous.analysis?.grade_lock?.locked) && !current.analysis?.grade_lock?.locked &&
      !current.grade_locked && (current.analysis?.final_grade ?? current.final_grade ?? current.quality) === "Ungraded") return {...previous};
  // Provisional fields form one observation. A sparse update may explicitly
  // withdraw one of them, so never fill the other half from older evidence.
  for (const [target, update] of [[result,current],[result.analysis,current.analysis]]) {
    if (!target || !update) continue;
    const fields = ["provisional_grade","provisional_score","verdict_reason_code","verdict_reason_text","reason_codes","decision_audit"];
    if (fields.some(key=>Object.hasOwn(update,key)) || Object.hasOwn(update,"final_grade")) {
      for (const key of fields) if (!Object.hasOwn(update,key)) delete target[key];
    }
  }
  const completeAnalysis = current.analysis && (Object.hasOwn(current.analysis, "final_grade") || Object.hasOwn(current.analysis, "weighted_scores"));
  if (completeAnalysis) {
    // Complete grading snapshots are coherent observations. Never carry old
    // Body/width evidence into a newer missing or differently associated Body.
    result.analysis = {...current.analysis};
    result.parts = Array.isArray(current.parts) ? current.parts : [];
    if (previous.analysis?.body_width?.relative_width_proxy != null && current.analysis.body_width?.relative_width_proxy == null) {
      result._previous_measurement_evidence = {timestamp: previous.timestamp, frame_id: previous.analysis.body_width.frame_id, body_width: previous.analysis.body_width, supporting_image_measurements: previous.analysis.supporting_image_measurements};
    }
  }
  return result;
}
function uniqueResultEvents(rows, scope = "current", previous = [], complete = true) {
  const earlier = new Map(previous.map((event, index) => [resultIdentity(event, scope, index), event]));
  const merged = complete ? new Map() : new Map(earlier);
  (Array.isArray(rows) ? rows : []).forEach((event, index) => {
    if (!event || typeof event !== "object") return;
    const key = resultIdentity(event, scope, index); const prior = merged.get(key) || earlier.get(key);
    // A response may contain repeated observations of one tracked fish. Keep
    // the newest timestamp and merge partial evidence into that identity.
    const previousTime = Date.parse(prior?.timestamp); const updateTime = Date.parse(event.timestamp);
    const current = Number.isFinite(previousTime) && Number.isFinite(updateTime) && updateTime < previousTime ? mergeResultEvidence(event, prior) : mergeResultEvidence(prior, event);
    merged.set(key, current);
  });
  return [...merged.values()];
}
function resultsScope() { return latestStatus?.durable_session?.session_id || "current"; }
function rememberResultsDisclosures() {
  const state = new Set(resultDisclosureStates.get(renderedResultsSource) || []);
  elements.resultsGroups.querySelectorAll("details[data-disclosure-key]").forEach((item) => { state.delete(item.dataset.disclosureKey); if (item.open) state.add(item.dataset.disclosureKey); });
  resultDisclosureStates.set(renderedResultsSource, state);
}
function lazyResultSection(parent, title, key, build, expanded = new Set()) {
  const details = document.createElement("details"); details.className = "result-evidence-section"; details.dataset.disclosureKey = key;
  const summary = document.createElement("summary"); summary.textContent = title; details.append(summary);
  let built = false;
  const populate = () => { if (!details.open || built) return; built = true; const body = document.createElement("div"); body.className = "result-section-body"; build(body); details.append(body); };
  details.addEventListener("toggle", populate); details.open = expanded.has(key); parent.append(details); populate(); return details;
}
function anatomicalAssociationEvidence(fish) {
  const analysis = fish?.analysis || {}, inference = analysis.quality_inference || {};
  const association = inference.association || analysis.association || fish?.association || {};
  const debug = analysis.model2_debug || {};
  const id = fish?.track_id ?? fish?.id ?? fish?.fish_id;
  const sourceParentId = fish?.source_parent_id ?? fish?.sourceParentId ?? association.source_parent_id
    ?? fish?.source_detection_id ?? analysis.inspection_source?.source_detection_id ?? id;
  return {id, sourceParentId, inference, association, debug,
    parts: Array.isArray(association.parts) ? association.parts.filter(row => row && typeof row === "object") : []};
}
function anatomicalAssociationRows(fish) {
  const evidence = anatomicalAssociationEvidence(fish);
  const show = value => value == null || value === "" ? "Not recorded" : typeof value === "object" ? JSON.stringify(value) : String(value);
  const rows = [];
  const detectionKey = part => JSON.stringify([part.source_class_id ?? part.source_class_name ?? part.region, part.bbox, part.confidence]);
  const recorded = new Set();
  for (const row of evidence.parts) {
    const part = row.part || {}; recorded.add(detectionKey(part));
    const candidates = Array.isArray(row.candidates) && row.candidates.length ? row.candidates : [null];
    const parentIds = row.candidate_parent_ids || row.candidates?.map(candidate => candidate.track_id) || [];
    const sourceIds = fish?.sourceIdNamespace === true || fish?.source_parent_id != null || evidence.association.source_parent_id != null || String(evidence.sourceParentId) !== String(evidence.id);
    const owned = String(row.track_id) === String(evidence.sourceParentId);
    const status = row.status === "ASSIGNED" ? `ASSIGNED to ${sourceIds ? "source " : ""}track ${row.track_id}${owned ? sourceIds ? ` (display ${operatorFishLabel(fish)})` : "" : " (candidate only here)"}` : row.status || "Not recorded";
    for (const candidate of candidates) rows.push([
      `${part.region || "Part"}: ${part.source_class_name || part.grade || "detector candidate"}`,
      show(part.confidence), show(part.bbox), show(parentIds),
      candidate ? `Track ${candidate.track_id}: ${show(candidate.score)}` : "Not recorded",
      show(candidate?.orientation ? {...candidate.orientation, anatomical_checks: row.anatomical_checks} : candidate?.longitudinal_position == null ? null : {longitudinal_position: candidate.longitudinal_position}),
      show(candidate?.mask || (candidate?.mask_support == null ? null : {support: candidate.mask_support})),
      show(row.clipping || part.clipping || evidence.association.clipping || evidence.inference.clipping),
      show(row.acceptance_thresholds || evidence.association.acceptance_thresholds), status,
      show(row.reason || (row.status === "ASSIGNED" ? "Accepted by recorded association rules" : null)),
      show(candidate?.failed_checks), show({coordinate_space: part.coordinate_space || evidence.association.coordinate_space,
        frame_id: part.frame_id ?? evidence.association.frame_id, source_parent_id: evidence.sourceParentId, display_parent_id: evidence.id}),
    ]);
  }
  for (const part of Array.isArray(evidence.debug.raw_detections) ? evidence.debug.raw_detections : []) {
    if (!part || recorded.has(detectionKey(part))) continue;
    const rejected = (Array.isArray(evidence.debug.rejected_detections) ? evidence.debug.rejected_detections : []).find(item => item && detectionKey(item) === detectionKey(part));
    const reason = part.rejection_reason || part.reason || rejected?.rejection_reason || rejected?.reason;
    rows.push([`${part.region || "Part"}: ${part.source_class_name || "raw detector candidate"}`,
      show(part.confidence), show(part.bbox), "Not recorded", "Not recorded", "Not recorded", "Not recorded",
      show(part.clipping || evidence.association.clipping || evidence.inference.clipping), show(evidence.debug.selection_threshold),
      `${part.association_status || part.selection_status || (rejected ? "NOT SELECTED for this fish" : "RAW")}; ownership not established`, reason || "No association decision recorded for this raw detection", "Not recorded",
      show({coordinate_space: part.coordinate_space || evidence.debug.coordinate_space, frame_id: part.frame_id ?? evidence.debug.frame_id})]);
  }
  return rows.length ? rows : [["No anatomical association diagnostics were recorded for this fish.", ...Array(12).fill("Not recorded")]];
}
function maskReliabilitySummary(fish) {
  const analysis = fish?.analysis || fish?.quality_analysis || {}, segmentation = fish?.segmentation || analysis.segmentation || {};
  const provenance = segmentation.validation_provenance;
  const reviewed = Boolean(typeof provenance === "string" ? provenance.trim() : provenance && typeof provenance === "object" && Object.keys(provenance).length);
  const reason = (Array.isArray(segmentation.reasons) ? segmentation.reasons.join("; ") : segmentation.reason || "").replaceAll("_", " ");
  if (segmentation.ownership_validated === true && reviewed) return {status: "Validated", reason: reason || "Expert ownership validation and provenance recorded."};
  if (segmentation.engineering_checks_passed === true && segmentation.ownership_status === "checks_passed_unvalidated") return {status: "Estimated", reason: reason || "Engineering checks passed; ownership is not independently validated."};
  return {status: "Requires Review", reason: reason || "A reliable, validated mask was not recorded. This does not change the final grade."};
}
function appendResultCard(parent, event) {
  const grade = automaticResultGrade(event); const details = document.createElement("details"); details.className = "result-fish-card";
  const key = resultIdentity(event, resultDatasets[resultsSource].scope); const expanded = resultDisclosureStates.get(resultsSource) || new Set();
  details.dataset.fishKey = key; details.dataset.disclosureKey = `fish:${key}`;
  details.dataset.inspectionFishId = String(event.track_id ?? event.id ?? event.fish_id ?? "");
  const summary = document.createElement("summary"); const title = document.createElement("strong"); title.textContent = operatorFishLabel(event);
  const support = document.createElement("b");
  const codes = event.analysis?.reason_codes;
  const absence = (Array.isArray(codes) ? codes : []).find(code => /^RJ_CONFIRMED_(HEAD|BODY)_ABSENCE$/.test(code));
  support.textContent = absence ? (absence.includes("HEAD") ? "Confirmed missing head" : "Confirmed missing body")
    : `Final support: ${scoreText(weightedFinalSupport(event))}`;
  const status = document.createElement("span"); status.textContent = grade;
  const provisional = globalThis.TambanProvisional?.read(event,grade);
  summary.append(title,status);
  if (provisional) globalThis.TambanProvisional.badge(summary,provisional);
  else summary.append(support);
  details.append(summary);
  const mask = maskReliabilitySummary(event);
  const maskStatus = document.createElement("span");
  maskStatus.textContent = `Mask: ${mask.status}`;
  maskStatus.title = mask.reason;
  summary.append(maskStatus);
  if (decisionFusionEvidence(event)) summary.append(decisionFusionBadge(event));
  let built = false;
  const populate = () => {
    if (!details.open || built) return; built = true;
    const body = document.createElement("div"); body.className = "result-fish-details";
    globalThis.TambanProvisional?.renderAudit?.(body,event,grade);
    if (provisional) appendResultTable(body,["Final AI verdict","Ungraded"],globalThis.TambanProvisional.rows(provisional));
    if (typeof appendAnatomicalVerificationPanel === "function") appendAnatomicalVerificationPanel(body, event);
    if (event._inspection_source === "upload") globalThis.TambanLearning?.appendAction(body, event, refreshUploadLearning);
    lazyResultSection(body, "A. Grading Evidence", `${key}:A`, (section) => {
      globalThis.InspectionUI?.appendBreakdown?.(section, event);
      appendResultTable(section, ["Evidence", "Recorded value"], resultEvidenceRows(event));
      const directRejection = event.analysis?.model1_direct_rejection;
      if (directRejection?.established || directRejection?.observations) {
        appendResultTable(section, ["Model 1 rejection evidence", "Recorded value"], [
          ["Qualifying observations", directRejection.observations],
          ["Minimum confidence", scoreText(directRejection.minimum_confidence)],
          ["Rejection threshold", scoreText(directRejection.threshold)],
        ]);
      }
      const scores = event.analysis?.geometric_support?.original_scores || event.analysis?.weighted_scores || {};
      appendResultTable(section, ["Class", "Original weighted support (0–1)"], sessionGradeBuckets.filter((name) => name !== "Ungraded").map((name) => [name, scores[name]]));
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "Detection confidence, part confidence, weighted support and geometric points describe different evidence; support is not measured accuracy."}));
    }, expanded);
    lazyResultSection(body, "Geometry & Structural Evidence", `${key}:B`, (section) => {
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "Unreliable measurements remain visible as diagnostics. Grade support is not measured accuracy; geometric support cannot bypass missing evidence."}));
      section.append(Object.assign(document.createElement("h4"), {textContent: "Body geometry"}));
      appendResultTable(section, ["Measurement / evidence", "Value"], geometryStructuralRows(event));
      if (event.analysis?.body_width && !event.analysis?.inspection_evidence?.geometry) {
        const width = document.createElement("details");
        width.append(Object.assign(document.createElement("summary"), {textContent: "Recorded width diagnostics"}));
        appendResultTable(width, ["Diagnostic", "Recorded value"], bodyWidthRows(event));
        section.append(width);
      }
      section.append(Object.assign(document.createElement("h4"), {textContent: "Structural damage"}));
      appendResultTable(section, ["Damage evidence", "Recorded value"], surfaceDamageRows(event));
      section.append(Object.assign(document.createElement("h4"), {textContent: "Feature contributions and eligibility"}));
      appendResultTable(section, ["Decision stage", "Recorded result"], finalExplanationRows(event, {includeManual: false}));
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "Unvalidated mask geometry and visual crack candidates cannot change the grade. Calibrated width support and verified structural rules retain their own source and explanation. A whole-fish silhouette does not independently validate Body anatomy."}));
    }, expanded);
    lazyResultSection(body, "C. Image Features and Measurements", `${key}:C`, (section) => {
      if (typeof latestFeatureRows === "function") appendResultTable(section, ["Fish feature", "Recorded result"], latestFeatureRows(event).map(row => row.slice(0, 2)));
      appendResultTable(section, ["Region", "Status", "Bounding box", ...measurementColumns.map(([, label]) => label)], measurementRows(event));
      appendResultTable(section, ["Texture / mask evidence", "Recorded value"], textureEvidenceRows(event));
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "These regional color summaries are diagnostic; rectangular ROIs can include background. The grading explanation separately identifies any active Body-mask feature points. Brightness uses HSV value (brightness proxy). Yellow and highlight values are not validated defect or shininess detection. Physical dimensions require applied, validated calibration."}));
    }, expanded);
    lazyResultSection(body, "D. Final Grading Explanation", `${key}:D`, (section) => {
      appendDecisionFusionPanel(section, event);
      if (event.analysis?.supporting_feature_fusion?.components && window.TambanFeatureMonitor) {
        const monitor = document.createElement("div");
        monitor.className = "feature-monitor-fish";
        window.TambanFeatureMonitor.renderFish(monitor, event, {disclosurePrefix: key});
        section.append(monitor);
      }
      appendResultTable(section, ["Decision stage", "Recorded result"], finalExplanationRows(event, {includeManual: false}));
      const metadata = document.createElement("details"); const heading = document.createElement("summary"); heading.textContent = "Model, source and threshold configuration"; metadata.append(heading);
      metadata.addEventListener("toggle", () => {
        if (!metadata.open || metadata.querySelector("pre")) return;
        const pre = document.createElement("pre"); pre.textContent = JSON.stringify(event, null, 2); metadata.append(pre);
      });
      section.append(metadata);
      if (event._inspection_source !== "upload" && event._inspection_source !== "history" && (needsReview(event) || manualGrade(event))) {
        const research = document.createElement("details");
        research.append(Object.assign(document.createElement("summary"), {textContent: "Advanced research and manual review"}));
        appendManualReviewPanel(research, event);
        section.append(research);
      }
    }, expanded);
    lazyResultSection(body, "F. Processing and Hardware", `${key}:F`, (section) => {
      appendResultTable(section, ["Processing diagnostic", "Recorded value"], inspectionPerformanceRows(event, resultDatasets[resultsSource].metadata));
    }, expanded);
    lazyResultSection(body, "Anatomical Association Debug View", `${key}:association`, (section) => {
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "Raw detections and candidate parents are diagnostic evidence. A candidate is owned by this fish only when its recorded assignment says so. Missing historical diagnostics are shown as Not recorded."}));
      appendResultTable(section, ["Part / detector label", "Raw confidence (0–1)", "Recorded bounding box", "Candidate track IDs", "Candidate matching score", "Orientation compatibility", "Mask compatibility", "Image / crop clipping", "Acceptance thresholds", "Final assignment", "Decision reason", "Failed candidate checks", "Coordinate provenance"], anatomicalAssociationRows(event));
      const inspect = Object.assign(document.createElement("button"), {type: "button", className: "button quiet", textContent: "Show candidates for this fish in main viewer"});
      inspect.disabled = event._inspection_source !== "upload" && resultsSource !== "upload";
      inspect.addEventListener("click", () => { selectInspectionFish(event.track_id ?? event.id ?? event.fish_id); if (elements.maskPreviewAssociation) elements.maskPreviewAssociation.checked = true; renderMaskPreview(); });
      section.append(inspect);
    }, expanded);
    if (event.analysis?.segmentation?.backend === "mobilesam_experimental" || event.analysis?.segmentation?.experimental === true) {
      lazyResultSection(body, "Mask ownership and reliability", `${key}:G`, (section) => {
        appendResultTable(section, ["Segmentation evidence", "Recorded value"], segmentationEvidenceRows(event));
        const inspect = Object.assign(document.createElement("button"), {type: "button", className: "button quiet", textContent: "Highlight this fish"});
        inspect.addEventListener("click", () => { void setMainViewerMode("masks").then(() => selectInspectionFish(event.track_id ?? event.id ?? event.fish_id)); });
        inspect.disabled = event._inspection_source !== "upload" && resultsSource !== "upload";
        section.append(inspect);
      }, expanded);
    }
    details.append(body);
  };
  details.addEventListener("toggle", populate); details.open = expanded.has(`fish:${key}`); parent.append(details); populate(); return details;
}
function renderResultsDashboard(history, {source = "live", complete = false, metadata = {}, scope = null, active = null, renderOnly = false} = {}) {
  if (!renderOnly) {
    const dataset = resultDatasets[source];
    const nextScope = scope || (source === "live" ? resultsScope() : dataset.scope || "photo");
    if (dataset.scope !== nextScope) {
      dataset.rows = [];
      dataset.active = [];
      dataset.metadata = {};
      resultDisclosureStates.delete(source);
      resultsSelection[source] = null;
      if (source === resultsSource) resultsEvidence = null;
      dataset.scope = nextScope;
    }
    dataset.rows = uniqueResultEvents(history, nextScope, dataset.rows, complete)
      .map(event => event._inspection_source === source ? event : {...event, _inspection_source: source});
    if (active) dataset.active = active.map(event => ({...event, _inspection_source: source, _active_result: true}));
    dataset.metadata = {...dataset.metadata, ...metadata};
  }
  if (!renderOnly && source !== resultsSource) return;
  const dataset = resultDatasets[resultsSource];
  const completedIds = new Set(dataset.rows.map(event => String(fishZoomId(event))));
  resultsEvents = [...(dataset.active || []).filter(event => !completedIds.has(String(fishZoomId(event)))), ...dataset.rows];
  const counts = renderGradeSummary(dataset.rows);
  elements.resultsSource.value = resultsSource;
  $("results-grade-filter").value = resultsFilter;
  $("results-filters").classList.toggle("hidden", !resultsEvents.length);
  const visible = resultTableRows(resultsEvents, dataset.metadata);
  resultsPageSize = Math.min(resultsPageSize, Math.max(1,Math.ceil(visible.length/50))*50);
  const status = counts.All ? `${counts.All} fish · ${counts.All - counts.Ungraded} automatically graded · ${counts.Ungraded} Ungraded` : "";
  const filterNote = visible.length < resultsEvents.length || visible.length > resultsPageSize
    ? `${visible.length ? resultsPageSize-49 : 0}–${Math.min(visible.length, resultsPageSize)} of ${visible.length} matching fish` : "";
  const counting = dataset.metadata.counting;
  const summary = [status, filterNote, dataset.metadata.normalization_error,
    counting?.scope === "sampled_video_detections" ? counting.note || "Estimated unique fish from analyzed frames." : ""]
    .filter(Boolean).join(" · ");
  if (elements.resultsSummary.textContent !== summary) elements.resultsSummary.textContent = summary;
  renderFeatureCounters();
  const legacyRows = dataset.rows.filter(event => event.analysis?.supporting_feature_fusion?.components);
  const legacyMonitor = $("legacy-supporting-feature-monitor");
  legacyMonitor.classList.toggle("hidden", !legacyRows.length);
  const legacyDisclosure = $("feature-legacy");
  if (legacyRows.length) legacyDisclosure.classList.remove("hidden");
  $("results-export-research").disabled = !dataset.rows.length || researchExportInFlight;
  const projected = visible.slice(Math.max(0,resultsPageSize-50), resultsPageSize).map(({event, ...entry}) =>
    [entry,globalThis.TambanProvisional?.read(event,entry.grade)]);
  const key = JSON.stringify([resultsSource, dataset.scope, resultsPageSize, visible.length, resultsEvidence?.id, resultsSelection[resultsSource], projected]);
  if (key === recentHistoryKey && elements.resultsGroups.childElementCount) return;
  if (legacyRows.length && legacyDisclosure.open) {
    globalThis.TambanFeatureMonitor?.renderOverview(legacyMonitor, legacyRows, {source: resultsSource});
  }
  rememberResultsDisclosures();
  renderedResultsSource = resultsSource;
  recentHistoryKey = key;
  renderResultRows(visible, resultsEvents.length);
}
function selectResultsSource(source) {
  if (!resultDatasets[source] || source === "upload" && !resultDatasets.upload.scope) return;
  rememberResultsDisclosures();
  if (resultsSource !== source) {
    resultsEvidence = null;
    resultsPageSize = 50;
    $("results-search").value = "";
    $("results-status-filter").value = "";
  }
  resultsSource = source; recentHistoryKey = null;
  renderResultsDashboard(null, {renderOnly: true});
  if (source === "live") void loadResultsDashboard();
}
function mountResultsDashboard(inUpload = false) {
  if (inUpload) {
    elements.uploadResults.append(elements.resultsDashboard);
    elements.resultsDashboard.querySelector(".results-source-label").after(elements.resultsCounts);
    elements.uploadResults.classList.toggle("hidden", !resultDatasets.upload.scope);
  } else {
    resultsHomeAnchor.after(elements.resultsDashboard);
    $("live-grade-mount").append(elements.resultsCounts);
  }
}
let resultsRequestInFlight = false;
let loadedResultsRevision = null;
async function loadResultsDashboard() {
  const scope = resultsScope(); const revision = analyticsVersion(latestStatus);
  if (document.hidden || controlRequestInFlight || !latestStatus?.durable_session?.session_id || resultsRequestInFlight || selectedView !== "live" || resultsSource !== "live" || loadedResultsRevision === revision) return;
  const synced = resultDatasets.live.scope === scope && resultDatasets.live.rows.length === latestStatus.counters?.total;
  if (synced && !latestStatus.durable_session?.event_persistence_failed && latestStatus.durable_session?.active) {
    // Live status already carries the most recent events and grade updates.
    // Fetch paged history only to backfill missing rows after a refresh or gap.
    loadedResultsRevision = revision;
    return;
  }
  resultsRequestInFlight = true;
  try {
    const response = await fetch(`/api/history?page=1&page_size=100&range_name=current_session&compact=true&session_id=${encodeURIComponent(scope)}`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    let items = data.items || data.recent_history || [];
    for (let page = 2; page <= Number(data.total_pages || 1); page += 1) {
      const pageResponse = await fetch(`/api/history?page=${page}&page_size=100&range_name=current_session&compact=true&session_id=${encodeURIComponent(scope)}`);
      if (!pageResponse.ok) throw new Error(`HTTP ${pageResponse.status}`);
      const pageData = await pageResponse.json();
      items = items.concat(pageData.items || []);
    }
    if (controlRequestInFlight || scope !== resultsScope() || revision !== analyticsVersion(latestStatus)) return;
    renderResultsDashboard(items, {source: "live", scope, metadata: {source_name: "Live inspection session", session_id: scope, model_info: latestStatus?.model_info}});
    loadedResultsRevision = revision;
  } catch (error) {
    if (resultsSource === "live") elements.resultsSummary.textContent = `Unable to load fish-level results: ${error.message}`;
  } finally {
    resultsRequestInFlight = false;
  }
}
function selectedResultEvents() {
  const dataset = resultDatasets[resultsSource];
  const completed = uniqueResultEvents(resultsEvents, dataset.scope).filter(event => !event._active_result);
  if (typeof resultTableRows === "function") return resultTableRows(completed, dataset.metadata).map(entry => entry.event);
  return completed.filter(event => resultsFilter === "All" || automaticResultGrade(event) === resultsFilter);
}
function recordedResultTimestamp(event, metadata = {}) {
  const analysis = event?.analysis || {};
  const candidates = [event?.timestamp, event?.analyzed_at, analysis.timestamp, analysis.analyzed_at,
    analysis.inspection_source?.analyzed_at, event?.source_metadata?.analyzed_at, metadata.analyzed_at];
  return candidates.find((value) => typeof value === "string" && value.trim() && Number.isFinite(Date.parse(value))) || "";
}
function hasBodyWidthExportEvidence(event) {
  const width = event?.analysis?.body_width;
  const configuration = width?.threshold_configuration;
  return Boolean(width && typeof width === "object" && Object.keys(width).length &&
    configuration && typeof configuration === "object" && Object.keys(configuration).length);
}
function hasCompleteInspectionAnalysis(event) {
  const geometry = event?.analysis?.geometric_support;
  return event?.analysis?.verdict_source === "Model 1 Direct Rejection" ||
    hasBodyWidthExportEvidence(event) && Boolean(geometry && typeof geometry === "object" &&
    Object.hasOwn(geometry, "original_grade") && Object.hasOwn(geometry, "final_grade"));
}
async function normalizeInspectionFish(fish, sourceMetadata = {}, schemaVersion = null) {
  const rows = Array.isArray(fish) ? fish : [];
  const withRecordedDates = (events) => events.map((event) => {
    const timestamp = recordedResultTimestamp(event, sourceMetadata);
    return timestamp && !event.timestamp ? {...event, timestamp} : event;
  });
  if (schemaVersion === "body_width_v3" || rows.every(hasCompleteInspectionAnalysis)) return withRecordedDates(rows);
  const response = await fetch("/api/inspection-results/normalize", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({fish: rows, source_metadata: sourceMetadata}),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || !Array.isArray(payload.fish) || payload.fish.length !== rows.length || !payload.fish.every(hasCompleteInspectionAnalysis)) {
    const detail = response.ok ? "The normalization response is incomplete." : payload.detail || `HTTP ${response.status}`;
    if (response.ok || response.status === 404 || response.status === 405) {
      throw new Error(`Body width analysis is incomplete. Restart the backend, reload this page, and analyze the media again. ${detail}`);
    }
    throw new Error(`Body width analysis could not be completed. ${detail}`);
  }
  return withRecordedDates(payload.fish);
}
async function liveEvidencePage(scope, query) {
  const response = await fetch(`/api/history?session_id=${encodeURIComponent(scope)}&range_name=current_session&${query}`);
  if (!response.ok) throw new Error(`Saved evidence unavailable (HTTP ${response.status}).`);
  return response.json();
}
async function loadLiveEvidence(cell, event, scope) {
  cell.textContent = "Loading saved evidence...";
  try {
    const page = await liveEvidencePage(scope, `page_size=1&track_id=${encodeURIComponent(event.track_id)}`);
    const item = page.items?.[0];
    if (!item || item.track_id !== event.track_id || item.session_id !== scope) throw new Error("Waiting for this inspection to be saved. Reopen to retry.");
    if (scope !== resultsScope() || !cell.isConnected) return;
    cell.replaceChildren();
    if (window.Station) cell.append(window.Station.button("Review or flag fish",()=>openHistoryAnalysis(item)));
    appendResultCard(cell, {...item, _inspection_source: "live"}).open = true;
  } catch (error) { cell.textContent = error.message; }
}
async function ensureNormalizedResultsForExport() {
  const source = resultsSource; const dataset = resultDatasets[source]; const scope = dataset.scope;
  if (dataset.rows.every(hasCompleteInspectionAnalysis)) return true;
  const submittedRows = dataset.rows;
  try {
    let fish;
    if (source === "live") {
      const rows = new Map();
      let page = 1;
      while (true) {
        const data = await liveEvidencePage(scope, `page_size=25&page=${page}`);
        for (const row of data.items || []) rows.set(row.track_id, row);
        if (page >= (data.total_pages || 1)) break;
        page += 1;
      }
      fish = submittedRows.map(row => rows.get(row.track_id));
      if (fish.some(row => !row || row.session_id !== scope)) throw new Error("Waiting for completed inspections to be saved.");
    } else fish = await normalizeInspectionFish(submittedRows, dataset.metadata);
    if (source !== resultsSource || scope !== resultDatasets[source].scope || submittedRows !== dataset.rows) return false;
    renderResultsDashboard(fish, {source, complete: true, scope, metadata: {...dataset.metadata, normalization_error: null}});
    return true;
  } catch (error) {
    const message = error instanceof Error ? error.message : "Body width analysis is incomplete; restart the backend and analyze the media again.";
    if (source === resultsSource && scope === resultDatasets[source].scope) {
      dataset.metadata.normalization_error = message;
      elements.resultsSummary.textContent = message;
      if (source === "upload") elements.uploadStatus.textContent = message;
    }
    return false;
  }
}
function flattenResultData(value, prefix = "", output = {}) {
  Object.entries(value || {}).forEach(([key, item]) => {
    const name = prefix ? `${prefix}.${key}` : key;
    if (item && typeof item === "object" && !Array.isArray(item)) flattenResultData(item, name, output);
    else output[name] = Array.isArray(item) ? JSON.stringify(item) : item ?? "";
  });
  return output;
}
function resultExportRecord(event, technical = true) {
  const analysis = event.analysis || {}; const geometry = analysis.geometric_support || {};
  const overall = analysis.supporting_feature_fusion || {};
  const overallApplied = overall.contribution_applied === true;
  const originalModel2 = overall.original_model2_decision || {};
  const appliedWeight = {}, actualContribution = {}, effectiveWeight = {};
  for (const [name, component] of Object.entries(overall.components || {})) {
    effectiveWeight[name] = component.effective_weight ?? null;
    const originalUsed = name === "model2" && originalModel2.used === true;
    const used = component.used_in_final_decision ?? (overallApplied && component.eligible !== false);
    appliedWeight[name] = originalUsed ? originalModel2.applied_weight ?? 0
      : used ? component.applied_weight ?? component.effective_weight ?? 0 : 0;
    const recorded = originalUsed ? originalModel2.actual_weighted_contribution
      : component.actual_weighted_contribution || component.weighted_contribution;
    actualContribution[name] = Object.fromEntries(Object.entries(recorded || {})
      .map(([grade, score]) => [grade, originalUsed || used ? score : 0]));
  }
  const segmentation = analysis.segmentation || {};
  const segmentationTimings = segmentation.timings || {};
  const segmentationOverlay = segmentation.mask_overlay || {};
  const segmentationNumber = value => typeof value === "number" && Number.isFinite(value) ? value : "";
  const segmentationEvidence = Object.fromEntries(Object.entries(segmentation).filter(([key]) => key !== "source_preview_image"));
  if (segmentation.mask_overlay) segmentationEvidence.mask_overlay = Object.fromEntries(Object.entries(segmentationOverlay).filter(([key]) => key !== "source_preview_image"));
  const fishGeometry = analysis.fish_geometry || {}; const physical = fishGeometry.physical_calibration || {};
  const sampling = fishGeometry.sampling || {}; const candidates = fishGeometry.candidate_measurements || {};
  const estimated = ["bounded_working_grid", "mobilesam_candidate"].includes(sampling.mode) && sampling.estimated === true;
  const samEstimated = estimated && sampling.mode === "mobilesam_candidate";
  const measured = fishGeometry.status === "measured" && !estimated; const physicalApplied = measured && physical.validated === true && physical.status === "Applied";
  const measuredNumber = (value) => measured && typeof value === "number" && Number.isFinite(value) ? value : "";
  const physicalNumber = (value) => physicalApplied ? measuredNumber(value) : "";
  const width = analysis.body_width || {}; const metadata = resultDatasets[resultsSource].metadata;
  const timestamp = recordedResultTimestamp(event, metadata);
  event = timestamp && !event.timestamp ? {...event, timestamp} : event;
  const calibration = width.calibration_status || (width.score_status === "Calibrated" ? "Calibrated" : "Not calibrated");
  const points = geometry.class_c_points ?? width.class_c_supporting_points;
  const {damage, validated: damageValidated, suspected: damageSuspected, state: damageState} = surfaceDamageEvidence(event);
  const texture = analysis.supporting_image_measurements?.texture || {};
  const reason = verdictReason(event);
  const framePerformance = analysis.frame_performance || {};
  const stagePerformance = analysis.performance || {};
  const trace = analysis.traceability || {};
  const aiGrade = aiFinalGrade(event);
  const provisionalFields = globalThis.TambanProvisional?.fields(globalThis.TambanProvisional.read(event,aiGrade)) || {};
  const audit = globalThis.TambanProvisional?.auditFor?.(event,aiGrade);
  if (audit) Object.assign(provisionalFields,{"Grading method":audit.decision_method || "", "Required anatomy present (%)":Number.isFinite(audit.required_completeness) ? audit.required_completeness*100 : "",
    "Decision evidence (JSON)":JSON.stringify(audit)});
  const verifiedGrade = globalThis.TambanLearning?.verified(event) || "";
  let reviewOutcome = "Awaiting verified grade";
  if (verifiedGrade) {
    reviewOutcome = aiGrade === "Ungraded" ? "AI abstained"
      : aiGrade === verifiedGrade ? "Matches verified grade" : "Differs from verified grade";
  }
  const regions = observedRegions(event);
  const missingRegions = ["Head", "Body", "Tail"].filter(region => !regions.includes(region));
  const scope = analysis.geometry_summary;
  const scopedDimensions = {
    "Visible specimen length (px)": scope?.visible_length_px ?? "",
    "Visible specimen maximum width (px)": scope?.visible_max_width_px ?? "",
    "Complete fish length (px)": scope?.whole_fish_length_px ?? "",
    "Complete fish width (px)": scope?.whole_fish_width_px ?? "",
    "Body length (px)": scope?.body_length_px ?? "",
    "Body maximum width (px)": scope?.body_width_px ?? "",
    "Body H/W ratio": scope?.body_height_to_width_ratio ?? "",
    "Body geometry reliable": scope?.body_reliable ?? "",
    "Complete fish geometry reliable": scope?.whole_fish_reliable ?? "",
    "Grading geometry scope": scope?.grading_geometry_scope ?? "",
    "Grading geometry method": scope?.grading_geometry_method ?? "",
  };
  if (technical === false) {
    const whole = analysis.whole_fish_feature_measurements?.features || {};
    const utilization = analysis.inspection_evidence?.utilization || {};
    const components = overall.components || {};
    const measurements = family => utilization[family]?.applied ? utilization[family].measurements || {}
      : whole[family]?.measurement_reliable ? whole[family].raw_measurements || {} : utilization[family]?.measurements || {};
    const size = measurements("size"), crack = measurements("crack"), color = measurements("color");
    const texture = measurements("texture"), brightness = analysis.brightness || {};
    const crackReview = damage.crack_review || {};
    return {
      "Schema version": "tamban_grading_csv_v1",
      "Analysis outcome": "Fish detected",
      "Fish ID": event.fish_number ?? (resultsSource === "upload" && !event.session_id ? event.id ?? event.track_id ?? event.fish_id ?? "" : ""),
      "Observation ID": event.learning?.observation_id || "",
      "Source ID": event.learning?.source_id || metadata.learning_source_id || metadata.video_job_id || event.session_id || "",
      "Source": metadata.source_name || resultsSource,
      "Frame ID": analysis.inspection_source?.frame_id ?? "",
      "Timestamp": timestamp,
      "Original weighted grade": geometry.original_grade || "Not recorded",
      "Original weighted support (0-1)": geometry.original_support ?? "",
      "Final AI grade": aiGrade,
      "Final classification": resultGrade(event),
      "Human-verified grade": verifiedGrade,
      "Verified comparison": reviewOutcome,
      ...provisionalFields,
      "Verdict status": readableVerdictStatus(verdictStatus(event)),
      "Verdict source": analysis.verdict_source || "",
      "Grade rationale": reason.text || "",
      "Verdict reason codes": reason.label || "",
      "Ungraded reason": aiGrade === "Ungraded" ? reason.text || analysis.verdict_reason_code || "" : "",
      "Rejection reason": aiGrade === "Rejected" ? reason.text || analysis.verdict_reason_code || "" : "",
      "Detection confidence (0-1)": event.detector_confidence ?? analysis.model1_detection?.confidence ?? "",
      "Final combined support (0-1)": weightedFinalSupport(event) ?? "",
      "Class support scores": JSON.stringify(analysis.weighted_scores || {}),
      "Detected anatomical regions": regions.join(", "),
      "Head anatomical state": analysis.anatomical_verification?.parts?.Head?.state || "",
      "Body anatomical state": analysis.anatomical_verification?.parts?.Body?.state || "",
      "Structural damage evidence state": damageState,
      "Structural damage validation status": damageValidated ? "validated" : "unvalidated",
      "Structural discontinuity support extent (px)": damageValidated || damageSuspected ? damage.estimated_length_px ?? "" : "",
      "Crack candidate area (%)": crackReview.area_percent ?? "",
      "Crack candidate area fraction": crack.candidate_area_to_fish_area ?? damage.crack_density ?? "",
      "Crack candidate component count": crackReview.component_count ?? "",
      "Crack longest candidate span (%)": crackReview.longest_span_percent ?? "",
      "Crack candidate length (px)": damage.total_crack_length_px ?? crack.candidate_length_px ?? "",
      "Crack review status": crackReview.status || "",
      "Yellow coverage (%)": color.yellow_coverage_percent ?? "",
      "Yellow ratio": color.yellow_ratio ?? color.yellow_ratio_proxy ?? "",
      "Mean HSV value": brightness.status === "measured" ? brightness.mean_brightness ?? "" :
        (Number.isFinite(whole.color?.raw_measurements?.mean_value) && whole.color.measurement_reliable ?
          100 * whole.color.raw_measurements.mean_value : ""),
      "Mean HSV value unit": "percent",
      "Specular highlights (%)": analysis.oiliness?.highlight_fraction_percent ?? "",
      "Texture GLCM contrast": texture.glcm_contrast ?? texture.normalized_glcm_contrast ?? "",
      "Texture LBP entropy": texture.lbp_entropy ?? "",
      "Measured fish length (px)": scope ? scope.whole_fish_length_px ?? "" : measuredNumber(fishGeometry.fish_length_px),
      "Maximum body width (px)": scope ? scope.body_width_px ?? "" : measuredNumber(fishGeometry.max_body_width_px),
      "Relative body width ratio (segmentation)": scope ? size.body_width_to_length_ratio ?? "" : measuredNumber(fishGeometry.relative_width_ratio),
      ...scopedDimensions,
      "Relative body width proxy": width.relative_width_proxy ?? "",
      "Body width reliability": width.reliability || "",
      "Calibration status": calibration,
      "Class C width points (0-10)": points ?? (String(calibration).toLowerCase() === "not calibrated" ? "Not calibrated" : ""),
      "Width score contributed": width.score_contributed ?? geometry.contribution_applied ?? false,
      "Width contribution reason": geometry.contribution_reason || width.contribution_reason || "",
      "Feature reliability": JSON.stringify(Object.fromEntries(["size", "crack", "color", "texture"].map(name =>
        [name, components[name]?.measurement_reliable ?? whole[name]?.measurement_reliable ?? null]))),
      "Overall weighted mixture applied": overallApplied,
      "Grade trace": JSON.stringify(analysis.grade_trace || {}),
      "Configured weights": JSON.stringify(overall.configuration?.weights || {}),
      "Overall effective feature weights": JSON.stringify(effectiveWeight),
      "Overall applied feature weights": JSON.stringify(appliedWeight),
      "Overall actual weighted contributions": JSON.stringify(actualContribution),
      "Model 1 checkpoint": trace.model1_checkpoint || "",
      "Model 2 ID": trace.model2_id || metadata.model2_id || "",
      "Model 2 checkpoint": trace.model2_checkpoint || "",
      "Requested segmentation backend": metadata.segmentation_backend_requested || "",
      "Upload processing (ms)": metadata.performance?.upload_processing_ms ?? "",
      "Time to result (ms)": metadata.time_to_result_ms ?? "",
      "Analysis processing (ms)": metadata.performance?.total_processing_ms ?? framePerformance.total_processing_ms ?? "",
      "Model 1 inference (ms)": framePerformance.model1_inference_ms ?? "",
      "Model 2 inference (ms)": stagePerformance.model2_inference_ms ?? "",
      "Segmentation processing (ms)": framePerformance.segmentation_processing_ms ?? "",
      "Video frames analyzed": metadata.frames_processed ?? "",
      "Video frame sample interval": metadata.counting?.frame_sample_interval ?? "",
    };
  }
  const record = {
    "Overall weighted mixture applied": overallApplied,
    "Grade trace": JSON.stringify(analysis.grade_trace || {}),
    "Configured weights": JSON.stringify(overall.configuration?.weights || {}),
    "Overall effective feature weights": JSON.stringify(effectiveWeight),
    "Overall applied feature weights": JSON.stringify(appliedWeight),
    "Overall actual weighted contributions": JSON.stringify(actualContribution),
    "Fish ID": operatorFishLabel(event),
    "Unique identity": resultIdentity(event, resultDatasets[resultsSource].scope),
    "Source": resultDatasets[resultsSource].metadata.source_name || resultsSource,
    "Timestamp": timestamp, "Original weighted grade": geometry.original_grade || "Not recorded",
    "Original weighted support (0-1)": geometry.original_support ?? "", "Final AI grade": aiFinalGrade(event),
    "Final classification": resultGrade(event), "Final combined support (0-1)": weightedFinalSupport(event) ?? "",
    "Width changed classification": geometry.width_changed_classification ?? width.width_changed_classification ?? false,
    "Body width measurement status": width.measurement_status || "Unavailable",
    "Body width reliability": width.reliability || "Unavailable",
    "Relative body width proxy": width.relative_width_proxy ?? "",
    "Calibration status": calibration,
    "Class C width points (0-10)": points ?? (String(calibration).toLowerCase() === "not calibrated" ? "Not calibrated" : width.score_status || "Unavailable"),
    "Class C width points status": width.score_status || calibration,
    "Geometric score contribution": geometry.applied_score_shift ?? 0,
    "Width score contributed": width.score_contributed ?? geometry.contribution_applied ?? false,
    "Width contribution reason": geometry.contribution_reason || width.contribution_reason || "Unavailable",
    "Ungraded reason": aiFinalGrade(event) === "Ungraded" ? verdictReason(event).text || analysis.verdict_reason_code || "Insufficient reliable evidence" : "",
    "Body Width Analysis": JSON.stringify(analysis.body_width || {}),
    "Measured fish length (px)": scope ? scope.whole_fish_length_px ?? "" : measuredNumber(fishGeometry.fish_length_px),
    "Maximum body width (px)": scope ? scope.body_width_px ?? "" : measuredNumber(fishGeometry.max_body_width_px),
    ...scopedDimensions,
    "Relative body width ratio (segmentation)": measuredNumber(fishGeometry.relative_width_ratio),
    "Fish measurement status": fishGeometry.status || "unavailable",
    "Fish measurement reliability": fishGeometry.reliability || "Unavailable",
    "Fish measurement reliability reasons": Array.isArray(fishGeometry.reasons) ? fishGeometry.reasons.join("; ") : "No per-fish silhouette measurement recorded",
    "Fish measurement method": fishGeometry.method || "Unavailable",
    "Fish orientation (degrees)": measuredNumber(fishGeometry.orientation_degrees),
    "Measurement validation": !estimated && fishGeometry.measurement_validated === true ? "Validated" : "Not validated",
    "Silhouette measurement used for grading": !estimated && fishGeometry.used_for_grading === true,
    "Physical length (cm)": physicalNumber(fishGeometry.fish_length_cm),
    "Physical maximum body width (cm)": physicalNumber(fishGeometry.max_body_width_cm),
    "Physical calibration status": samEstimated ? "Not applied: experimental mask ownership and anatomical boundary are not validated" : estimated ? "Not applied: sampled foreground boundary is not validated" : physical.status || "Not calibrated",
    "Physical calibration": JSON.stringify(physical),
    "Fish Geometry Analysis": JSON.stringify(fishGeometry),
    "Body Width Threshold Configuration": JSON.stringify(analysis.body_width?.threshold_configuration || {}),
    "Source metadata": JSON.stringify(resultDatasets[resultsSource].metadata),
    "Complete fish event": JSON.stringify(event),
    "Structural damage evidence state": damageState,
    "Structural damage validation status": damageValidated ? "validated" : "unvalidated",
    "Structural damage confidence interpretation": damage.confidence_kind || "Unvalidated heuristic; not a damage probability",
    "Structural damage evidence explanation": damage.reason || "Structural damage evidence was not recorded for this observation.",
    "Complete Structural Damage Evidence": JSON.stringify(damage),
    "Structural discontinuity support extent (px)": damageValidated || damageSuspected ? damage.estimated_length_px ?? "" : "",
    "Structural length interpretation": damage.length_method || "Unvalidated image extent",
    "Structural location coordinate space": damage.coordinate_space || "Unavailable: coordinate provenance not recorded",
    "Texture analysis status": texture.status || "unavailable",
    "Texture unavailability explanation": texture.missing_value_reason || (texture.status === "measured" ? "" : "Texture analysis was not recorded for this observation"),
    "Complete Texture Evidence": JSON.stringify(texture),
    "Foreground Segmentation Evidence": JSON.stringify(analysis.fish_mask || {}),
    "Frame Mask Reuse Diagnostics": JSON.stringify(analysis.mask_context || {}),
    "Inspection Stage Performance": JSON.stringify(analysis.performance || {}),
    "Inspection Compute Configuration": JSON.stringify(analysis.performance?.compute_report || {}),
  };
  const estimatedNumber = (value) => estimated && typeof value === "number" && Number.isFinite(value) && value > 0 ? value : "";
  const fusion = analysis.feature_fusion || {}, structural = fusion.structural || {}, eligibility = fusion.eligibility || {};
  const structuralValidated = structural.status === "confirmed" && structural.severity_validated === true && structural.source_bound === true && Boolean(structural.validation_provenance && Object.keys(structural.validation_provenance).length);
  const structuralApplied = structuralValidated && structural.used_for_grading === true;
  const verification = analysis.anatomical_verification && typeof analysis.anatomical_verification === "object" && !Array.isArray(analysis.anatomical_verification) ? analysis.anatomical_verification : {};
  const anatomyBoolean = value => value === true ? "Yes" : value === false ? "No" : "";
  const anatomyConfidence = value => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1 ? Number((value * 100).toFixed(4)) : "";
  const anatomyReviewReason = verification.review_reason || (verification.status === "UNCERTAIN" ? verification.reason : "") || "";
  const anatomyNeedsReview = ["NEEDS_REVIEW", "NEEDS REVIEW"].includes(String(analysis.verdict_status || "").toUpperCase()) || verification.status === "UNCERTAIN";
  const anatomyRecord = {
    "Head / Body anatomical verification status": verification.status || "UNAVAILABLE",
    "Secondary anatomical verification activated": anatomyBoolean(verification.activated),
    "Anatomy automatic rejection applied": anatomyBoolean(verification.automatic_rejection),
    "Confirmed missing anatomical parts": Array.isArray(verification.missing_regions) ? verification.missing_regions.join("; ") : "",
    "Anatomical automatic rejection reason": verification.rejection_reason || "",
    "Anatomical verification explanation": verification.reason || "Anatomical verification was not recorded for this observation.",
    "Complete anatomical verification": JSON.stringify(verification),
  };
  for (const region of ["Head", "Body"]) {
    const primary = verification.primary?.[region] || {}, part = verification.parts?.[region] || {};
    const unavailable = primary.status === "unavailable";
    Object.assign(anatomyRecord, {
      [`Model 2 ${region} detected`]: unavailable ? "" : anatomyBoolean(primary.detected),
      [`Model 2 ${region} detection status`]: primary.status || "Not recorded",
      [`Model 2 ${region} detection confidence (%)`]: unavailable ? "" : anatomyConfidence(primary.confidence),
      [`${region} anatomical state`]: part.state || "UNAVAILABLE",
      [`${region} anatomical verification source`]: part.source || "",
      [`${region} anatomical verification confidence (%)`]: anatomyConfidence(part.confidence),
      [`${region} anatomical verification explanation`]: part.reason || "",
    });
  }
  Object.assign(anatomyRecord, {
    "Anatomical verification Fish ID": verification.fish_id ?? "",
    "Anatomical verification frame ID": verification.frame_id ?? "",
    "Anatomical review reason": anatomyReviewReason,
    "Anatomical uncertainty causes": Array.isArray(verification.uncertainty_causes) ? verification.uncertainty_causes.join("; ") : "",
    "Reason for NEEDS REVIEW": anatomyNeedsReview ? anatomyReviewReason || analysis.verdict_reason_text || "Review reason was not recorded." : "",
    "Anatomical geometry evidence limitation": "Diagnostic only; silhouette geometry is not independently validated to prove anatomical presence or absence.",
  });
  const tailPrimary = verification.primary?.Tail || {}, tailUnavailable = tailPrimary.status === "unavailable";
  Object.assign(anatomyRecord, {
    "Model 2 Tail detected (optional)": tailUnavailable ? "" : anatomyBoolean(tailPrimary.detected),
    "Model 2 Tail detection status (optional)": tailPrimary.status || "Not recorded",
    "Model 2 Tail detection confidence (%) (optional)": tailUnavailable ? "" : anatomyConfidence(tailPrimary.confidence),
  });
  for (const region of ["Head", "Body"]) {
    const records = Array.isArray(verification.parts?.[region]?.evidence) ? verification.parts[region].evidence : [];
    const summary = records.filter(record => record && typeof record === "object" && !Array.isArray(record)).map(record =>
      [["review_id", "Review"], ["reviewer", "reviewer"], ["source", "type"], ["source_id", "source"], ["fish_id", "Fish"], ["frame_id", "frame"]]
        .filter(([key]) => record[key] != null && record[key] !== "").map(([key, label]) => `${label}: ${record[key]}`).join("; ")).filter(Boolean).join(" | ");
    anatomyRecord[`${region} recorded anatomical supporting evidence`] = summary;
    anatomyRecord[`${region} recorded anatomical supporting evidence (JSON)`] = JSON.stringify(records);
  }
  return {
    "Fish ID": record["Fish ID"],
    "Source": record.Source,
    "Timestamp": timestamp,
    "Final AI grade": aiGrade,
    ...provisionalFields,
    "Human-verified grade": verifiedGrade,
    "Verified comparison": reviewOutcome,
    "Verdict status": readableVerdictStatus(verdictStatus(event)),
    "Verdict source": analysis.verdict_source || "",
    "Grade rationale": reason.text || "",
    "Verdict reason codes": reason.label,
    "Class support scores": JSON.stringify(overall.final_scores || analysis.weighted_scores || {}),
    "Grading evidence details": Array.isArray(analysis.explanation) ? analysis.explanation.join(" | ") : "",
    "Detected anatomical regions": regions.join(", "),
    "Regions with no recorded detection": missingRegions.join(", "),
    "Model 1 checkpoint": trace.model1_checkpoint || "",
    "Model 2 ID": trace.model2_id || metadata.model2_id || "",
    "Model 2 checkpoint": trace.model2_checkpoint || "",
    "Requested segmentation backend": metadata.segmentation_backend_requested || "",
    "Upload processing (ms)": metadata.performance?.upload_processing_ms ?? "",
    "Time to result (ms)": metadata.time_to_result_ms ?? "",
    "Analysis processing (ms)": metadata.performance?.total_processing_ms ?? framePerformance.total_processing_ms ?? "",
    "Shared frame processing (ms)": framePerformance.total_processing_ms ?? "",
    "Model 1 inference (ms)": framePerformance.model1_inference_ms ?? "",
    "Model 2 inference (ms)": stagePerformance.model2_inference_ms ?? "",
    "Segmentation processing (ms)": framePerformance.segmentation_processing_ms ?? "",
    "Runtime scope": metadata.performance?.upload_timing_scope || metadata.performance?.timing_scope || framePerformance.timing_scope || "",
    "Video frames analyzed": metadata.frames_processed ?? "",
    "Video frame sample interval": metadata.counting?.frame_sample_interval ?? "",
    "Evidence execution details": JSON.stringify(analysis.measurement_execution || {}),
    "Review focus": reviewOutcome === "Differs from verified grade" ? "Inspect class support and applied feature weights for the verified grade."
      : aiGrade === "Ungraded" ? "Inspect the verdict rationale and unavailable or low-confidence evidence."
      : reviewOutcome === "Awaiting verified grade" ? "Compare the prediction with independent annotation." : "",
    ...globalThis.TambanFeatureMonitor?.exportColumns(event),...record, ...(typeof surfaceFeatureExport === "function" ? surfaceFeatureExport(event) : {}), ...flattenResultData(event, "record"),
    ...anatomyRecord,
    "Estimated fish length (px; sampled mask)": estimatedNumber(candidates.fish_length_px),
    "Estimated maximum body width (px; sampled mask)": estimatedNumber(candidates.max_body_width_px),
    "Estimated relative body width ratio": estimatedNumber(candidates.relative_width_ratio),
    "Estimated geometry interpretation": samEstimated ? "Native-pixel estimate from an experimental MobileSAM candidate; fish ownership and anatomical boundaries are not validated. Excluded from centimeters and width grading." : estimated ? "Native-pixel estimate from a sampled CPU mask; not validated for anatomical measurement, centimeters, or width grading" : "",
    "Geometry sampling and uncertainty": sampling.mode ? JSON.stringify(sampling) : "",
    "Shared Frame Stage Performance": JSON.stringify(analysis.frame_performance || {}),
    "Process GPU Memory": JSON.stringify(analysis.frame_performance?.gpu_memory || {}),
    "Fish segmentation backend": segmentation.backend || "",
    "Fish candidate mask status": segmentation.status || "",
    "Fish candidate ownership checks": segmentation.ownership_status || "",
    "Fish candidate validation": segmentation.backend === "mobilesam_experimental" || segmentation.experimental === true ? "Not independently validated (experimental)" : segmentation.validation_status || "",
    "Segmentation model mask score (not ownership confidence)": segmentationNumber(segmentation.mask_score_unvalidated ?? segmentation.mask_score),
    "Fish candidate reliability explanation": Array.isArray(segmentation.reasons) ? segmentation.reasons.join("; ") : segmentation.reason || "",
    "Segmentation checkpoint SHA-256": segmentation.checkpoint_sha256 || segmentation.checkpointsha || "",
    "Segmentation original frame ID": segmentationOverlay.frame_id ?? segmentation.frame_id ?? "",
    "Shared image embedding (ms; do not sum across fish)": segmentationNumber(segmentationTimings.embedding_ms ?? segmentationTimings.image_embedding_ms ?? segmentation.shared_embedding_ms),
    "Fish candidate mask decoding (ms)": segmentationNumber(segmentationTimings.mask_decode_ms ?? segmentationTimings.prompt_ms),
    "Experimental mask used for grading": segmentation.backend === "mobilesam_experimental" || segmentation.experimental === true ? "No" : "",
    "Experimental shadow ownership (not applied)": Object.keys(segmentation.shadow_association || {}).length ? JSON.stringify(segmentation.shadow_association) : "",
    "Fish candidate segmentation evidence (previews omitted)": Object.keys(segmentationEvidence).length ? JSON.stringify(segmentationEvidence) : "",
    "Representative central Body width (px)": measuredNumber(fishGeometry.representative_body_width_px),
    "Whole-fish oriented maximum width (px)": measuredNumber(fishGeometry.whole_fish_max_width_px),
    "Whole-fish oriented length-to-width ratio": measuredNumber(fishGeometry.whole_fish_length_to_width_ratio),
    "Body profile longitudinal length (px)": measuredNumber(fishGeometry.body_profile_length_px),
    "Body width-to-Body-length ratio": measuredNumber(fishGeometry.body_width_to_length_ratio),
    "Body width profile CV": measuredNumber(fishGeometry.body_width_profile_cv),
    "Body region independently validated": !estimated && fishGeometry.body_region_validated === true,
    "Geometry ownership independently validated": !estimated && fishGeometry.ownership_validated === true,
    "Anatomical measurement units": JSON.stringify(fishGeometry.units || {}),
    "Unvalidated anatomical geometry estimates": estimated ? JSON.stringify(candidates) : "",
    "Width calibration reference metric": width.reference_metric || width.metric || "Not calibrated",
    "Width reviewed reference sample count": width.reference_sample_count ?? "",
    "Reviewed structural severity": structuralValidated ? structural.severity : "Unassessed",
    "Structural severity independently validated": structuralValidated,
    "Structural grading calibration status": structural.calibration_status || "Not calibrated",
    "Applied structural support shift (fraction)": structuralApplied ? structural.score_shift ?? 0 : 0,
    "Validated structural evidence used for grading": structuralApplied,
    "Structural contribution explanation": structural.contribution_reason || "No validated structural grading rule applied.",
    "Class A eligibility restricted by validated rule": structuralValidated && eligibility.rule_applied === true && eligibility.class_a_eligible === false,
    "Class A eligibility rule and provenance": JSON.stringify(eligibility),
    "Structural evidence changed classification": structuralApplied && fusion.structural_changed_classification === true,
    "Feature fusion original anatomical grade": fusion.original_grade || geometry.original_grade || "",
    "Feature fusion final eligible grade": fusion.final_grade || aiFinalGrade(event),
    "Geometry and structural feature fusion": JSON.stringify(fusion),
    "Decision fusion mode": fusion.decision_fusion?.mode || "Not recorded",
    "Model 2-only prediction": fusion.decision_fusion?.model_only_prediction || fusion.original_grade || "Not recorded",
    "Feature-only supporting prediction": fusion.decision_fusion?.feature_only_leading_grades?.length > 1 ? `Tied: ${fusion.decision_fusion.feature_only_leading_grades.join(" / ")}` : fusion.decision_fusion?.feature_only_prediction || "Unavailable",
    "Fusion Model 2 calibrated leading grades": fusion.decision_fusion ? JSON.stringify(fusion.decision_fusion.model2_leading_grades || []) : "",
    "Fusion feature-only leading grades": fusion.decision_fusion ? JSON.stringify(fusion.decision_fusion.feature_only_leading_grades || []) : "",
    "Fusion combined leading grades": fusion.decision_fusion ? JSON.stringify(fusion.decision_fusion.combined_leading_grades || []) : "",
    "Fusion features distinguishing tied Model 2 grades": fusion.decision_fusion ? JSON.stringify(fusion.decision_fusion.tie_resolving_features || []) : "",
    "Final fused prediction": fusion.decision_fusion?.final_fused_prediction || aiFinalGrade(event),
    "Evidence agreement score": fusion.decision_fusion?.evidence_agreement_score ?? "Unavailable",
    "Model-to-feature disagreement": fusion.decision_fusion?.model_to_feature_disagreement ?? "Unavailable",
    "Decision fusion state": fusion.decision_fusion?.decision_state || "Not recorded",
    "Fusion decision confidence": fusion.decision_fusion?.decision_confidence ?? "Not recorded",
    "Fusion review required": fusion.decision_fusion?.review_required ?? "Not recorded",
    "Fusion conflict reasons": (fusion.decision_fusion?.disagreement_reasons || []).join("; "),
    "Fusion configured weights": JSON.stringify(fusion.decision_fusion?.configured_weights || {}),
    "Fusion effective weights": JSON.stringify(fusion.decision_fusion?.effective_weights || {}),
    "Fusion feature reliability": JSON.stringify(fusion.decision_fusion?.per_feature_reliability || {}),
    "Fusion per-source class contributions": JSON.stringify(fusion.decision_fusion?.per_source_class_contributions ?? null),
    "Fusion per-feature class support changes": fusion.decision_fusion ? JSON.stringify(Object.fromEntries(Object.entries(fusion.decision_fusion.features || {}).map(([family, feature]) => [family, feature?.class_support_delta ?? null]))) : "",
    "Fusion resolved Model 2 score reasons": fusion.decision_fusion ? JSON.stringify(fusion.decision_fusion.resolved_score_review_reasons || []) : "",
    "Anatomical association diagnostics": JSON.stringify(analysis.quality_inference?.association || analysis.association || event.association || {}),
    "Anatomical part decisions and candidate scores": JSON.stringify((analysis.quality_inference?.association || analysis.association || event.association || {}).parts || []),
    "Anatomical inference and clipping provenance": JSON.stringify(analysis.quality_inference || {}),
    "Raw Model 2 detection diagnostics": JSON.stringify(analysis.model2_debug || {}),
  };
}
async function exportResultsCsv(allUploadRows = false, technical = true) {
  if (allUploadRows && resultsSource !== "upload") return;
  const rows = allUploadRows ? resultDatasets.upload.rows : selectedResultEvents();
  if (resultsSource === "live") {
    if (!rows.length) return;
    try {
      const response = await fetch("/api/export", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({format: "csv", complete_analysis: true, session_id: resultDatasets.live.scope,
          track_ids: rows.map(row => row.track_id)})});
      if (!response.ok) throw new Error((await response.json()).detail || "Export failed.");
      const anchor = document.createElement("a");
      anchor.href = URL.createObjectURL(await response.blob());
      anchor.download = "live-inspections.csv";
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(anchor.href), 1000);
    } catch (error) { elements.resultsSummary.textContent = error.message; }
    return;
  }
  if (!rows.every(hasCompleteInspectionAnalysis) && !await ensureNormalizedResultsForExport()) return;
  const exportRows = allUploadRows ? resultDatasets.upload.rows : selectedResultEvents();
  const records = exportRows.map(event => resultExportRecord(event, technical));
  const metadata = resultDatasets[resultsSource].metadata;
  if (!records.length && resultsSource === "upload" && !resultDatasets.upload.rows.length && ["whole_fish", "video"].includes(metadata.analysis_mode)) {
    const blank = technical ? {} : Object.fromEntries(Object.keys(resultExportRecord({}, false)).map(field => [field, ""]));
    records.push({...blank, "Source": metadata.source_name, "Timestamp": metadata.analyzed_at,
      "Analysis outcome": "No fish detected", "Upload processing (ms)": metadata.performance?.upload_processing_ms ?? "",
      "Analysis processing (ms)": metadata.performance?.total_processing_ms ?? "",
      "Time to result (ms)": metadata.time_to_result_ms ?? "",
      "Video frames analyzed": metadata.frames_processed ?? "",
      "Video frame sample interval": metadata.counting?.frame_sample_interval ?? "",
      "Requested segmentation backend": metadata.segmentation_backend_requested,
      [technical ? "Review focus" : "Grade rationale"]: "Check fish visibility, framing and Model 1 detection."});
    if (!technical) records[0]["Schema version"] = "tamban_grading_csv_v1";
  }
  const appendedFields = ["Estimated fish length (px; sampled mask)", "Estimated maximum body width (px; sampled mask)", "Estimated relative body width ratio", "Estimated geometry interpretation", "Geometry sampling and uncertainty", "Shared Frame Stage Performance", "Process GPU Memory", "Fish segmentation backend", "Fish candidate mask status", "Fish candidate ownership checks", "Fish candidate validation", "Segmentation model mask score (not ownership confidence)", "Fish candidate reliability explanation", "Segmentation checkpoint SHA-256", "Segmentation original frame ID", "Shared image embedding (ms; do not sum across fish)", "Fish candidate mask decoding (ms)", "Experimental mask used for grading", "Experimental shadow ownership (not applied)", "Fish candidate segmentation evidence (previews omitted)"];
  appendedFields.push("Anatomical association diagnostics", "Anatomical part decisions and candidate scores", "Anatomical inference and clipping provenance", "Raw Model 2 detection diagnostics");
  const allHeaders = [...new Set(records.flatMap((record) => Object.keys(record)))];
  const headers = [...allHeaders.filter((name) => !appendedFields.includes(name)), ...appendedFields.filter((name) => allHeaders.includes(name))];
  if (!headers.length) headers.push("Fish ID", "Final classification", "Complete fish event");
  const csvEscape = (value) => {
    let text = String(value ?? "");
    if (typeof value === "string" && (/^[\t\r\n]/.test(text) || /^[=+\-@]/.test(text.trimStart()))) text = "'" + text;
    return `"${text.replaceAll("\"", "\"\"")}"`;
  };
  const lines = [headers.map(csvEscape).join(","), ...records.map((record) => headers.map((field) => csvEscape(record[field])).join(","))];
  const blob = new Blob([`\ufeff${lines.join("\r\n")}`], {type: "text/csv;charset=utf-8"});
  const link = document.createElement("a");
  const filter = allUploadRows ? "all" : resultsFilter.toLowerCase().replaceAll(" ", "-");
  link.href = URL.createObjectURL(blob);
  link.download = `fish-inspection-${resultsSource}-${filter}${technical ? "-technical" : ""}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
let researchExportInFlight = false;
async function exportResearchDataset(fromHistory = false, fromUploadMenu = false, complete = false, summary = false) {
  if (researchExportInFlight || (fromHistory && exportInFlight)) return;
  const status = $(fromHistory ? "export-feedback" : fromUploadMenu ? "upload-research-status" : "results-research-status");
  const buttons = [$("results-export-research"), $("export-research-button"), $("upload-summary-zip"), $("upload-research-zip"), $("upload-complete-zip")].filter(Boolean);
  const uploadScope = resultDatasets.upload.scope;
  const isCurrent = () => !fromUploadMenu || uploadScope === resultDatasets.upload.scope;
  let payload;
  let missingFishCount = 0;
  let cancelRequested = false;
  const cancelButton = document.querySelector(`[data-cancel-research="${fromHistory ? "history" : fromUploadMenu ? "upload" : "results"}"]`);
  const cancel = () => {
    cancelRequested = true;
    cancelButton.disabled = true;
    status.textContent = "Cancelling research ZIP…";
  };
  try {
    if (fromHistory) {
      const scope = exportScope();
      if (scope.error) throw new Error(scope.error);
      payload = scope.payload;
    } else {
      const rows = fromUploadMenu ? resultDatasets.upload.rows : selectedResultEvents();
      const source = fromUploadMenu ? "upload" : resultsSource;
      const metadata = resultDatasets[source].metadata;
      const observationIds = rows.map(row => row.learning?.observation_id).filter(Boolean);
      if (observationIds.length && source === "upload") {
        payload = {observation_ids: [...new Set(observationIds)]};
        missingFishCount = rows.length - observationIds.length;
      } else if (rows.length && source === "upload" && metadata.video_job_id) {
        payload = {video_job_id: metadata.video_job_id, fish_ids: rows.map(row => row.id ?? row.track_id)};
      } else if (source === "upload" && metadata.learning_source_id) {
        payload = {source_id: metadata.learning_source_id};
      } else if (!rows.length) {
        throw new Error("No retained evidence is available for this selection.");
      } else if (source === "live") {
        const sessions = [...new Set(rows.map(row => row.session_id).filter(Boolean))];
        if (sessions.length !== 1 || !rows.every(row => row.session_id === sessions[0] && Number.isInteger(row.track_id)))
          throw new Error("Choose a saved inspection run in the export dialog to export these history records.");
        payload = {session_id: sessions[0], track_ids: rows.map(row => row.track_id), range: "current_session"};
      } else throw new Error("Retained source evidence is unavailable for these results. Analyze the original photo again to create saved observations, then export.");
    }
    researchExportInFlight = true;
    buttons.forEach(button => { button.disabled = true; });
    if (fromHistory) updateExportSelection({ preserveFeedback: true });
    if (fromUploadMenu) payload.detail = complete ? "full" : "recorded";
    else payload.detail = $(fromHistory ? "history-zip-level" : "results-zip-level")?.value || "full";
    if (summary) payload.detail = "summary";
    if (cancelButton) {
      cancelButton.disabled = false;
      cancelButton.classList.remove("hidden");
      cancelButton.addEventListener("click", cancel);
    }
    status.textContent = "Preparing research ZIP…";
    const response = await fetch("/api/export/research?background=true", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || `HTTP ${response.status}`);
    }
    const {job_id: jobId} = await response.json();
    const jobUrl = `/api/export/research/${encodeURIComponent(jobId)}`;
    for (;;) {
      if (cancelRequested) {
        const cancelled = await fetch(jobUrl, {method: "DELETE"});
        if (!cancelled.ok) throw new Error(`Cancellation request failed (HTTP ${cancelled.status}).`);
        if (isCurrent()) status.textContent = "Research ZIP cancelled.";
        return;
      }
      const check = await fetch(jobUrl, {cache: "no-store"});
      const job = await check.json();
      if (!check.ok || job.status === "error") throw new Error(job.error || job.detail || `HTTP ${check.status}`);
      if (cancelRequested) continue;
      if (job.status === "ready") break;
      if (job.status === "cancelled" || job.status === "cancelling") {
        if (isCurrent()) status.textContent = "Research ZIP cancelled.";
        return;
      }
      if (isCurrent()) status.textContent = job.total_fish ? `${job.stage} (${job.processed_fish}/${job.total_fish})` : job.stage;
      await new Promise(resolve => setTimeout(resolve, 500));
    }
    const link = document.createElement("a");
    link.href = `${jobUrl}/download`;
    link.download = "";
    link.click();
    if (isCurrent()) status.textContent = payload.detail === "summary"
      ? "Summary ZIP ready. See summary/fish.csv and summary/fish.json."
      : payload.source_id
      ? "Research ZIP ready with the retained source image. Use the grading CSV for the current analysis results."
      : "Research ZIP ready. See summary/fish.csv for saved observations and provenance/split_audit.json for split checks." +
        (missingFishCount ? ` The grading CSV includes ${missingFishCount} fish whose research observations could not be retained.` : "");
  } catch (error) {
    if (isCurrent()) status.textContent = `Research export unavailable: ${error instanceof Error ? error.message : String(error)}`;
  } finally {
    if (cancelButton) {
      cancelButton.removeEventListener("click", cancel);
      cancelButton.classList.add("hidden");
    }
    researchExportInFlight = false;
    $("results-export-research").disabled = !selectedResultEvents().length;
    updateUploadControls();
    updateExportSelection({ preserveFeedback: true });
  }
}
function resultReportHtml(rows = selectedResultEvents(), {metadata = resultDatasets[resultsSource].metadata, filter = resultsFilter, gradeFor = resultGrade} = {}) {
  const htmlEscape = (value) => String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll("\"", "&quot;");
  const table = (headers, values) => `<table><thead><tr>${headers.map((header) => `<th>${htmlEscape(header)}</th>`).join("")}</tr></thead><tbody>${values.map((row) => `<tr>${row.map((value) => `<td>${htmlEscape(value == null || value === "" ? "Not recorded" : value)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  const jsonTable = (value) => table(["Recorded field", "Value"], Object.entries(flattenResultData(value)).map(([key, item]) => [key, typeof item === "string" ? item : String(item)]));
  const distribution = sessionGradeBuckets.map((grade) => [grade, rows.filter((event) => gradeFor(event) === grade).length]);
  const groups = sessionGradeBuckets.map((grade) => [grade, rows.filter((event) => gradeFor(event) === grade)]).filter(([, items]) => items.length);
  const cards = groups.map(([grade, items]) => `<section><h2>${htmlEscape(grade)} (${items.length})</h2>${items.map((event) => {
    const analysis = event.analysis || {}; const geometry = analysis.geometric_support || {};
    const scores = sessionGradeBuckets.filter((name) => name !== "Ungraded").map((name) => [name, geometry.original_scores?.[name] ?? "Not recorded", analysis.weighted_scores?.[name] ?? geometry.final_scores?.[name] ?? "Not recorded"]);
    const measurements = ["Whole Fish", "Body", "Head", "Tail"].map((region) => {
      const reading = measurementRegion(event, region);
      return `<h4>${htmlEscape(region)} ROI — ${htmlEscape(reading.status)}</h4>${jsonTable({bbox: reading.box || null, ...reading.reading})}`;
    }).join("");
    const detections = (event.parts || []).map((part) => [part.source_class_name || "Not recorded", part.region || part.part, part.grade, part.confidence ?? part.evidence_score, JSON.stringify(part.bbox || null)]);
    const gradingConfig = {...analysis.grading_config}; delete gradingConfig.body_width;
    const {damage, validated, state: damageState} = surfaceDamageEvidence(event); const texture = analysis.supporting_image_measurements?.texture || {};
    const damageRows = [["Evidence state", damageState], ["Validation", validated ? "Validated with recorded provenance" : "Not validated for crack classification"], ["Confidence interpretation", damage.confidence_kind || "Unvalidated heuristic; not a damage probability"], ["Explanation", damage.reason || "Structural damage evidence was not recorded for this observation."], ["Recorded structural evidence", JSON.stringify(damage)]];
    const article = `<article><h3>${htmlEscape(operatorFishLabel(event))} · ${htmlEscape(gradeFor(event))} · Final support ${htmlEscape(scoreText(weightedFinalSupport(event)))}</h3><h4>A. Grading Evidence</h4>${table(["Evidence", "Value"], resultEvidenceRows(event, gradeFor(event)))}${table(["Class", "Original weighted support", "Final combined support"], scores)}${detections.length ? table(["Model 2 label", "Region", "Class", "Confidence (0–1)", "Original bbox (px)"], detections) : "<p>Model 2 detections: Not Detected</p>"}<h4>B. Body Width and Geometric Analysis</h4>${table(["Measurement", "Value"], bodyWidthRows(event))}<h4>C. Image Features and Measurements</h4>${measurements}${table(["Texture evidence", "Value"], [["Status", texture.status || "unavailable"], ["Unavailable reason", texture.missing_value_reason || (texture.status === "measured" ? "" : "Texture analysis was not recorded")], ["Recorded texture evidence", JSON.stringify(texture)]])}<h4>D. Final Grading Explanation</h4>${table(["Decision stage", "Result"], finalExplanationRows(event))}<h4>E. Structural Damage Evidence</h4>${table(["Damage evidence", "Value"], damageRows)}<h4>F. Processing and Hardware</h4><p>Fish-observation timings and shared frame costs have separate scopes. Grading can enclose color and texture work; do not sum nested stages or repeated frame totals. GPU memory is a recorded process observation, not this fish's allocation. CUDA model inference does not imply GPU GrabCut.</p>${jsonTable({fish_observation_performance: analysis.performance || {}, shared_frame_performance: analysis.frame_performance || {}, fish_mask: analysis.fish_mask || {}, mask_context_snapshot: analysis.mask_context || {}})}<h4>Model, source and threshold configuration</h4>${jsonTable({session_id: event.session_id || null, timestamp: recordedResultTimestamp(event, metadata) || null, inspection_source: analysis.inspection_source || {}, traceability: analysis.traceability || {}, grading_config: gradingConfig, width_threshold_configuration: analysis.body_width?.threshold_configuration || {}})}</article>`;
    const segmentation = analysis.segmentation || {};
    const segmentationHtml = segmentation.backend === "mobilesam_experimental" || segmentation.experimental === true
      ? `<h4>G. Experimental Fish Mask</h4><p>Mask support has no independent grade weight. Its measured pixels can support the recorded grading policy after ownership checks. A high model score is not proof of fish identity.</p>${jsonTable({backend: segmentation.backend || null, state: segmentation.status || null, ownership_checks: segmentation.ownership_status || null, validation: "Not independently validated (experimental)", reliability_reasons: segmentation.reasons || [], checkpoint_sha256: segmentation.checkpoint_sha256 || null, frame_id: segmentation.mask_overlay?.frame_id ?? segmentation.frame_id ?? null, timings: segmentation.timings || {}, shadow_association_not_applied: segmentation.shadow_association || {}})}` : "";
    const activeEvidence = analysis.inspection_evidence;
    const fusionHtml = activeEvidence?.utilization ? `<h4>H. Recorded measurement and grading evidence</h4><p>${htmlEscape(activeEvidence.geometry?.label || "Measurements unavailable")}. Mode: ${htmlEscape(activeEvidence.grading_mode)}.</p>${jsonTable(activeEvidence.geometry?.values || {})}${table(["Feature", "Calculated", "Partial", "Eligible", "Applied", "Policy weight", "Applied weight", "Contributions", "Reason"], Object.entries(activeEvidence.utilization).map(([name,u]) => [name,u.calculated,u.partial,u.eligible,u.applied,u.policy_weight,u.effective_weight,JSON.stringify(u.actual_weighted_contribution),u.reason]))}` : typeof decisionFusionEvidence === "function" && decisionFusionEvidence(event) ? `<h4>H. Intelligent grading comparison</h4>${table(["Feature", "Assessment", "Reliability", "Configured weight", "Effective weight", "Contribution", "Eligibility reasons"], decisionFusionFeatureRows(event))}<p>Configured weights are budgets. Effective weights reflect eligible features and their reliability; unavailable weights are redistributed proportionally across eligible inputs. With no eligible features, Model 2 receives all effective weight. Evidence Agreement measures consistency, not correctness.</p>` : "";
    const anatomyHtml = typeof anatomicalVerificationRows === "function" ? `<h4>Head / Body anatomical verification</h4>${table(["Anatomical evidence", "Recorded result"], anatomicalVerificationRows(event))}` : "";
    const nativeFeatures = globalThis.TambanFeatureMonitor?.exportRows(event) || [];
    const nativeFeatureHtml = nativeFeatures.length
      ? `<h4>Feature Measurements and Grading Contributions</h4><p>Values, weights and contributions come from the recorded evidence. Surface candidates are not confirmed cracks.</p>${nativeFeatures.map(feature => `<h4>${htmlEscape(feature.label)}</h4>${table(["Feature measurement / evidence", "Recorded value"], Object.entries(feature.fields))}`).join("")}`
      : "";
    const provisional = globalThis.TambanProvisional?.read(event,aiFinalGrade(event));
    const holdHtml = provisional ? table(["Final AI verdict","Ungraded"],globalThis.TambanProvisional.rows(provisional)) : "";
    return article.replace("</article>", `${holdHtml}${anatomyHtml}${segmentationHtml}${fusionHtml}${nativeFeatureHtml}</article>`);
  }).join("")}</section>`).join("");
  const dates = rows.map((event) => recordedResultTimestamp(event, metadata)).filter(Boolean).sort();
  const dateRange = dates.length ? dates[0] === dates.at(-1) ? dates[0] : `${dates[0]} to ${dates.at(-1)}` : metadata.analyzed_at || "Not recorded";
  const countingNote = metadata.counting?.scope === "sampled_video_detections" ? String(metadata.counting.note || "Estimated unique fish from analyzed frames.") : "";
  return `<!doctype html><html><head><meta charset="UTF-8"><title>Tamban Fish Inspection Report</title><style>@page{size:A4;margin:16mm 14mm;@bottom-right{content:"Page " counter(page) " of " counter(pages);font:9px Arial}}body{font:10px/1.45 Arial,sans-serif;color:#172b29;margin:0}h1{font-size:22px;color:#0e5a78;margin:0 0 8px}h2{font-size:16px;border-bottom:2px solid #137c9e;padding-bottom:5px;break-after:avoid}h3{font-size:13px;background:#edf8f4;padding:8px;break-after:avoid}h4{font-size:11px;margin:12px 0 5px;break-after:avoid}p{margin:5px 0}article+article{break-before:page}table{border-collapse:collapse;width:100%;table-layout:fixed;margin:5px 0 12px}thead{display:table-header-group}tr{break-inside:avoid}th,td{border:1px solid #d4dcd5;padding:5px;text-align:left;vertical-align:top;overflow-wrap:anywhere;white-space:pre-wrap}th{background:#f1f7f5}header{border-bottom:1px solid #d4dcd5;padding-bottom:12px}footer{font-size:9px;color:#68756d;margin-top:12px}@media screen{body{max-width:900px;padding:24px;margin:auto}}</style></head><body><header><img src="${globalThis.location?.origin || ""}/assets/tamban-light.svg" width="48" alt="Tamban"><h1>Tamban Fish Inspection Report</h1><p>Inspection source: ${htmlEscape(metadata.source_name || resultsSource)}</p><p>Inspection dates: ${htmlEscape(dateRange)}</p><p>Export filter: ${htmlEscape(filter)} · Unique fish: ${rows.length} · Generated: ${htmlEscape(new Date().toLocaleString())}</p>${countingNote ? `<p>${htmlEscape(countingNote)}</p>` : ""}</header><h2>Class distribution</h2>${table(["Final classification", "Unique fish"], distribution)}<h2>Grading methodology</h2><p>Model 1 locates each fish. Model 2 combines independently graded Body / Head / Tail evidence. Each fish records its original part weights, effective weights and acceptance safeguards; historical records retain their original policy. Validated Class C geometric support is bounded and applied once after weighted classification. Silhouette measurements report rotation-aware pixel length and associated Body width when geometry passes reliability checks. Bounding-box width remains a separate diagnostic proxy. Visible measurements remain displayable when partial or excluded. Size grading requires a matching measurement protocol and reference; physical size requires camera calibration. The recorded evidence table identifies actual applied contributions. Detection confidence, part confidence, weighted support and 0–10 geometric points are separate quantities.</p>${cards}<footer>Rectangular ROI colour measurements are diagnostics and may include background. Physical dimensions require an applied, validated calibration matching the source and frame. Anatomical measurement validation is separate from pixel geometry reliability. Original AI verdicts remain separate from operator reviews.</footer></body></html>`;
}
async function exportResultsPdf() {
  const report = window.open("", "_blank"); if (!report) return;
  if (!selectedResultEvents().every(hasCompleteInspectionAnalysis) && !await ensureNormalizedResultsForExport()) { report.close(); return; }
  report.document.write(resultReportHtml()); report.document.close(); report.focus(); setTimeout(() => report.print(), 250);
}

function manualChoiceForDisplay(value) { return String(value || "").replace(/^Class\s+/i, ""); }
function appendManualReviewPanel(container, event) {
  const currentManual = manualGrade(event); if (!event.session_id && !needsReview(event) && !currentManual) return;
  const panel = document.createElement("section"); panel.className = "manual-review-panel";
  const heading = document.createElement("h3"); heading.textContent = "Manual review"; const original = document.createElement("p");
  original.textContent = `Session: ${event.session_id || "current session"}. Original AI verdict: ${aiFinalGrade(event)}. Weighted final support: ${scoreText(weightedFinalSupport(event))}. This evidence is retained when a manual grade is recorded.`;
  const controls = document.createElement("div"); controls.className = "manual-review-controls"; const label = document.createElement("label"); label.textContent = "Manual final grade";
  const select = document.createElement("select"); select.setAttribute("aria-label", "Manual final grade"); const empty = document.createElement("option"); empty.value = ""; empty.textContent = "Select an operator grade"; select.append(empty);
  MANUAL_GRADE_CHOICES.forEach((grade) => { const option = document.createElement("option"); option.value = grade; option.textContent = grade === "Rejected" ? "Rejected" : `Class ${grade}`; option.selected = manualChoiceForDisplay(currentManual) === grade; select.append(option); });
  label.append(select); const save = document.createElement("button"); save.type = "button"; save.className = "button primary"; save.textContent = currentManual ? "Update manual grade" : "Record manual grade"; save.disabled = !select.value;
  const message = document.createElement("p"); message.className = "manual-review-message"; if (currentManual) message.textContent = `Manual final grade currently recorded as ${currentManual}.`;
  select.addEventListener("change", () => { save.disabled = !select.value; message.textContent = ""; message.classList.remove("error"); });
  const reviewerLabel = document.createElement("label"); reviewerLabel.textContent = "Reviewer (optional)"; const reviewer = document.createElement("input"); reviewer.type = "text"; reviewer.maxLength = 120; reviewer.value = event.reviewer || ""; reviewerLabel.append(reviewer);
  save.addEventListener("click", () => submitManualReview(event, select.value, save, message, reviewer.value)); controls.append(label, reviewerLabel, save);
  if (currentManual) { const clear = document.createElement("button"); clear.type = "button"; clear.className = "button quiet"; clear.textContent = "Clear manual grade"; clear.addEventListener("click", () => { if (confirm("Clear this human grade? Its audit history will remain.")) submitManualReview(event, null, clear, message, reviewer.value); }); controls.append(clear); }
  panel.append(heading, original, controls, message); container.append(panel);
}
async function submitManualReview(event, selectedGrade, button, message, reviewer = "") {
  if ((selectedGrade !== null && !selectedGrade) || event?.track_id == null) return;
  button.disabled = true; message.classList.remove("error"); message.textContent = "Saving manual final grade...";
  try {
    const request = { manual_grade: selectedGrade, reviewer: reviewer.trim() || null }; if (event.session_id) request.session_id = event.session_id;
    const response = await fetch(`/api/reviews/${encodeURIComponent(String(event.track_id))}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(request) });
    const payload = await response.json().catch(() => ({})); if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
    const updated = payload.item && typeof payload.item === "object" ? payload.item : null;
    message.textContent = selectedGrade === null ? "Manual grade cleared. The original AI verdict is unchanged." : "Manual final grade saved. The original AI verdict is unchanged.";
    if (updated) openHistoryAnalysis({...updated,operator_note:event.operator_note}); await getStatus();
    if (selectedView === "history") await loadHistory();
    else if (selectedView === "review") await loadReviewQueue();
  } catch (error) { message.classList.add("error"); message.textContent = window.Station?.errorText(error) || "Manual review could not be saved."; button.disabled = false; }
}
function openHistoryAnalysis(event) {
  if (event?._summaryOnly) return window.Station.openSavedFish(event);
  let dialog = $("history-analysis-dialog");
  if (!dialog) { dialog = document.createElement("dialog"); dialog.id = "history-analysis-dialog"; dialog.className = "history-analysis-dialog"; document.body.append(dialog); }
  dialog.replaceChildren(); const close = document.createElement("button"); close.className = "icon-button"; close.type = "button"; close.textContent = "x"; close.setAttribute("aria-label", "Close analysis"); close.addEventListener("click", () => dialog.close());
  const title = document.createElement("h2"); title.textContent = `${operatorFishLabel(event)} full analysis`; const content = document.createElement("div"); appendResultCard(content, {...event, _inspection_source: "history"}); content.querySelector("details")?.setAttribute("open", ""); appendManualReviewPanel(content, event); dialog.append(close, title, content);
  title.id = "history-analysis-title";
  window.Station?.evidence(dialog,event,title);
  dialog.setAttribute("aria-labelledby", title.id);
  if (typeof dialog.showModal === "function") dialog.showModal(); else dialog.setAttribute("open", "");
}

function activeModelId(stage, data = latestStatus) {
  const role = stage === "model1" ? "detector" : "quality";
  return data?.['active_' + stage + '_id'] || data?.model_info?.[role]?.model_id || modelSelectors[stage].activeId || "";
}

function modelCanSelect(model) {
  return model?.availability === "available" && (model.selectable ??
    (model.role === "model1_fish_detector" ? model.compatible_workflows?.includes("model1_whole_fish_detection") : model.is_compatible_grading));
}

function setModelSelectorStatus(selector, message, isError = false) {
  selector.statusIds.forEach((id) => {
    const status = $(id);
    if (status.textContent !== message) status.textContent = message;
    status.classList.toggle("error", isError);
    const details = status.closest("details.model-selection-details");
    if (isError && details) details.open = true;
  });
}

function renderModelSelectorOptions(stage, activeId) {
  const selector = modelSelectors[stage];
  selector.ids.forEach((id) => {
    const select = $(id);
    select.replaceChildren();
    if (!selector.models.some((model) => model.id === activeId)) {
      const option = new Option(selector.models.length ? "Choose a registered checkpoint" : "No registered checkpoints", "");
      option.disabled = true;
      select.append(option);
    }
    for (const [generation, label] of [["latest", "Latest"], ["legacy", "Legacy"]]) {
      const group = document.createElement("optgroup");
      group.label = label;
      for (const model of selector.models.filter((item) => item.generation === generation)) {
        const display = model.display_name || model.name || model.id;
        const suffix = [model.is_default_model1 || model.is_default_model2 ? "default" : "", modelCanSelect(model) ? "" : "unavailable"].filter(Boolean);
        const option = new Option(suffix.length ? display + " (" + suffix.join(", ") + ")" : display, model.id);
        option.disabled = !modelCanSelect(model);
        option.title = model.selection_error || model.incompatibility_reason || model.architecture || display;
        group.append(option);
      }
      if (group.childElementCount) select.append(group);
    }
    select.value = [...select.options].some((option) => option.value === activeId) ? activeId : "";
  });
}

function syncModelSelector(data = latestStatus) {
  const inspectionActive = Boolean(data?.policy_settings_locked) || ["starting", "running", "stopping"].includes(data?.inspection_status);
  for (const [stage, selector] of Object.entries(modelSelectors)) {
    if (!selector.models.length) continue;
    const activeId = activeModelId(stage, data);
    const active = selector.models.find((model) => model.id === activeId);
    const lockNote = selector.enabled === false ? "The server configuration controls this model." :
      inspectionActive ? "Stop inspection before changing models." : "";
    for (const id of selector.ids) {
      const select = $(id);
      if (!modelSelectorChanging) select.value = [...select.options].some((option) => option.value === activeId) ? activeId : "";
      select.disabled = modelSelectorLoading || modelSelectorChanging || Boolean(lockNote) || !selector.models.some(modelCanSelect);
      select.title = lockNote || select.selectedOptions[0]?.title || "";
    }
    if (modelSelectorChanging) continue;
    if (selector.notice) {
      setModelSelectorStatus(selector, selector.notice, true);
      continue;
    }
    const name = active?.display_name || data?.['active_' + stage + '_name'];
    const unavailable = selector.models.filter((model) => !modelCanSelect(model)).map((model) =>
      (model.display_name || model.id) + ": " + (model.selection_error || model.incompatibility_reason || "checkpoint unavailable"));
    setModelSelectorStatus(selector, [name ? name + " is selected." : "", lockNote, ...unavailable].filter(Boolean).join(" "));
  }
}

async function loadModelSelector() {
  if (modelSelectorLoading || Object.values(modelSelectors).some((selector) => selector.models.length)) return;
  modelSelectorLoading = true;
  try {
    const response = await fetch("/api/models", { cache: "no-store" });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || "HTTP " + response.status);
    const models = Array.isArray(payload.models) ? payload.models : [];
    for (const [stage, selector] of Object.entries(modelSelectors)) {
      const defaultId = payload['default_' + stage + '_id'];
      selector.activeId = payload['active_' + stage + '_id'];
      selector.enabled = payload[stage + '_selection_enabled'];
      selector.models = models.filter((model) => model.role === selector.role).map((model) => ({
        ...model,
        generation: model.generation ?? (model.id === defaultId || (stage === "model2" && model.model_version === "V3") ? "latest" : "legacy"),
      }));
      renderModelSelectorOptions(stage, selector.activeId);
      if (!selector.models.length) setModelSelectorStatus(selector, "No registered " + selector.label + " checkpoints.");
    }
  } catch (error) {
    for (const [stage, selector] of Object.entries(modelSelectors)) {
      selector.models = [];
      renderModelSelectorOptions(stage, "");
      setModelSelectorStatus(selector, "Model list unavailable: " + error.message, true);
    }
  } finally {
    modelSelectorLoading = false;
    syncModelSelector();
  }
}

async function selectRegisteredModel(stage, selectedId) {
  if (modelSelectorChanging) return;
  const selector = modelSelectors[stage];
  const selected = selector.models.find((model) => model.id === selectedId);
  if (!modelCanSelect(selected) || selectedId === activeModelId(stage)) {
    syncModelSelector();
    return;
  }
  selector.notice = "";
  modelSelectorChanging = true;
  statusController?.abort();
  syncModelSelector();
  setModelSelectorStatus(selector, "Loading " + (selected.display_name || selectedId) + ".");
  try {
    const response = await fetch("/api/models/select", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model_id: selectedId }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || "HTTP " + response.status);
    selector.activeId = payload['active_' + stage + '_id'] || selectedId;
    render(payload);
  } catch (error) {
    selector.notice = "Model was not changed: " + error.message;
  } finally {
    modelSelectorChanging = false;
    syncModelSelector();
  }
}

function renderModel(data) {
  const preview = data.runtime_mode === "part_preview";
  const intro = $("view-model").querySelector(".view-intro");
  intro.querySelector("h2").textContent = preview ? "Research part model" : "Inference pipeline";
  intro.querySelector("p:last-child").textContent = preview
    ? "The preview model shows raw part evidence. Whole-fish tracking, counting, and final grading are disabled."
    : "Model 1 locates and tracks fish. Model 2 supplies head, body, and tail evidence for grading.";
  elements.detectorModelName.closest(".model-card").querySelector(".eyebrow").textContent = preview ? "Research · Part model" : "Model 1 · Fish detection";
  const detector = data.model_info?.detector || {};
  const segmenter = data.model_info?.quality || {};
  const diagnostic = segmenter.diagnostics || {};
  const configuredQuality = modelSelectors.model2.models.find((model) => model.id === activeModelId("model2", data));
  const configuredDetector = modelSelectors.model1.models.find((model) => model.id === activeModelId("model1", data));
  elements.detectorModelName.textContent = detector.name || "Fish detector";
  elements.detectorModelStatus.textContent = detector.status === "ready" ? "Ready · Loaded" : titleCase(detector.status);
  elements.detectorModelStatus.dataset.state = stateClass(detector.status);
  elements.detectorCheckpoint.textContent = detector.checkpoint || "Unresolved";
  elements.detectorDevice.textContent = detector.device || "—";
  elements.detectorThreshold.textContent = detector.confidence_threshold == null ? "Not recorded" : formatPercent(Number(detector.confidence_threshold) * 100);
  $("detector-warning").classList.toggle("hidden", !data.message || detector.status === "ready");
  setText("detector-warning-text", data.message || "");
  setText("detector-version", configuredDetector?.model_version || "Not recorded");
  setText("detector-inference", detector.diagnostics?.last_inference_ms == null ? "Not recorded" : `${detector.diagnostics.last_inference_ms} ms`);
  syncModelSelector(data);
  elements.segmenterModelName.textContent = segmenter.model_name || data.active_model2_name || segmenter.name || "Quality model";
  elements.segmenterModelStatus.textContent = segmenter.is_loaded === true || (segmenter.is_loaded == null && segmenter.status === "ready")
    ? "Ready · Loaded" : `Selected · ${titleCase(segmenter.status)}`;
  elements.segmenterModelStatus.dataset.state = stateClass(segmenter.status);
  elements.segmenterCheckpoint.textContent = diagnostic.checkpoint_name || configuredQuality?.path?.split(/[\\/]/).at(-1) || "Unresolved";
  elements.segmenterDevice.textContent = segmenter.device || "—";
  elements.segmenterInference.textContent = diagnostic.last_inference_ms == null ? "Not recorded" : `${diagnostic.last_inference_ms} ms`;
  setText("segmenter-version", configuredQuality?.model_version || "Not recorded");
  setText("segmenter-architecture", configuredQuality?.architecture || diagnostic.adapter_type || "Not recorded");
  const grading = data.grading_rules || diagnostic.grading_config || {};
  const sam = segmentationRuntime?.mobilesam;
  const cuda = data.device_report?.pytorch_cuda_available ?? detector.diagnostics?.compute?.cuda_available;
  const compute = [detector.diagnostics?.compute, diagnostic.compute].filter(Boolean);
  const fusionEnabled = grading.decision_fusion?.enabled;
  const rows = [
    ["MobileSAM", sam?.loaded ? "Loaded · Mask support" : sam?.checkpoint_available ? "Checkpoint available · On demand" : sam ? "Checkpoint unavailable" : "Status unavailable"],
    ["Decision fusion", fusionEnabled === true ? "Configured" : fusionEnabled === false ? "Off" : "Status unavailable"],
    ["Grading mode", grading.grading_mode ? titleCase(grading.grading_mode) : "Not recorded"],
    ["CUDA", cuda == null ? "Status unavailable" : cuda ? "Available" : "Unavailable"],
    ["CPU fallback", compute.some((item) => item.backend === "cpu" && item.fallback_reason) ? "In use" : compute.length ? "Not reported" : "Status unavailable"],
  ];
  const key = JSON.stringify(rows);
  if (key !== modelSupportKey) {
    modelSupportKey = key;
    $("model-support-list").replaceChildren(...rows.map(([label, value]) => diagnosticsRow(label, value)));
  }
}

async function loadModelSupportingStatus() {
  try {
    const response = await fetch("/api/segmentation/status", {cache: "no-store"});
    segmentationRuntime = response.ok ? await response.json() : null;
  } catch { segmentationRuntime = null; }
  if (selectedView === "model" && latestStatus) renderModel(latestStatus);
}

function diagnosticsRow(label, value) {
  const row = document.createElement("div"); const term = document.createElement("dt"); const detail = document.createElement("dd");
  term.textContent = label; detail.textContent = value == null || value === "" ? "—" : String(value); row.append(term, detail); return row;
}
function renderRuntimeDiagnostics(data) {
  const diagnostics = data.runtime_diagnostics || {}; const performance = diagnostics.performance || {}; const timings = performance.timings || {}; const queue = diagnostics.frame_queue || {}; const persistenceQueue = diagnostics.event_persistence_queue || {};
  const measured = (value) => value == null || value === "" ? "Not measured" : String(value);
  const rate = (value) => value == null ? "Not measured" : `${Number(value).toFixed(1)} FPS`;
  const timing = (name) => {
    const sample = timings[name];
    return sample?.p50 == null ? "Not measured" : `${sample.p50} / ${sample.p95} ms (${sample.count} samples)`;
  };
  const enabled = Boolean(diagnostics.enabled); elements.debugRuntimeEnabled.checked = enabled; elements.debugPause.disabled = !enabled; elements.debugPause.textContent = diagnostics.paused ? "Resume inspection" : "Pause on current frame";
  elements.runtimeDiagnosticsNote.textContent = enabled
    ? "Debug mode is bounded and research-only. Raw candidates and saved crops do not change production predictions, grading, or history."
    : performance.recording_enabled === false
      ? "Runtime sample recording is disabled for an overhead experiment. Debug capture is off."
      : "Clean runtime counters remain active. Debug capture changes candidate collection and saves research artifacts; leave it off for baseline measurements.";
  elements.runtimeDiagnosticsValues.replaceChildren(
    diagnosticsRow("Camera", measured(data.camera_status)),
    diagnosticsRow("Model 1 / device", `${measured(data.model_info?.detector?.name)} / ${measured(data.model_info?.detector?.device)}`),
    diagnosticsRow("Model 2 / device", `${measured(data.model_info?.quality?.name)} / ${measured(data.model_info?.quality?.device)}`),
    diagnosticsRow("CUDA / FP16", data.device_report ? `${data.device_report.pytorch_cuda_available ? "available" : "CPU fallback: PyTorch reports no CUDA device"} / ${data.device_report.model1_compute?.fp16_enabled || data.device_report.model2_compute?.fp16_enabled ? "enabled" : "off"}` : "Unavailable: hardware probe was not recorded"),
    diagnosticsRow("Compute fallback explanation", [data.device_report?.model1_compute?.fallback_reason, data.device_report?.model2_compute?.fallback_reason].filter(Boolean).join("; ") || (data.device_report ? "No fallback reason recorded" : "Hardware report unavailable")),
    diagnosticsRow("Capture FPS", rate(performance.calls_per_second?.camera_capture)),
    diagnosticsRow("AI processing FPS", rate(performance.processing_fps ?? performance.calls_per_second?.processed_frame)),
    diagnosticsRow("This browser's MJPEG image-load FPS", browserPreviewImageLoadText()),
    diagnosticsRow("Capture-to-display latency", "Not measured"),
    diagnosticsRow("Dropped stale frames", measured(queue.dropped_frames)), diagnosticsRow("Queue depth / capacity", `${measured(queue.depth)} / ${measured(queue.capacity)}`),
    diagnosticsRow("Capture p50 / p95", timing("camera_capture")),
    diagnosticsRow("Frame age at processing p50 / p95", timing("capture_to_process")),
    diagnosticsRow("Capture-to-server-publish p50 / p95", timing("capture_to_publish")),
    diagnosticsRow("Model 1 host time p50 / p95", timing("model1_inference")),
    diagnosticsRow("Model 2 host time p50 / p95", timing("model2_inference")),
    diagnosticsRow("ROI extraction p50 / p95", timing("roi_extraction")),
    diagnosticsRow("Association p50 / p95", timing("association")),
    diagnosticsRow("Part assignment p50 / p95", timing("part_assignment")),
    diagnosticsRow("Visual evidence preparation p50 / p95", timing("hsv")),
    diagnosticsRow("Grading p50 / p95", timing("grading_engine")),
    diagnosticsRow("Event tracking p50 / p95", timing("event_tracking")),
    diagnosticsRow("First detection to virtual decision p50 / p95", timing("first_detection_to_decision")),
    diagnosticsRow("Event persistence worker p50 / p95", timing("event_persistence")),
    diagnosticsRow("Event write queue (pending / capacity)", `${measured(persistenceQueue.pending)} / ${measured(persistenceQueue.capacity)}`),
    diagnosticsRow("Event queue accepted / completed", `${measured(persistenceQueue.accepted)} / ${measured(persistenceQueue.completed)}`),
    diagnosticsRow("Event queue backpressure", `${measured(persistenceQueue.backpressure_waits)} waits / ${measured(persistenceQueue.backpressure_wait_ms)} ms total`),
    diagnosticsRow("Event queue health", persistenceQueue.failed ? `Failure: ${persistenceQueue.failure?.message || "unknown error"}` : !persistenceQueue.accepting ? "Stopping" : persistenceQueue.worker_alive ? "Ready" : "Stopped"),
    diagnosticsRow("Overlay rendering p50 / p95", timing("overlay_rendering")),
    diagnosticsRow("Total processing p50 / p95", timing("total_processing")),
    diagnosticsRow("Model 2 calls / active fish / mode", `${measured(performance.counters?.model2)} / ${measured(diagnostics.active_tracks)} / ${measured(diagnostics.quality_inference_mode)}`),
    diagnosticsRow("Timing scope", "Host durations; GPU work may be asynchronous. Some stages overlap."),
    diagnosticsRow("JPEG p50 / p95", timing("jpeg_encoding")),
    diagnosticsRow("MJPEG dispatch samples / s", rate(performance.calls_per_second?.mjpeg_dispatch)),
    diagnosticsRow("MJPEG generator pacing p50 / p95", timing("mjpeg_dispatch")),
    diagnosticsRow("Frontend DOM render p50 / p95", timing("frontend_render")),
    diagnosticsRow("Telemetry recording overhead", "Not measured"),
    diagnosticsRow("Model 2 raw / associated / rejected / unassigned", enabled ? `${measured(diagnostics.model2_raw_candidates)} / ${measured(diagnostics.model2_associated_parts)} / ${measured(diagnostics.model2_rejected_candidates)} / ${measured(diagnostics.model2_unassigned_candidates)}` : "Not measured (debug capture off)"),
  );
  elements.hardNegativeList.replaceChildren(); const records = Array.isArray(diagnostics.hard_negative_records) ? diagnostics.hard_negative_records : [];
  if (!records.length) { elements.hardNegativeList.textContent = enabled ? "No bounded candidates saved yet." : "Enable diagnostics to create bounded research-only candidates."; return; }
  records.slice(-8).reverse().forEach((record) => {
    const row = document.createElement("div"); row.className = "verdict-summary-row";
    const text = document.createElement("span"); text.textContent = `Frame ${record.frame_number} · Track ${record.track_id} · detector ${formatPercent(Number(record.confidence) * 100)} · Model 2 compatible: ${record.model2_compatible_part_evidence ? "yes" : "no"}`;
    row.append(text);
    if (record.operator_label === "NOT_FISH") row.append(Object.assign(document.createElement("strong"), { textContent: "NOT_FISH" }));
    else { const mark = document.createElement("button"); mark.className = "text-button"; mark.type = "button"; mark.textContent = "Mark NOT_FISH"; mark.addEventListener("click", () => markHardNegative(record.capture_id)); row.append(mark); }
    elements.hardNegativeList.append(row);
  });
}
async function postRuntimeDiagnostics(payload) {
  try { const response = await fetch("/api/debug/runtime", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }); const data = await response.json(); if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`); render(data); }
  catch (error) { elements.alert.classList.remove("hidden"); elements.alertTitle.textContent = "Runtime diagnostics unavailable"; elements.alertCopy.textContent = "The debug action was not applied."; elements.alertDetails.textContent = error instanceof Error ? error.message : "Unknown error."; }
}
async function markHardNegative(captureId) {
  if (!captureId) return;
  try { const response = await fetch(`/api/debug/hard-negatives/${encodeURIComponent(String(captureId))}/not-fish`, { method: "POST" }); const data = await response.json(); if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`); await getStatus(); }
  catch (error) { elements.alert.classList.remove("hidden"); elements.alertTitle.textContent = "NOT_FISH label not saved"; elements.alertCopy.textContent = "The production prediction was not changed."; elements.alertDetails.textContent = error instanceof Error ? error.message : "Unknown error."; }
}

function renderGradingSettings(data) {
  let section = $("grading-settings-section");
  if (!section) {
    section = document.createElement("section");
    section.id = "grading-settings-section";
    section.className = "settings-section";
    section.innerHTML = "<h3>Grading policy</h3><p class=\"muted\">Read-only policy snapshot. Weighted support is not a calibrated probability.</p><dl class=\"settings-list\"><div><dt>Mode</dt><dd id=\"settings-grading-mode\">—</dd></div><div><dt>Part evidence threshold</dt><dd id=\"settings-part-evidence-threshold\">—</dd></div><div><dt>Final verdict threshold</dt><dd id=\"settings-final-verdict-threshold\">—</dd></div><div><dt>Minimum grade margin</dt><dd id=\"settings-grade-margin\">—</dd></div><div><dt>Required coverage</dt><dd id=\"settings-coverage\">—</dd></div><div><dt>Original weights</dt><dd id=\"settings-part-weights\">—</dd></div></dl>";
    ($("inspection-group") || elements.settingsDrawer).append(section);
  }
  const rules = data.grading_rules && typeof data.grading_rules === "object" ? data.grading_rules : {};
  const text = (id, value) => { const target = $(id); if (target) target.textContent = value; };
  const fraction = (value) => Number.isFinite(Number(value)) ? formatPercent(Number(value) * 100) : "—";
  const weights = rules.part_weights && typeof rules.part_weights === "object" ? rules.part_weights : {};
  text("settings-grading-mode", rules.grading_mode || "No production policy");
  text("settings-part-evidence-threshold", fraction(rules.minimum_part_confidence));
  text("settings-final-verdict-threshold", fraction(rules.final_verdict_threshold));
  text("settings-grade-margin", fraction(rules.minimum_grade_margin));
  text("settings-coverage", fraction(rules.minimum_original_weight_coverage));
  text("settings-part-weights", `Body ${fraction(weights.Body)} / Head ${fraction(weights.Head)} / Tail ${fraction(weights.Tail)}`);
}

function syncSettings(data) {
  const threshold = Math.round(Number(data.detection_confidence_threshold || 0) * 100);
  elements.slider.value = String(threshold); elements.settingsThreshold.textContent = `${threshold}%`;
  const qualityThreshold = Math.round(Number(data.quality_confidence_threshold || 0) * 100);
  elements.qualitySlider.value = String(qualityThreshold); elements.settingsQualityThreshold.textContent = `${qualityThreshold}%`;
  const qualityRuntime = data.model_info?.quality || {};
  elements.settingsQualityMode.textContent = qualityRuntime.quality_inference_mode || qualityRuntime.diagnostics?.quality_inference_mode || "—";
  const interval = Number(qualityRuntime.quality_interval);
  elements.settingsQualityInterval.textContent = Number.isFinite(interval) && interval > 0 ? `Every ${interval} processed frame${interval === 1 ? "" : "s"}` : "—";
  const padding = Number(qualityRuntime.roi_padding ?? qualityRuntime.diagnostics?.roi_padding);
  elements.settingsQualityRoiPadding.textContent = Number.isFinite(padding) ? `${padding} px` : "—";
  const policyLocked = Boolean(data.policy_settings_locked ?? ["starting", "running", "stopping"].includes(data.inspection_status));
  [elements.slider, elements.confidenceMinus, elements.confidencePlus, elements.resetConfidence, elements.qualitySlider, elements.qualityConfidenceMinus, elements.qualityConfidencePlus, elements.resetQualityConfidence]
    .forEach((control) => { if (control) { control.disabled = policyLocked; control.title = policyLocked ? "Stop inspection before changing this policy setting." : ""; } });
  const display = data.display_settings || {};
  Object.entries(overlayControls).forEach(([name, controls]) => controls.forEach((control) => { if (control) control.checked = Boolean(display[name]); }));
  if (elements.liveDisplayMasks) elements.liveDisplayMasks.checked = display.fish_masks === true;
  if (elements.liveDisplayBoxes) elements.liveDisplayBoxes.checked = display.fish_masks !== true;
  renderGradingSettings(data);
  const support = data.supporting_features || data.grading_rules?.supporting_features;
  const featureSettings = $("supporting-feature-settings");
  featureSettings.classList.toggle("hidden", !support?.mode);
  if (support?.mode) {
    const mode = $("feature-fusion-mode");
    const budget = $("feature-weight-profile");
    budget.value = support.weight_profile || "70_30";
    budget.disabled = policyLocked || !support.available_profiles;
    const profile = $("feature-measurement-profile");
    mode.value = support.mode;
    profile.value = support.measurement_profile;
    mode.disabled = policyLocked;
    profile.disabled = policyLocked || !support.measurement_profile;
    const approved = support.scoring_families || Object.entries(support.calibration_approved || {}).filter(([, value]) => value).map(([name]) => name);
    $("feature-mode-status").textContent = support.weight_profile === "100_0"
      ? "Model 2 alone supplies grade scores. Physical rejection and anatomical checks remain active."
      : support.mode === "assisted"
      ? "Owned measurements adjust the score. A low-support verdict requires agreement with Model 2. Provisional contributions are labeled."
      : support.mode === "experimental"
      ? "Experimental scoring is active. Review the recorded evidence and applied weights for each fish."
      : support.mode === "validated" ? (approved.length ? `Validated components: ${approved.join(", ")}`
        : "No supporting calibration passed the selected policy gates. Each verdict includes the decision path used.") : "";
    if (support.live && support.weight_profile !== "100_0") {
      const live = support.live;
      const matches = live.source_matched_calibrations || [];
      const lines = [`Live inspection uses ${live.source_id} with the ${live.measurement_profile} profile.`];
      if (live.segmentation_backend !== "mobilesam_experimental") {
        lines.push("MobileSAM is off. Native mask features may be unavailable.");
      }
      lines.push(matches.length
        ? `Camera-matched calibration candidates include ${matches.join(", ")}. Each measurement must pass eligibility checks.`
        : "No approved calibration matches this camera.");
      if (["assisted", "experimental"].includes(support.mode) && approved.length) {
        lines.push(`Live and Analyze Media can use provisional ${approved.join(", ")} evidence.`);
        if (Number.isFinite(support.crack_class_b_width_fraction)) {
          lines.push(`One credible crack spanning at least ${scoreText(support.crack_class_b_width_fraction)} of measured width limits Class A to Class B.`);
        }
      }
      $("feature-mode-status").textContent += " " + lines.join(" ");
    }
  }
}

function render(data) {
  // A view change may redisplay the last snapshot. Only a server response
  // can restore connection state after a failed heartbeat.
  if (heartbeatFailures && data === latestStatus) return;
  const incoming = data.durable_session?.session_id;
  const previous = latestStatus?.durable_session?.session_id;
  if (incoming && retiredSessions.has(incoming)) return;
  if (incoming !== previous && previous) {
    retiredSessions.add(previous);
    if (retiredSessions.size > 32) retiredSessions.delete(retiredSessions.values().next().value);
    analyticsController?.abort(); analyticsSnapshotKey = null; loadedResultsRevision = null;
    streamRetryAt = 0; cameraRenderKey = null; detachStream();
    if (activePanel === elements.exportModal) void loadExportSessions();
  }
  const renderStarted = performance.now(); latestStatus = data; defaultConfidence = Number(data.default_confidence_threshold ?? defaultConfidence); defaultQualityConfidence = Number(data.default_quality_confidence_threshold ?? defaultQualityConfidence);
  const alertKey = JSON.stringify([data.model_status, data.segmenter_status, data.inspection_status, data.runtime_mode, data.message, data.segmenter_message, data.upload_analysis_available]);
  if (alertKey !== alertRenderKey) { renderAlert(data); alertRenderKey = alertKey; }
  const previewImageLoadFps = browserPreviewImageLoadFps();
  const cameraKey = JSON.stringify([data.inspection_status, data.camera_status, data.live_frame_status, data.model_status, data.segmenter_status, data.runtime_mode, data.model_info?.quality?.status, data.model_info?.detector?.device, data.fps, data.frame_size, data.message, data.raw_preview_available, data.upload_analysis_available, Boolean(selectedUpload), uploadInFlight, streamReady, streamAttached, previewImageLoadFps == null ? null : previewImageLoadFps.toFixed(1), controlRequestInFlight]);
  if (cameraKey !== cameraRenderKey || (!streamAttached && data.inspection_status === "running")) { renderCamera(data); cameraRenderKey = cameraKey; }
  if (selectedView === "live") {
    const sessionLabel = incoming ? `Session ${incoming}` : "No session started";
    setText("live-session-id", sessionLabel);
    setText("live-tracker", data.tracker_backend || "Tracker initializing");
    setText("active-fish-count", `${data.active_fish_count || 0} active`);
    setText("live-model-names", [data.active_model1_name, data.active_model2_name].filter(Boolean).join(" / "));
    const warning = data.tracker_warning || (data.durable_session?.event_persistence_failed ? "Saving failed. Check diagnostics before restarting." : "");
    setText("tracker-warning", warning); $("tracker-warning").classList.toggle("hidden", !warning);
    renderFishClickTargets("live", rawPreview ? [] : data.active_tracks || []);
    renderLatest(data); renderKpis(data);
    const resultVersion = JSON.stringify([incoming, data.event_revision, data.counters, data.quality_counters,
      data.latest_event?.timestamp, data.latest_event?.quality, data.latest_event?.analysis?.observation_count,
      data.recent_history?.map(row => row.persistence?.state)]);
    if (resultVersion !== renderedLiveResults || data.active_tracks?.length || resultDatasets.live.active?.length) {
      renderResultsDashboard((data.recent_history || []).map(row => ({...row, session_id: incoming})), {
        active: (data.active_tracks || []).filter(track => track.finalized_state !== "counted"),
        metadata: {source_name: "Live inspection session", model_info: data.model_info, session_id: data.durable_session?.session_id},
      });
      renderedLiveResults = resultVersion;
    }
    Object.entries(overlayControls).forEach(([name, controls]) => controls.forEach((control) => { if (control) control.checked = Boolean(data.display_settings?.[name]); }));
    if (elements.liveDisplayMasks) elements.liveDisplayMasks.checked = data.display_settings?.fish_masks === true;
    if (elements.liveDisplayBoxes) elements.liveDisplayBoxes.checked = data.display_settings?.fish_masks !== true;
    if ($("advanced-diagnostics").open) renderRuntimeDiagnostics(data);
  }
  if (selectedView === "model") renderModel(data);
  if (activePanel === elements.settingsDrawer) syncSettings(data);
  if (activePanel === elements.cameraCalibrationDrawer && performance.now() - exposureLastRefresh >= 3000) {
    void refreshCameraExposure();
  }
  if (data.runtime_diagnostics?.enabled) fetch("/api/debug/frontend-metrics", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ render_ms: performance.now() - renderStarted }) }).catch(() => {});
  globalThis.TambanAnalytics?.onStatus?.(data);
  window.Station?.update(data);
  const reviewCount = Number(data.review_queue_count || 0);
  $("review-count").textContent = String(reviewCount);
  $("review-count").classList.toggle("hidden", reviewCount === 0);
  if (data.runtime_mode === "part_preview") {
    if (resultsSource === "live") elements.resultsSummary.textContent = "Fish counting is disabled in part preview.";
    elements.featureCounterGrid.closest(".feature-section").classList.add("hidden");
  } else {
    elements.featureCounterGrid.closest(".feature-section").classList.remove("hidden");
  }
  const dataRevision = analyticsVersion(data);
  if (selectedView === "history") {
    if (historyLoadedRevision !== dataRevision) void loadHistory();
    if (savedHistory.revision !== dataRevision) void loadHistorySessions(dataRevision);
  } else if (selectedView === "review" && reviewLoadedRevision !== dataRevision) loadReviewQueue();
}

function renderBackendUnavailable(retrying = false) {
  window.Station?.offline();
  historyLoadedRevision = reviewLoadedRevision = null;
  alertRenderKey = cameraRenderKey = null;
  elements.alert.classList.remove("hidden"); elements.alertTitle.textContent = "Connection lost"; elements.alertCopy.textContent = "Cannot reach the local backend. Displayed results may be out of date."; elements.alertDetails.textContent = "Check that the local server is running. The dashboard will reconnect automatically.";
  setCompactStatus($("connection-pill"), "Server", "Offline", "error");
  setCompactStatus(elements.cameraPill, "Camera", "Unknown", "neutral");
  setCompactStatus(elements.modelPill, "Models", "Unknown", "neutral");
  setCompactStatus(elements.devicePill, "Device", "Unknown", "neutral");
  if (retrying) {
    elements.alertTitle.textContent = "Reconnecting";
    elements.alertCopy.textContent = "Waiting for a fresh update from the inspection server.";
    setCompactStatus($("connection-pill"), "Server", "Reconnecting", "attention");
    renderSystemSummary("Reconnecting", "attention");
  } else renderSystemSummary("Server offline", "error");
  setText("system-device-details", "");
  elements.liveBadge.textContent = retrying ? "Reconnecting" : "Connection lost";
  elements.liveBadge.className = "live-badge error";
  detachStream();
  elements.placeholder.classList.remove("hidden");
  elements.placeholderTitle.textContent = "Waiting for the local server";
  elements.placeholderCopy.textContent = "The feed will reconnect when the backend is available.";
  [elements.start, elements.stop, elements.reset, elements.analyze].forEach((button) => { button.disabled = true; });
}
async function getStatus() {
  // A slow response must never overtake the next poll and redraw stale UI.
  if (performance.now() < heartbeatRetryAt || !lanReady || (lanEnabled && !lanCsrf) || document.hidden || statusRequestInFlight || controlRequestInFlight || modelSelectorChanging) return;
  statusRequestInFlight = true;
  const controller = new AbortController(); statusController = controller;
  const timeout = setTimeout(() => controller.abort(), 10000);
  const revision = controlRevision;
  try {
    const response = await fetch("/api/status/live", { cache: "no-store", signal: controller.signal });
    if (response.status === 401 && lanEnabled) { lanCsrf = null; showLanLogin(); }
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    if (revision === controlRevision && !controlRequestInFlight) {
      heartbeatFailures = 0; heartbeatRetryAt = 0;
      const key = analyticsVersion(data);
      if (key === analyticsSnapshotKey) {
        data.analytics = analyticsSnapshot;
        data.feature_counters = analyticsSnapshot?.feature_counts || {};
      }
      render(data);
      if (key !== analyticsSnapshotKey) refreshAnalytics(key);
    }
  } catch (error) {
    if (!document.hidden && revision === controlRevision && !controlRequestInFlight) {
      console.warn("Inspection heartbeat failed", error.message);
      heartbeatRetryAt = performance.now() + Math.min(8000, 450 * 2 ** Math.min(heartbeatFailures++, 5));
      cameraRenderKey = null; alertRenderKey = null;
      renderBackendUnavailable(heartbeatFailures < 3);
    }
  } finally {
    clearTimeout(timeout); if (statusController === controller) statusController = null;
    statusRequestInFlight = false;
  }
}
function analyticsVersion(data) {
  const session = data?.durable_session?.session_id ?? null;
  // The legacy in-memory fallback has no SQLite revision before a session exists.
  return JSON.stringify([session, data?.event_revision ?? null, session ? null : data?.recent_history || []]);
}
async function refreshAnalytics(key) {
  if (document.hidden || analyticsRequestInFlight) return;
  analyticsRequestInFlight = true;
  const controller = new AbortController(); analyticsController = controller;
  const timeout = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetch("/api/analytics?range_name=current_session", { cache: "no-store", signal: controller.signal });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    const session = latestStatus?.durable_session?.session_id ?? null;
    if (analyticsVersion(latestStatus) !== key || (data.session_id ?? null) !== session ||
        (data.event_revision ?? null) !== (latestStatus?.event_revision ?? null)) return;
    analyticsSnapshot = data;
    analyticsSnapshotKey = key;
    if (!heartbeatFailures) render({ ...latestStatus, analytics: data, feature_counters: data.feature_counts || {} });
  } catch (_) {
    // Retry on the next status poll without replacing current live data.
  } finally {
    clearTimeout(timeout);
    if (analyticsController === controller) analyticsController = null;
    analyticsRequestInFlight = false;
  }
}
async function postControl(path) {
  const resetting = path.endsWith("/reset");
  const feedback = $("control-feedback");
  if (modelSelectorChanging) {
    feedback.textContent = "Wait for the selected Model 2 checkpoint to finish loading.";
    feedback.classList.remove("hidden");
    feedback.classList.remove("error");
    return;
  }
  if (controlRequestInFlight) return;
  statusController?.abort();
  controlRequestInFlight = true;
  controlRevision += 1;
  const activity = path.endsWith("/pause") ? "Pausing inspection…" : path.endsWith("/resume") ? "Resuming inspection…" : resetting ? "Resetting session…" : path.endsWith("/start") ? "Starting inspection…" : "Stopping inspection…";
  feedback.textContent = activity;
  feedback.classList.remove("hidden");
  feedback.classList.remove("error");
  elements.inspectionState.setAttribute("aria-busy", "true");
  [elements.start, elements.stop, elements.reset].forEach((button) => { button.disabled = true; });
  try {
    const request = {method:"POST"};
    if (path.endsWith("/start") && window.Station) {
      request.body = JSON.stringify(await window.Station.prepare());
      request.headers = {"Content-Type":"application/json"};
    }
    const response = await fetch(path, request);
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
    controlRequestInFlight = false;
    cameraRenderKey = null;
    render(data);
    window.Station?.controlled(path, data);
    feedback.textContent = data.inspection_status === "errored" ? (data.message || "Inspection needs attention.") : resetting ? "Session reset. Previous records are in History." : "";
    feedback.classList.toggle("hidden", !feedback.textContent);
    feedback.classList.toggle("error", data.inspection_status === "errored");
  } catch (error) {
    feedback.textContent = window.Station?.errorText(error) || "Inspection request failed.";
    feedback.classList.remove("hidden");
    feedback.classList.add("error");
    controlRequestInFlight = false;
    cameraRenderKey = null;
    await getStatus();
  } finally {
    controlRequestInFlight = false;
    elements.inspectionState.removeAttribute("aria-busy");
  }
}
async function postSettings(payload) {
  try {
    const response = await fetch("/api/settings", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
    render(data);
    if (payload.display_settings && data.display_settings) window.Station?.displaySaved?.(data.display_settings);
  } catch (error) {
    elements.alert.classList.remove("hidden");
    elements.alertTitle.textContent = "Settings not applied";
    elements.alertCopy.textContent = window.Station?.errorText(error) || "Check the server connection and retry.";
    elements.alertDetails.textContent = error instanceof Error ? error.message : "Unknown settings error.";
  }
}

function showView(view, { focus = false } = {}) {
  if (!Object.hasOwn(viewMeta, view)) return;
  if (selectedView !== view) {
    historyController?.abort(); reviewController?.abort();
    historyRequestVersion++; reviewRequestVersion++; historyRequestKey = null; reviewRequestKey = null;
  }
  selectedView = view;
  alertRenderKey = cameraRenderKey = null;
  window.Station?.view(view);
  Object.keys(viewMeta).forEach((name) => $("view-" + name).classList.toggle("hidden", name !== view));
  const [title, subtitle] = viewMeta[view]; elements.pageTitle.textContent = title; elements.pageSubtitle.textContent = subtitle;
  document.title = `Tamban Quality Inspection System | ${title}`;
  document.querySelectorAll(".nav-item[data-view]").forEach((link) => {
    link.classList.toggle("active", link.dataset.view === view);
    if (link.dataset.view === view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  if (view === "history") { loadHistorySessions(); loadHistory(true); }
  if (view === "review") loadReviewQueue(true);
  if (view === "model") { void loadModelSelector(); void loadModelSupportingStatus(); }
  if (view === "analytics") $("advanced-saved-analytics").open = true;
  syncAdvancedAnalytics();
  if (latestStatus) render(latestStatus);
  document.querySelector(".app-main").scrollTop = 0;
  if (focus) elements.pageTitle.focus({ preventScroll: true });
  window.scrollTo({ top: 0, behavior: motionPreference() });
}
function viewFromLocation() {
  const view = new URL(window.location.href).searchParams.get("view");
  return Object.hasOwn(viewMeta, view) ? view : "live";
}
function restoreWorkspaceView(options) {
  const view = viewFromLocation();
  if (view !== selectedView) showView(view, options);
}
function navigateWorkspaceView(view) {
  if (view !== viewFromLocation()) {
    const url = new URL(window.location.href);
    if (view === "live") url.searchParams.delete("view");
    else url.searchParams.set("view", view);
    url.hash = "";
    window.history.pushState(null, "", url);
  }
  showView(view, { focus: true });
}
function syncAdvancedAnalytics() {
  const panel = $("advanced-saved-analytics");
  const analytics = window.TambanAnalytics;
  if (!panel || !analytics) return;
  if (selectedView === "analytics" && panel.open) {
    analytics.mount({target: $("advanced-saved-analytics-root"), embedded: true, onRecords: openAnalyticsHistory});
    void analytics.onView("analytics");
  } else {
    void analytics.onView("");
  }
}

function openAnalyticsHistory(filters, scope) {
  advancedHistoryScope = {...scope, ...filters};
  delete advancedHistoryScope.session_id;
  elements.historySession.value = filters.session_id || scope.session_id || "";
  elements.historyGrade.value = filters.grade || scope.grade || "";
  elements.historySearch.value = "";
  elements.historyFeature.value = "";
  elements.historyConfidence.value = "";
  elements.historyVerdict.value = "";
  window.Station?.drill(advancedHistoryScope);
  navigateWorkspaceView("history");
}

function motionPreference() { return window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"; }
function updateScrim() {
  const uploadOpen = !elements.uploadWorkspace.classList.contains("hidden");
  const anyOpen = elements.settingsDrawer.classList.contains("open") || elements.cameraCalibrationDrawer.classList.contains("open") || !elements.exportModal.classList.contains("hidden") || uploadOpen;
  elements.scrim.classList.toggle("hidden", !anyOpen);
  elements.shell.inert = anyOpen && !uploadOpen;
  document.body.classList.toggle("panel-open", anyOpen);
}
function openPanel(panel) {
  if (!activePanel) panelTrigger = document.activeElement;
  [elements.settingsDrawer, elements.cameraCalibrationDrawer, elements.exportModal, elements.uploadWorkspace].forEach((candidate) => {
    const selected = candidate === panel;
    candidate.inert = !selected;
    candidate.setAttribute("aria-hidden", String(!selected));
    if (candidate === elements.exportModal || candidate === elements.uploadWorkspace) {
      candidate.classList.toggle("hidden", !selected);
      candidate.classList.toggle("open", selected);
    }
    else candidate.classList.toggle("open", selected);
  });
  activePanel = panel;
  updateScrim();
  (panel.querySelector("button:not(:disabled)") || panel).focus();
}
function closePanel(panel) {
  if (panel !== activePanel) return;
  if (panel === elements.uploadWorkspace && uploadInFlight) return;
  panel.classList.remove("open");
  if (panel === elements.exportModal || panel === elements.uploadWorkspace) panel.classList.add("hidden");
  panel.inert = true;
  panel.setAttribute("aria-hidden", "true");
  activePanel = null;
  updateScrim();
  if (panel === elements.uploadWorkspace) {
    mountResultsDashboard(false);
    resetUploadWorkspace();
    elements.uploadMode.setAttribute("aria-expanded", "false");
    elements.uploadMode.textContent = "Analyze Media";
  }
  panelTrigger?.focus();
}
function openSettings() { if (latestStatus) syncSettings(latestStatus); openPanel(elements.settingsDrawer); }
function closeSettings() { closePanel(elements.settingsDrawer); }
function openExport() { syncExportRangeControls(); if (!exportSessionsLoading) void loadExportSessions(); openPanel(elements.exportModal); }
function closeExport() { closePanel(elements.exportModal); }
function openCameraCalibration() { openPanel(elements.cameraCalibrationDrawer); loadCameraCalibration(); }
function closeCameraCalibration() { closePanel(elements.cameraCalibrationDrawer); }
document.addEventListener("keydown", (event) => {
  if (!activePanel) return;
  if (event.key === "Escape") { event.preventDefault(); closePanel(activePanel); return; }
  if (event.key !== "Tab") return;
  const focusable = [...activePanel.querySelectorAll('button, input, select, summary, a[href], [tabindex="0"]')]
    .filter((control) => !control.disabled && control.getClientRects().length && !control.closest("[inert]"));
  const first = focusable[0], last = focusable.at(-1);
  if (!first) { event.preventDefault(); activePanel.focus(); }
  else if (event.shiftKey && (document.activeElement === first || !activePanel.contains(document.activeElement))) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && (document.activeElement === last || !activePanel.contains(document.activeElement))) { event.preventDefault(); first.focus(); }
});

function cameraNumber(value) { return value == null || Number.isNaN(Number(value)) ? "-" : String(Number(value)); }
function setCameraCalibrationMessage(message, error = false) { elements.cameraCalibrationMessage.textContent = message; elements.cameraCalibrationMessage.classList.toggle("error", error); }
function cameraEditable(status) { return Boolean(status?.available && status?.calibration_mode && !status?.locked); }
function exposureEvText(value) {
  const ev = Number(value);
  return `${ev >= 0 ? "+" : ""}${ev.toFixed(1)} EV`;
}
function setExposureMessage(message, error = false) {
  elements.exposureStatus.textContent = message;
  elements.exposureStatus.classList.toggle("error", error);
}
function renderCameraExposure(status) {
  const exposure = status?.exposure || {};
  const available = Boolean(status?.available && status.exposure && exposure.available !== false);
  const busy = exposureRequestInFlight || exposurePending !== null || exposureTimer !== null;
  if (!busy) {
    elements.exposureMode.value = exposure.mode === "manual" ? "manual" : "auto";
    const ev = finiteNumber(exposure.ev) ?? 0;
    elements.exposureEv.value = String(ev);
    elements.exposureValue.textContent = exposureEvText(ev);
  }
  elements.exposureMode.disabled = !available;
  elements.exposureEv.disabled = !available || elements.exposureMode.value !== "manual";
  elements.exposureReset.disabled = !available;
  elements.exposureSource.textContent = !available ? "Start inspection to adjust"
    : exposure.source === "native" ? "Native camera exposure"
    : exposure.source === "software" ? "Preview adjustment"
    : "Automatic / default";
  if (!busy) {
    const summary = exposure.source === "software" ? "Preview adjusted; original frames are used for grading."
      : exposure.source === "native" ? "Native exposure applied in Calibration Mode."
      : "Default preview exposure.";
    setExposureMessage(available ? [summary, exposure.reason].filter(Boolean).join(" ") : "Start inspection to adjust exposure.");
  }
}
async function refreshCameraExposure() {
  if (exposureRefreshInFlight || exposureRequestInFlight || exposurePending !== null || exposureTimer !== null) return;
  exposureRefreshInFlight = true;
  exposureLastRefresh = performance.now();
  const revision = exposureRevision;
  try {
    const response = await fetch("/api/camera/settings");
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Exposure settings unavailable.");
    if (revision === exposureRevision && !exposureRequestInFlight) {
      cameraCalibrationStatus = data;
      renderCameraExposure(data);
    }
  } catch (error) {
    if (revision === exposureRevision) setExposureMessage(error instanceof Error ? error.message : "Exposure settings unavailable.", true);
  } finally { exposureRefreshInFlight = false; }
}
function queueCameraExposure(payload, debounce = false) {
  exposureRevision += 1;
  exposurePending = payload;
  clearTimeout(exposureTimer);
  exposureTimer = null;
  setExposureMessage("Applying exposure…");
  if (debounce) exposureTimer = setTimeout(() => { exposureTimer = null; void sendCameraExposure(); }, 140);
  else void sendCameraExposure();
}
async function sendCameraExposure() {
  if (exposureRequestInFlight || exposureTimer !== null || exposurePending === null) return;
  const payload = exposurePending;
  exposurePending = null;
  exposureRequestInFlight = true;
  let errorMessage = null;
  try {
    const response = await fetch("/api/camera/exposure", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
    const data = await response.json();
    if (response.ok && (data.camera || data.exposure)) renderCameraCalibration(data.camera || {...cameraCalibrationStatus, exposure: data.exposure});
    if (!response.ok || data.success === false) throw new Error(data.detail || data.exposure?.reason || "Exposure adjustment was not accepted.");
  } catch (error) {
    errorMessage = error instanceof Error ? error.message : "Exposure adjustment failed.";
  } finally {
    exposureRequestInFlight = false;
    exposureLastRefresh = performance.now();
    if (exposurePending !== null) {
      if (exposureTimer === null) void sendCameraExposure();
    } else if (exposureTimer === null) {
      renderCameraExposure(cameraCalibrationStatus);
      if (errorMessage) setExposureMessage(errorMessage, true);
    }
  }
}
function fillCameraField(input, value) { if (input && !input.value.trim() && value != null) input.value = String(value); }
function researchInstallationPayload() {
  return {
    device_identity: elements.cameraInstallationDeviceIdentity.value.trim(),
    camera_height: elements.cameraInstallationHeight.value.trim(),
    camera_angle: elements.cameraInstallationAngle.value.trim(),
    conveyor_position: elements.cameraInstallationConveyor.value.trim(),
    lighting_position: elements.cameraInstallationLighting.value.trim(),
  };
}

function renderCameraControls(status) {
  const properties = status?.capabilities?.properties || {};
  const actual = status?.actual || {};
  const requestedAutomatic = status?.requested_automatic || {};
  const editable = cameraEditable(status);
  elements.cameraControlList.replaceChildren();
  if (!Object.keys(properties).length) {
    const note = document.createElement("p"); note.className = "muted";
    note.textContent = "Camera controls will appear when the connected device reports its capabilities.";
    elements.cameraControlList.append(note);
  }
  Object.entries(properties).forEach(([key, capability]) => {
    const supported = Boolean(capability?.supported);
    const row = document.createElement("div"); row.className = `camera-control${supported ? "" : " unsupported"}`;
    const head = document.createElement("div"); head.className = "camera-control-head";
    const label = document.createElement("label"); label.textContent = capability?.label || titleCase(key);
    const output = document.createElement("output");
    const knownAutomatic = typeof actual[key] === "boolean";
    const requestedMode = requestedAutomatic[key];
    output.textContent = supported ? (capability?.control === "toggle" ? (knownAutomatic ? (actual[key] ? "ON" : "OFF") : typeof requestedMode === "boolean" ? `Requested ${requestedMode ? "ON" : "OFF"} (readback unavailable)` : "State unavailable") : cameraNumber(actual[key])) : "Not supported";
    head.append(label, output); row.append(head);
    if (!supported) {
      const note = document.createElement("small"); note.textContent = capability?.reason || "Not supported by this camera/backend"; row.append(note);
    } else if (capability?.control === "toggle") {
      const control = document.createElement("label"); control.className = "camera-control-toggle"; control.append(document.createTextNode("Physical camera control"));
      const input = document.createElement("input"); input.type = "checkbox"; input.checked = knownAutomatic ? actual[key] : requestedMode === true; input.indeterminate = !knownAutomatic && typeof requestedMode !== "boolean"; input.disabled = !editable; input.setAttribute("aria-label", capability?.label || key);
      input.id = `camera-control-${key}`; label.htmlFor = input.id;
      input.addEventListener("change", () => postCameraSettings({ [key]: input.checked })); control.append(input); row.append(control);
    } else {
      const range = Array.isArray(capability?.range) && capability.range.length === 2 ? capability.range : null;
      const input = document.createElement("input"); input.type = range ? "range" : "number"; input.value = actual[key] == null ? "" : String(actual[key]); input.disabled = !editable; input.setAttribute("aria-label", capability?.label || key);
      input.id = `camera-control-${key}`; label.htmlFor = input.id; output.htmlFor = input.id;
      if (range) { input.min = String(range[0]); input.max = String(range[1]); input.step = capability?.step == null ? "any" : String(capability.step); }
      else { input.step = "any"; input.placeholder = "Driver value"; }
      const apply = () => { if (input.value !== "") postCameraSettings({ [key]: Number(input.value) }); };
      if (range) input.addEventListener("input", () => { output.textContent = input.value; clearTimeout(cameraControlTimers.get(key)); cameraControlTimers.set(key, setTimeout(apply, 160)); });
      input.addEventListener("change", () => { clearTimeout(cameraControlTimers.get(key)); apply(); }); row.append(input);
      const note = document.createElement("small"); note.textContent = range ? "Hardware range reported by the active backend." : "This backend does not report a safe slider range; enter a value from the camera driver."; row.append(note);
    }
    elements.cameraControlList.append(row);
  });
}

function renderCameraCalibration(status) {
  cameraCalibrationStatus = status;
  const camera = status?.camera || {};
  const available = Boolean(status?.available);
  const locked = Boolean(status?.locked);
  const calibration = Boolean(status?.calibration_mode);
  const cameraName = camera.device_name || "Camera unavailable";
  elements.cameraDeviceName.textContent = elements.liveCameraSelect?.selectedOptions[0]?.text || cameraName;
  elements.cameraConnection.textContent = available ? "Connected to the shared inspection capture" : (status?.capabilities?.reason || "Start inspection to connect");
  elements.cameraLockBadge.textContent = locked ? "LOCKED" : "UNLOCKED"; elements.cameraLockBadge.classList.toggle("locked", locked);
  elements.cameraCaptureResolution.textContent = available && Array.isArray(camera.capture_resolution) && camera.capture_resolution.every(v => v > 0) ? `${camera.capture_resolution[0]} x ${camera.capture_resolution[1]}` : "-";
  elements.cameraProcessingResolution.textContent = available && Array.isArray(latestStatus?.frame_size) ? `${latestStatus.frame_size[0]} x ${latestStatus.frame_size[1]}` : "-";
  elements.cameraHardwareFps.textContent = cameraNumber(camera.fps); elements.cameraBackend.textContent = camera.backend || "-";
  elements.cameraProfileName.textContent = camera.profile_name || "Not saved"; elements.cameraLockState.textContent = locked ? "Locked" : "Unlocked";
  elements.calibrationMode.checked = calibration; elements.calibrationMode.disabled = !available || locked;
  const attempts = Array.isArray(status?.open_attempts) ? status.open_attempts : [];
  const attemptSummary = attempts.map((attempt) => {
    const backend = typeof attempt?.backend === "string" && attempt.backend ? attempt.backend : "Unknown backend";
    const outcome = typeof attempt?.status === "string" && attempt.status ? attempt.status.replaceAll("_", " ") : "failed";
    return `${backend}: ${outcome}`;
  }).join("; ");
  elements.cameraControlNote.textContent = available
    ? (locked ? "Unlock to calibrate" : calibration ? "Validated hardware controls" : "Enable Calibration Mode to adjust")
    : ["Start inspection to check hardware support. Enable calibration mode before adjustments.", attemptSummary ? `Open attempts: ${attemptSummary}.` : ""].filter(Boolean).join(" ");
  elements.imageStatistics.classList.toggle("hidden", !calibration);
  const stats = status?.image_statistics || {};
  elements.statFrameBrightness.textContent = cameraNumber(stats.frame_brightness); elements.statFishBrightness.textContent = cameraNumber(stats.fish_roi_brightness); elements.statBackgroundBrightness.textContent = cameraNumber(stats.background_brightness); elements.statContrast.textContent = cameraNumber(stats.fish_background_contrast);
  const warning = status?.condition_warning; elements.cameraConditionWarning.classList.toggle("hidden", !warning); elements.cameraConditionWarning.textContent = warning?.message || "";
  const editable = cameraEditable(status); elements.cameraReset.disabled = !editable; elements.cameraLoadProfile.disabled = !editable; elements.cameraSaveProfile.disabled = !editable; elements.cameraLock.disabled = !available;
  elements.cameraLock.textContent = locked ? "Unlock camera settings" : "Lock inspection camera";
  const profile = status?.profile || {};
  const confirmation = profile?.operator_confirmation || {};
  const references = status?.pending_reference_scenes || profile?.reference_scenes || {};
  const emptyReference = references?.empty_conveyor;
  elements.cameraProfileConfirmation.textContent = confirmation?.confirmed
    ? `Confirmed${confirmation.confirmed_at ? ` · ${confirmation.confirmed_at}` : ""}`
    : (emptyReference ? "Empty-conveyor reference recorded; save then confirm" : "Record an empty-conveyor reference first");
  const installation = profile?.installation || {};
  fillCameraField(elements.cameraOperatorName, confirmation?.operator_name);
  fillCameraField(elements.cameraInstallationDeviceIdentity, installation?.device_identity);
  fillCameraField(elements.cameraInstallationHeight, installation?.camera_height);
  fillCameraField(elements.cameraInstallationAngle, installation?.camera_angle);
  fillCameraField(elements.cameraInstallationConveyor, installation?.conveyor_position);
  fillCameraField(elements.cameraInstallationLighting, installation?.lighting_position);
  elements.cameraRecordEmptyReference.disabled = !editable;
  elements.cameraRecordFishReference.disabled = !editable;
  elements.cameraConfirmProfile.disabled = !editable;
  renderCameraControls(status);
  renderCameraExposure(status);
}

async function loadCameraCalibration() {
  const revision = exposureRevision;
  exposureLastRefresh = performance.now();
  try {
    const response = await fetch("/api/camera/settings"); const data = await response.json(); if (!response.ok) throw new Error(data.detail || "Camera settings unavailable.");
    if (revision !== exposureRevision) data.exposure = cameraCalibrationStatus?.exposure;
    renderCameraCalibration(data);
  } catch (error) { setCameraCalibrationMessage(error instanceof Error ? error.message : "Camera settings unavailable.", true); }
  void loadCameraDevices();
}

function renderCameraDevices(data) {
  window.Station?.devices(data);
}

async function loadCameraDevices() {
  elements.cameraDeviceNote.textContent = "Detecting cameras…";
  elements.cameraDeviceSelect.disabled = true;
  if (elements.liveCameraSelect) elements.liveCameraSelect.disabled = true;
  try {
    const response = await fetch("/api/camera/devices"); const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Camera devices unavailable.");
    renderCameraDevices(data);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Camera devices unavailable.";
    window.Station?.devices({devices:[]});
    window.Station?.warn(window.Station.errorText(error));
    elements.cameraDeviceNote.textContent = message;
    if (elements.liveCameraSelect) {
      elements.liveCameraSelect.replaceChildren(new Option("Camera list unavailable · retry", ""));
      elements.liveCameraSelect.disabled = true;
    }
  }
}

async function selectCameraDevice(index) {
  return window.Station?.choose(index);
}
async function cameraRequest(path, payload = undefined, successMessage = null) {
  try {
    const options = payload === undefined ? { method: "POST" } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) };
    const response = await fetch(path, options); const data = await response.json(); if (!response.ok) throw new Error(data.detail || "Camera request was not accepted.");
    renderCameraCalibration(data.camera || data); setCameraCalibrationMessage(data.success === false ? "The camera returned a different value; review the readback." : successMessage || (data.policy_session_id ? "Camera setting applied. Active evidence was reset and a new policy session started." : "Camera setting applied."), data.success === false); return data;
  } catch (error) { setCameraCalibrationMessage(error instanceof Error ? error.message : "Camera request failed.", true); await loadCameraCalibration(); return null; }
}
function postCameraSettings(values) { return cameraRequest("/api/camera/settings", values); }


function reviewFilterMatches(event) {
  const search = elements.historySearch?.value.trim().replace(/fish|#/gi, "").trim(); if (search && !String(event.fish_number ?? "").includes(search)) return false;
  const grade = elements.historyGrade?.value; if (grade && aiFinalGrade(event).toLowerCase() !== grade.toLowerCase()) return false;
  const feature = elements.historyFeature?.value; if (feature && !observedRegions(event).some((region) => region.toLowerCase() === feature.toLowerCase())) return false;
  const minimum = finiteNumber(elements.historyConfidence?.value); return minimum == null || (asFraction(weightedFinalSupport(event)) || 0) * 100 >= minimum;
}
function setHistoryPageState(state, total, itemCount) {
  state.totalPages = Math.max(1, Math.ceil(total / 25)); state.page = Math.min(Math.max(1, state.page), state.totalPages); elements.historyPage.textContent = `Page ${state.page} of ${state.totalPages}`; elements.historyPrev.disabled = state.page <= 1; elements.historyNext.disabled = state.page >= state.totalPages; return itemCount;
}
function exportSessionLabel(session, currentSessionId) {
  const started = typeof session?.started_at === "string" && session.started_at ? session.started_at : "Unknown start";
  const state = session?.session_id === currentSessionId ? "current" : session?.ended_at ? "completed" : "open";
  return `${started} · ${state} · ${session.session_id}`;
}
async function loadExportSessions(preferred = null) {
  const version = ++exportSessionsRequestVersion;
  const selected = preferred || elements.exportSession.value;
  exportSessionsLoading = true; exportSessionsError = "";
  elements.exportSession.disabled = true;
  elements.exportSession.replaceChildren(Object.assign(document.createElement("option"), { value: "", textContent: "Loading inspection runs…" }));
  elements.exportSessionStatus.textContent = "Loading durable inspection runs…";
  updateExportSelection({ preserveFeedback: exportInFlight });
  try {
    const response = await fetch("/api/export/sessions", {cache: "no-store"}); const data = await response.json(); if (!response.ok) throw new Error(data.detail || "Inspection runs unavailable");
    if (version !== exportSessionsRequestVersion) return;
    const sessions = Array.isArray(data.items) ? data.items.filter((session) => session && typeof session.session_id === "string" && session.session_id) : [];
    exportChoices = sessions;
    latestCompletedId = data.latest_completed_id;
    elements.exportSession.replaceChildren();
    if (!sessions.length) {
      elements.exportSession.append(Object.assign(document.createElement("option"), { value: "", textContent: "No durable inspection runs available" }));
      elements.exportSession.disabled = true;
      exportSessionsError = "No durable inspection runs are available yet.";
      elements.exportSessionStatus.textContent = exportSessionsError;
      return;
    }
    sessions.forEach((session) => elements.exportSession.append(Object.assign(document.createElement("option"), {
      value: session.session_id, textContent: `${exportSessionLabel(session, data.current_session_id)} / ${session.event_count} fish`,
    })));
    const current = typeof data.current_session_id === "string" ? data.current_session_id : "";
    const matched = sessions.some((session) => session.session_id === selected);
    if (preferred && !matched) {
      elements.exportSession.prepend(Object.assign(document.createElement("option"), { value: "", textContent: "Choose another inspection run" }));
      elements.exportSession.value = "";
      elements.exportSessionStatus.textContent = "The selected run is unavailable. Choose another run to export.";
    } else {
      elements.exportSession.value = matched ? selected : sessions.some((session) => session.session_id === current) ? current : sessions[0].session_id;
      elements.exportSessionStatus.textContent = "Choose a durable inspection run to export its records and recorded configuration.";
    }
    elements.exportSession.disabled = false;
  } catch (error) {
    if (version !== exportSessionsRequestVersion) return;
    exportSessionsError = error instanceof Error ? error.message : "Inspection runs unavailable.";
    elements.exportSession.replaceChildren(Object.assign(document.createElement("option"), { value: "", textContent: "Inspection runs unavailable" }));
    elements.exportSession.disabled = true;
    elements.exportSessionStatus.textContent = exportSessionsError;
  } finally {
    if (version === exportSessionsRequestVersion) {
      exportSessionsLoading = false;
      updateExportSelection({ preserveFeedback: exportInFlight });
    }
  }
}
let advancedHistoryScope = {};
async function loadHistory(resetPage = false) {
  if (resetPage) historyState.page = 1;
  if (document.hidden || selectedView !== "history") return;
  const dataRevision = analyticsVersion(latestStatus);
  const requestKey = JSON.stringify([window.Station?.historyFilters(),historyState.page, elements.historySession.value, elements.historySearch.value, elements.historyGrade.value, elements.historyFeature.value, elements.historyConfidence.value, elements.historyVerdict?.value, advancedHistoryScope, dataRevision]);
  if (historyRequestKey === requestKey) return;
  historyController?.abort();
  const controller = new AbortController(); historyController = controller;
  historyRequestKey = requestKey;
  const version = ++historyRequestVersion;
  elements.historyWrap.setAttribute("aria-busy", "true");
  if (resetPage || elements.historyWrap.classList.contains("hidden")) {
    elements.historyEmpty.textContent = "Loading fish records…";
    elements.historyEmpty.classList.remove("hidden");
    elements.historyWrap.classList.add("hidden");
    elements.historyEmpty.setAttribute("aria-busy","true");
  }
  try {
    const query = new URLSearchParams({ page: String(historyState.page), page_size: "25" }); if (elements.historySession.value) query.set("session_id", elements.historySession.value); if (elements.historySearch.value.trim()) query.set("search", elements.historySearch.value.trim()); if (elements.historyGrade.value) query.set("grade", elements.historyGrade.value); if (elements.historyFeature.value) query.set("feature", elements.historyFeature.value); if (elements.historyConfidence.value) query.set("min_confidence", elements.historyConfidence.value);
    for (const [key, value] of Object.entries(window.Station?.historyFilters() || {})) if (value) query.set(key, value);
    if (!query.has("session_id")) query.set("range_name","all");
    if (query.has("start_date") || query.has("end_date")) query.set("range_name","custom");
    if (elements.historyVerdict.value) query.set("verdict",elements.historyVerdict.value);
    query.set("compact","true");
    for (const [key, value] of Object.entries(advancedHistoryScope)) {
      if (value != null && value !== "" && !query.has(key)) query.set(key, value);
    }
    if (advancedHistoryScope.start_date || advancedHistoryScope.end_date) query.set("range_name", "custom");
    const response = await fetch(`/api/history?${query}`, { signal: controller.signal }); const data = await response.json(); if (version !== historyRequestVersion || selectedView !== "history") return; if (!response.ok) throw new Error(data.detail || "History unavailable"); historyState.totalPages = data.total_pages || 1; historyState.page = data.page || 1; elements.historyPage.textContent = `Page ${historyState.page} of ${historyState.totalPages}`; elements.historyPrev.disabled = historyState.page <= 1; elements.historyNext.disabled = historyState.page >= historyState.totalPages;
    window.Station?.recordRows(data, query);
    renderHistoryPage(data.items || []); historyLoadedRevision = dataRevision;
  } catch (error) {
    if (error.name !== "AbortError" && version === historyRequestVersion) {
      elements.historyEmpty.textContent = window.Station?.errorText(error) || "History unavailable.";
      if (window.Station) {
        window.Station.historyTotal=0;window.Station.selected.clear();
        elements.historyEmpty.append(" ",window.Station.button("Retry",()=>loadHistory(true)));
      }
      elements.historyEmpty.classList.remove("hidden");
      elements.historyWrap.classList.add("hidden");
      $("history-pagination").classList.add("hidden");
    }
  }
  finally { if (version === historyRequestVersion) { historyRequestKey = null; historyController = null; elements.historyWrap.removeAttribute("aria-busy"); elements.historyEmpty.removeAttribute("aria-busy"); } }
}
function renderReviewRows(rows) {
  const key = JSON.stringify(rows); if (reviewRowsKey === key) return; reviewRowsKey = key;
  elements.reviewBody.replaceChildren();
  rows.forEach((event) => {
    const reason = verdictReason(event);
    const row = document.createElement("tr");
    const fishLabel = operatorFishLabel(event);
    const action = document.createElement("button");
    action.type = "button";
    action.className = "button quiet review-action";
    action.textContent = "Review";
    action.setAttribute("aria-label", `Review ${fishLabel}`);
    action.addEventListener("click", () => openHistoryAnalysis(event));
    const actionCell = document.createElement("td");
    actionCell.append(action);
    const verdictCell = historyCell(aiFinalGrade(event), "grade-cell");
    globalThis.TambanProvisional?.badge(verdictCell,globalThis.TambanProvisional.read(event, aiFinalGrade(event)));
    row.append(historyCell(fishLabel), historyCell(formatTime(event.timestamp)), verdictCell, historyCell(scoreText(weightedFinalSupport(event))), historyCell(coverageText(event)), historyCell(event.operator_note?.flagged ? "Flagged · "+(event.operator_note.notes || "Operator review requested") : reason.text || reason.label || "-", "status-note"), historyCell(manualGrade(event) || "-", manualGrade(event) ? "manual-grade" : "status-note"), actionCell);
    elements.reviewBody.append(row);
  });
  labelHistoryRows(elements.reviewBody);
}
async function loadReviewQueue(resetPage = false) {
  if (!elements.reviewBody) return; if (resetPage) reviewState.page = 1;
  if (document.hidden || selectedView !== "review") return;
  const dataRevision = analyticsVersion(latestStatus);
  const requestKey = JSON.stringify([reviewState.page, $("review-kind").value, $("review-run").value, dataRevision]);
  if (reviewRequestKey === requestKey) return;
  reviewController?.abort();
  const controller = new AbortController(); reviewController = controller;
  reviewRequestKey = requestKey;
  const version = ++reviewRequestVersion;
  elements.reviewWrap.setAttribute("aria-busy","true");
  if(resetPage || elements.reviewWrap.classList.contains("hidden")) {
    elements.reviewEmpty.setAttribute("aria-busy","true");
    elements.reviewEmpty.textContent="Loading saved fish…";
    elements.reviewEmpty.classList.remove("hidden");
    elements.reviewWrap.classList.add("hidden");
  }
  try {
    const query = new URLSearchParams({range_name:"all", review:$("review-kind").value, compact:"true", page:reviewState.page, page_size:25});
    if ($("review-run").value) query.set("session_id", $("review-run").value);
    const response = await fetch("/api/history?"+query, {signal:controller.signal});
    const data = await response.json();
    if (version !== reviewRequestVersion || selectedView !== "review") return;
    if (!response.ok) throw new Error(data.detail || "Review records unavailable.");
    const allItems = data.items || [], total = data.total;
    window.Station?.reviewRows(allItems);
    reviewState.totalPages = Math.max(1, Math.ceil(total / 25)); reviewState.page = Math.min(Math.max(1, reviewState.page), reviewState.totalPages); elements.reviewPage.textContent = `Page ${reviewState.page} of ${reviewState.totalPages}`; elements.reviewPrev.disabled = reviewState.page <= 1; elements.reviewNext.disabled = reviewState.page >= reviewState.totalPages;
    elements.reviewEmpty.textContent = "No saved fish match this review filter.";
    const rows = allItems; elements.reviewEmpty.classList.toggle("hidden", rows.length > 0); elements.reviewWrap.classList.toggle("hidden", rows.length === 0); renderReviewRows(rows); reviewLoadedRevision = dataRevision;
  } catch (error) { if (error.name !== "AbortError" && version === reviewRequestVersion) { elements.reviewEmpty.textContent = window.Station?.errorText(error) || "Review queue unavailable."; elements.reviewEmpty.classList.remove("hidden"); elements.reviewWrap.classList.add("hidden"); } }
  finally { if (version === reviewRequestVersion) { reviewRequestKey = null; reviewController = null;
    elements.reviewWrap.removeAttribute("aria-busy");elements.reviewEmpty.removeAttribute("aria-busy"); } }
}

function setConfidence(value, apply = false) {
  const normalized = Math.max(0, Math.min(100, Math.round(Number(value)))); elements.slider.value = String(normalized); elements.settingsThreshold.textContent = `${normalized}%`;
  if (apply) postSettings({ detection_confidence_threshold: normalized / 100 });
}
function setQualityConfidence(value, apply = false) {
  const normalized = Math.max(0, Math.min(100, Math.round(Number(value)))); elements.qualitySlider.value = String(normalized); elements.settingsQualityThreshold.textContent = `${normalized}%`;
  if (apply) postSettings({ quality_confidence_threshold: normalized / 100 });
}
function setOverlay(name, checked) { overlayControls[name].forEach((control) => { if (control) control.checked = checked; }); postSettings({ display_settings: { [name]: checked } }); }
function setLiveVisualizationMode(mode) {
  const masks = mode === "masks";
  if (elements.liveDisplayMasks) elements.liveDisplayMasks.checked = masks;
  if (elements.liveDisplayBoxes) elements.liveDisplayBoxes.checked = !masks;
  postSettings({display_settings: {outlines: !masks, fish_masks: masks}});
}
function uploadAnalysisAvailable() { return Boolean(latestStatus?.upload_analysis_available); }
function maskPreviewColor(identity, grade = "Ungraded") {
  const base = maskGradeColors[grade] || maskGradeColors.Ungraded;
  const index = Number.isFinite(Number(identity)) ? Math.abs(Math.trunc(Number(identity)))
    : [...String(identity)].reduce((total, char, offset) => total + char.charCodeAt(0) * (offset + 1), 0);
  const tint = (index * .61803398875 % 1) * .24;
  // Lightness differences identify neighbors without changing grade hue.
  return `#${[1, 3, 5].map(offset => Math.round(parseInt(base.slice(offset, offset + 2), 16) * (1 - tint) + 255 * tint).toString(16).padStart(2, "0")).join("")}`;
}
function maskPreviewSource(data) {
  const source = data?.source || {};
  const width = source.frame_width_px, height = source.frame_height_px;
  return source.frame_id != null && [width, height].every(value => typeof value === "number" && Number.isFinite(value) && value > 0 && value <= 32768)
    ? {width, height, frameId: source.frame_id} : null;
}
function maskPreviewEntries(data) {
  const source = maskPreviewSource(data);
  if (!source) return [];
  // A completed upload supplies the original pixels and saved measurements together.
  // On-demand mask generation has a separate source and must keep its own evidence.
  const completed = typeof uploadMaskPreview !== "undefined" && uploadMaskPreview.analysisFile === uploadMaskPreview.file
    && uploadMaskPreview.analysis?.segmentation_preview === data ? uploadMaskPreview.analysis : null;
  const recorded = new Map((completed?.fish || []).map(fish => [String(fishZoomId(fish)), fish]));
  const seen = new Set();
  const identityMap = data.source?.fish_id_mapping;
  const mappingComplete = identityMap && typeof identityMap === "object" && !Array.isArray(identityMap)
    && (Array.isArray(data.fish) ? data.fish : []).every(fish => String(identityMap[fish.source_parent_id ?? fish.id]) === String(fish.id))
    && new Set(Object.values(identityMap).map(String)).size === Object.keys(identityMap).length;
  const validBox = box => Array.isArray(box) && box.length === 4 && box.every(value => typeof value === "number" && Number.isFinite(value)) && box[0] >= 0 && box[1] >= 0 && box[2] > box[0] && box[3] > box[1] && box[2] <= source.width && box[3] <= source.height;
  return (Array.isArray(data.fish) ? data.fish : []).flatMap(fish => {
    const id = fish?.id;
    if (!Number.isInteger(id) || seen.has(id) || !validBox(fish.bbox)) return [];
    const savedFish = recorded.get(String(id));
    if (data.recorded_fish_refs && savedFish?.analysis?.inspection_source?.frame_id !== source.frameId) return [];
    seen.add(id);
    const analysis = (data.recorded_fish_refs ? savedFish.analysis : fish.analysis) || {};
    const segmentation = fish.segmentation || fish.analysis?.segmentation || {};
    const overlay = segmentationOverlayEvidence({id, analysis: {segmentation}}, source.frameId, source.width, source.height);
    if (segmentation.preview_usable === false) overlay.contours = [];
    const sourceParentId = fish.source_parent_id ?? analysis.quality_inference?.association?.source_parent_id ?? id;
    const sourceNamespace = fish.source_parent_id != null || analysis.quality_inference?.association?.source_parent_id != null || segmentation.source_detection_id != null;
    const sourceIdentityVerified = fish.source_parent_id != null || analysis.quality_inference?.association?.source_parent_id != null
      || segmentation.source_detection_id == null || String(segmentation.source_detection_id) === String(id);
    const ownsPart = part => !sourceIdentityVerified ? false : sourceNamespace ? part.source_parent_id != null
      ? String(part.source_parent_id) === String(sourceParentId)
      : part.parent_id_space === "display" ? String(part.parent_track_id) === String(id)
      : part.parent_track_id != null && String(part.parent_track_id) === String(sourceParentId)
      : part.parent_track_id == null || String(part.parent_track_id) === String(id);
    const rawParts = data.recorded_fish_refs ? savedFish.parts : fish.parts;
    const parts = overlay.frame_matches && Array.isArray(rawParts) ? rawParts.filter(part => validBox(part?.bbox)
      && (!part.coordinate_space || part.coordinate_space === "original_frame")
      && ownsPart(part)
      && (!part.association?.status || part.association.status === "ASSIGNED")
      && (!part.association_status || part.association_status === "ASSIGNED")) : [];
    const review = segmentation.ownership_status !== "checks_passed_unvalidated" || segmentation.engineering_checks_passed !== true;
    const reasons = Array.isArray(segmentation.reasons) ? segmentation.reasons.filter(value => typeof value === "string" && value).join("; ") : "";
    const grade = aiFinalGrade(savedFish || fish);
    const inspection = analysis.inspection_evidence || savedFish?.analysis?.inspection_evidence;
    return [{id, sourceParentId, sourceIdNamespace: sourceNamespace, decisionRecord: savedFish,
      associationIdMap: mappingComplete ? identityMap : null,
      sourceIdentityVerified,
      bbox: fish.bbox, parts, analysis: inspection ? {...analysis, inspection_evidence: inspection} : analysis, segmentation, contours: overlay.contours, conflictContours: overlay.conflict_contours || [],
      review, grade, gradeColor: maskGradeColors[grade], reason: reasons || overlay.reason, color: maskPreviewColor(id, grade), frameMatches: overlay.frame_matches}];
  });
}
function inspectionFishEvidenceEntry(fish, frameMatches = true) {
  const analysis = fish?.analysis || fish?.quality_analysis || {}, id = fishZoomId(fish);
  const segmentation = fish?.segmentation || analysis.segmentation || {};
  const sourceParentId = fish.source_parent_id ?? analysis.quality_inference?.association?.source_parent_id ?? fish.source_detection_id ?? analysis.inspection_source?.source_detection_id ?? id;
  return {id, bbox: fish.bbox, analysis, segmentation, frameMatches, sourceParentId,
    sourceIdNamespace: fish.source_parent_id != null || analysis.quality_inference?.association?.source_parent_id != null || fish.source_detection_id != null || analysis.inspection_source?.source_detection_id != null || segmentation.source_detection_id != null,
    sourceIdentityVerified: fish.source_parent_id != null || analysis.quality_inference?.association?.source_parent_id != null || fish.source_detection_id != null || analysis.inspection_source?.source_detection_id != null || segmentation.source_detection_id == null || String(segmentation.source_detection_id) === String(id)};
}
function inspectionEvidenceScope(record, entry, source) {
  if (entry.sourceIdentityVerified === false) return "Fish ownership cannot be matched to the source detection.";
  if (!source || record.frame_id == null || String(record.frame_id) !== String(source.frameId)) return "Matching original-image frame was not recorded.";
  const parent = record.source_parent_id ?? record.parent_track_id;
  if (parent == null || String(parent) !== String(entry.sourceIdNamespace ? entry.sourceParentId : entry.id)) return "Measurement ownership does not match this fish.";
  if ((record.frame_width_px != null && record.frame_width_px !== source.width) || (record.frame_height_px != null && record.frame_height_px !== source.height)) return "Evidence and original-image dimensions do not match.";
  return "";
}
function measurementOverlayEvidence(entry, source) {
  const active = entry.analysis?.inspection_evidence?.geometry;
  if (active?.calculated) {
    const reason = inspectionEvidenceScope(active, entry, source);
    if (reason) return {status: "Unavailable", reason, lines: [], values: active.values || {}, geometry: active};
    const v = active.values || {}, visual = active.visualization || {};
    const status = active.partial ? "Partial" : "Estimated";
    const lines = [["length", visual.centerline, v.centerline_length_px || v.length_px, "Visible length"], ["maximum", visual.width_axis, v.max_width_px, "Visible Body width"]]
      .filter(([, points, value]) => Number.isFinite(value) && Array.isArray(points) && points.length >= 2 && points.every(p => p.length === 2 && p.every(Number.isFinite) && p[0] >= 0 && p[1] >= 0 && p[0] <= source.width && p[1] <= source.height))
      .map(([key, points, value, label]) => ({key, points, value, label, status}));
    return {status, reason: [active.label, ...(active.limitations || [])].filter(Boolean).join(". "), lines,
      values: {...v, fish_length_px: v.visible_fish_length_px || v.length_px, max_body_width_px: v.max_width_px}, geometry: active};
  }
  const bodyProfile = entry.analysis?.body_feature_measurements?.features?.size;
  if (bodyProfile?.measurement_reliable === false) {
    return {status: "Unavailable", reason: String(bodyProfile.measurement_reason || "Body profile unavailable").replaceAll("_", " "),
      lines: [], values: bodyProfile.raw_measurements || {}, geometry: {}};
  }
  const geometry = entry.analysis?.fish_geometry || {}, sampling = geometry.sampling || {};
  const estimated = sampling.estimated === true || geometry.status !== "measured";
  const visualization = estimated ? geometry.candidate_visualization || {} : geometry.visualization || {};
  const values = estimated ? geometry.candidate_measurements || {} : geometry;
  const reasons = [...(Array.isArray(geometry.reasons) ? geometry.reasons : []), ...(Array.isArray(visualization.reasons) ? visualization.reasons : [])];
  const explanation = reasons.filter(Boolean).map(value => String(value).replaceAll("_", " ")).filter((value, index, all) => all.indexOf(value) === index).join("; ");
  const unavailable = reason => ({status: "Unavailable", reason: [reason, explanation].filter(Boolean).join(" "), lines: [], values, geometry});
  if (!Object.keys(geometry).length) return unavailable("No per-fish geometry was recorded.");
  if (geometry.frame_id != null && String(geometry.frame_id) !== String(source?.frameId)) return unavailable("Geometry values and the original-image frame do not match.");
  const valueParent = geometry.source_parent_id ?? geometry.parent_track_id;
  if (valueParent != null && String(valueParent) !== String(entry.sourceIdNamespace ? entry.sourceParentId : entry.id)) return unavailable("Geometry values belong to another source fish.");
  if ((geometry.frame_width_px != null && geometry.frame_width_px !== source?.width) || (geometry.frame_height_px != null && geometry.frame_height_px !== source?.height)) return unavailable("Geometry value dimensions do not match the original image.");
  const scope = inspectionEvidenceScope({...geometry, ...visualization}, entry, source);
  if (scope) return unavailable(scope);
  if (visualization.coordinate_space !== "original_frame" || ![visualization.frame_width_px ?? geometry.frame_width_px, visualization.frame_height_px ?? geometry.frame_height_px].every((value, index) => value === (index ? source.height : source.width))) return unavailable("Original-image measurement endpoints or dimensions were not recorded.");
  if (visualization.status === "unavailable" || visualization.available === false) return unavailable("Measurement placement is unreliable; endpoints are withheld.");
  const validPoints = points => Array.isArray(points) && points.length >= 2 && points.length <= 4096 && points.every(point => Array.isArray(point) && point.length === 2 && point.every(value => typeof value === "number" && Number.isFinite(value)) && point[0] >= 0 && point[1] >= 0 && point[0] <= source.width && point[1] <= source.height);
  const provenance = geometry.validation_provenance;
  const reviewed = Boolean(typeof provenance === "string" ? provenance.trim() : provenance && typeof provenance === "object" && Object.keys(provenance).length);
  const status = !estimated && geometry.measurement_validated === true && geometry.ownership_validated === true && geometry.body_region_validated === true && reviewed && visualization.status === "validated" ? "Validated" : "Estimated";
  const lines = [];
  for (const [key, points, value, label] of [
    ["length", visualization.length_path || visualization.principal_axis, values.fish_length_px, "Length"],
    ["maximum", visualization.width_axis, values.max_body_width_px, "Max Body width"],
    ["representative", visualization.representative_width_axis, visualization.representative_width_axis_value_px ?? values.representative_body_width_px, "Representative Body section"],
  ]) {
    if (typeof value !== "number" || !Number.isFinite(value) || value <= 0 || !validPoints(points) || !points.some(point => point[0] !== points[0][0] || point[1] !== points[0][1])) continue;
    lines.push({key, points, value, label, status});
  }
  if (!lines.length) return unavailable("No supported measurement endpoints were returned. Values alone cannot locate an overlay.");
  return {status, reason: explanation || (status === "Validated" ? "Reviewed measurement and ownership evidence recorded." : "Computed silhouette geometry; anatomical accuracy has not been independently validated."), lines, values, geometry};
}
function surfaceBrightnessEvidence(entry, source) {
  let record = entry.analysis?.brightness || {};
  const whole = entry.analysis?.whole_fish_feature_measurements;
  const color = whole?.features?.color, value = color?.raw_measurements?.mean_value, meta = whole?.mask_metadata;
  if (record.status !== "measured" && color?.measurement_reliable && meta?.feature_pixels_reliable &&
      !meta.stale_source_frame && !meta.feature_mask_blockers?.length && !meta.context_reliability_reasons?.length &&
      Number.isFinite(value) && value >= 0 && value <= 1) {
    record = {status: "measured", mean_brightness: 100 * value, frame_id: meta.frame_id,
      parent_track_id: meta.parent_track_id, frame_height_px: meta.native_frame_shape?.[0], frame_width_px: meta.native_frame_shape?.[1]};
  }
  const reason = inspectionEvidenceScope(record, entry, source);
  return {record, available: !reason && record.status === "measured" && typeof record.mean_brightness === "number" && Number.isFinite(record.mean_brightness) && record.mean_brightness >= 0 && record.mean_brightness <= 100, reason: reason || record.reason || "Whole-fish brightness was not recorded."};
}
function surfaceOilinessEvidence(entry, source) {
  const record = entry.analysis?.oiliness || {}, value = record.highlight_fraction_percent;
  const reason = inspectionEvidenceScope(record, entry, source);
  return {record, available: !reason && record.status === "measured" && typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 100, reason: reason || record.reason || "Oiliness was not recorded; an owned whole-fish mask is required."};
}
function surfaceBrightnessLabel(entry, source) {
  const evidence = surfaceBrightnessEvidence(entry, source);
  return evidence.available ? `Brightness: ${evidence.record.mean_brightness.toFixed(1)}%` : "Brightness: unavailable";
}
function drawSurfaceBrightnessLabels(context, entries, source, line, font) {
  const placed = [], rowHeight = font + line * 6, smallFont = Math.round(font*.84);
  const showGrade = globalThis.document?.getElementById?.("media-grade-overlay")?.checked === true;
  context.save(); context.globalAlpha = 1; context.font = `600 ${font}px system-ui`;
  const overlaps = box => placed.some(other => box.x < other.x+other.width+line && box.x+box.width+line > other.x && box.y < other.y+other.height+line && box.y+box.height+line > other.y);
  for (const entry of [...entries].sort((a,b) => Number(a.id)-Number(b.id))) {
    const recorded = entry.decisionRecord ? entry.grade : entry.analysis?.inspection_evidence?.final_grade ?? entry.analysis?.final_grade;
    const provisional = showGrade && recorded === "Ungraded" && entry.sourceIdentityVerified !== false && entry.frameMatches !== false
      ? globalThis.TambanProvisional?.read(entry.decisionRecord || entry,recorded) : null;
    const height = rowHeight + (provisional ? smallFont + line*3 : 0);
    const grade = showGrade && recorded ? ` · ${recorded}` : "";
    const text = `Fish #${entry.id}${grade} | ${surfaceBrightnessLabel(entry, source)}`;
    const primaryWidth = context.measureText(text).width;
    context.font = `600 ${smallFont}px system-ui`;
    const subtitleWidth = provisional ? context.measureText(provisional.label).width : 0;
    context.font = `600 ${font}px system-ui`;
    const width = Math.min(source.width, Math.max(primaryWidth,subtitleWidth)+line*6);
    const [left,top,right,bottom] = entry.bbox;
    const options = [[left,top-height], [left,bottom], [right-width,top-height], [right-width,bottom]];
    for (let y=0; y+height<=source.height; y+=height+line*2) for (let x=0; x+width<=source.width; x+=width+line*2) options.push([x,y]);
    let box = null;
    for (const [rawX,rawY] of options) {
      const option = {id:entry.id, text, height, provisional, x:Math.max(0,Math.min(source.width-width,rawX)), y:Math.max(0,Math.min(source.height-height,rawY)), width};
      if (!overlaps(option)) { box=option; break; }
    }
    if (!box) continue; // Numeric measurements remain visible in the monitor.
    placed.push(box);
    context.strokeStyle = entry.color; context.lineWidth = line;
    context.beginPath(); context.moveTo((left+right)/2,(top+bottom)/2); context.lineTo(box.x+width/2,box.y+height/2); context.stroke();
  }
  // Draw labels after every leader so no line can cross a label's text.
  for (const box of placed) {
    const entry = entries.find(item => item.id===box.id);
    const {height,provisional} = box;
    context.font = `600 ${font}px system-ui`;
    context.fillStyle = "#071d2b"; context.fillRect(box.x,box.y,box.width,height);
    context.fillStyle = entry.color; context.fillRect(box.x,box.y,line*2,height);
    context.fillStyle = "#fff"; context.fillText(box.text,box.x+line*4,box.y+font+line*2,box.width-line*6);
    if (provisional) {
      context.fillStyle = provisional.color;
      context.fillRect(box.x,box.y+rowHeight,box.width,height-rowHeight);
      context.font = `600 ${smallFont}px system-ui`;
      context.fillStyle = "#fff";
      context.fillText(provisional.label,box.x+line*4,box.y+height-line*2,box.width-line*6);
    }
  }
  context.restore(); return placed;
}
function surfaceFeatureExport(event) {
  const analysis = event.analysis || event.quality_analysis || {}, brightness = analysis.brightness || {}, damage = analysis.surface_damage || {};
  const candidates = Array.isArray(damage.candidates) ? damage.candidates : [];
  const record = {fish_id: event.track_id ?? event.id ?? event.fish_id ?? ""};
  for (const key of ["mean_brightness", "median_brightness", "brightness_std", "brightness_pixel_count", "brightness_mask_coverage"]) record[key] = brightness[key] ?? "";
  record.brightness_percentiles = JSON.stringify(brightness.brightness_percentiles || {});
  record.brightness_distribution = JSON.stringify(brightness.distribution || {});
  record.brightness_reliability = brightness.measurement_reliability || "unavailable";
  record.brightness_status = brightness.status || "unavailable";
  record.brightness_reason = brightness.reason || "Brightness was not recorded.";
  const oiliness = analysis.oiliness || {};
  record.oiliness_status = oiliness.status || "unavailable";
  for (const key of ["highlight_fraction_percent", "highlight_pixel_count", "analyzed_pixel_count", "mask_coverage"]) record[`oiliness_${key}`] = oiliness[key] ?? "";
  record.oiliness_reliability = oiliness.measurement_reliability || "unavailable";
  record.oiliness_reason = oiliness.reason || "Oiliness was not recorded; owned whole-fish mask required.";
  record.oiliness_thresholds = JSON.stringify(oiliness.thresholds || {});
  record.oiliness_raw_measurements = JSON.stringify(oiliness.raw_measurements || {});
  record.crack_detection_reliability = damage.detection_reliability || "unavailable";
  record.crack_candidates_omitted = damage.candidates_omitted ?? "";
  const review = damage.crack_review || {};
  const reviewFields = {crack_area_percent: "area_percent", crack_component_count: "component_count", crack_longest_span_percent: "longest_span_percent", crack_review_status: "status", crack_review_threshold_exceeded: "threshold_exceeded"};
  for (const [column, key] of Object.entries(reviewFields)) record[column] = review[key] ?? "";
  record.crack_review_status ||= damage.status === "deferred" ? "deferred" : "unavailable";
  record.crack_review_assessment = JSON.stringify(review);
  const fields = {crack_candidate_id: "candidate_id", crack_candidate_type: "candidate_type", crack_confidence: "confidence", crack_length: "estimated_length_px", crack_width: "median_width_px", crack_area: "area_px", crack_density: "crack_density", crack_aspect_ratio: "aspect_ratio", crack_skeleton_length: "skeleton_length_px", crack_owner_fish_id: "owner_fish_id", crack_validation_status: "validation_status", crack_exclusion_reason: "exclusion_reason"};
  for (const [column, key] of Object.entries(fields)) record[column] = JSON.stringify(candidates.map(candidate => candidate[key] ?? null));
  record.surface_raw_measurements = JSON.stringify({brightness: brightness.raw_measurements || {}, cracks: damage.raw_measurements || {}, candidates});
  record.surface_calibrated_measurements = JSON.stringify({brightness: brightness.calibrated_measurements ?? null, cracks: damage.calibrated_measurements ?? null});
  return record;
}
function surfaceEvidenceExportRows(events) {
  const fields = {crack_candidate_id: "candidate_id", crack_candidate_type: "candidate_type", crack_confidence: "confidence", crack_length: "estimated_length_px", crack_width: "median_width_px", crack_area: "area_px", crack_density: "crack_density", crack_aspect_ratio: "aspect_ratio", crack_skeleton_length: "skeleton_length_px", crack_owner_fish_id: "owner_fish_id", crack_validation_status: "validation_status", crack_exclusion_reason: "exclusion_reason"};
  return events.flatMap(event => {
    const analysis = event.analysis || event.quality_analysis || {};
    const base = surfaceFeatureExport(event), candidates = analysis.surface_damage?.candidates || [];
    if (globalThis.TambanProvisional) {
      base.original_ai_grade = aiFinalGrade(event);
      const info = globalThis.TambanProvisional.read(event,base.original_ai_grade);
      Object.assign(base,{provisional_grade:info?.grade || "", provisional_score:info?.score ?? "",
        provisional_support_percent:info?.percentValue ?? "", provisional_display:info?.label || "",
        primary_withholding_code:info?.code || "", primary_withholding_reason:info?.primary || "",
        additional_blocking_reasons:info?.additional.join(", ") || ""});
    }
    return (candidates.length ? candidates : [null]).map(candidate => {
      const record = {...base};
      for (const [column, key] of Object.entries(fields)) record[column] = candidate?.[key] ?? "";
      record.surface_raw_measurements = JSON.stringify({brightness: analysis.brightness?.raw_measurements || {}, cracks: analysis.surface_damage?.raw_measurements || {}});
      record.crack_candidate_evidence = JSON.stringify(candidate || {});
      record.crack_raw_measurements = JSON.stringify(candidate?.raw_measurements || {});
      record.crack_calibrated_measurements = JSON.stringify(candidate?.calibrated_measurements ?? null);
      record.frame_id = analysis.brightness?.frame_id ?? analysis.surface_damage?.frame_id ?? "";
      record.coordinate_space = analysis.surface_damage?.coordinate_space || "";
      record.crop_bounds = JSON.stringify(analysis.surface_damage?.crop_bounds || []);
      record.measurement_units = "brightness percent; length/width native pixels; area native pixels squared; density fraction";
      record.crack_confidence_kind = candidate?.confidence_kind || "heuristic_not_probability";
      return record;
    });
  });
}
function exportSurfaceEvidenceCsv() {
  const source = maskPreviewSource(uploadMaskPreview.data);
  if (!source || uploadMaskPreview.file !== selectedUpload) return;
  const entries = maskPreviewEntries(uploadMaskPreview.data);
  const completed = uploadMaskPreview.analysisFile === selectedUpload ? uploadMaskPreview.analysis : null;
  const records = surfaceEvidenceExportRows(completed?.analysis_mode === "video" ? completed.fish || [] : entries.map(entry => ({id: entry.id, analysis: entry.analysis})));
  if (!records.length) return;
  const headers = Object.keys(records[0]);
  const escape = value => { let text = String(value ?? ""); if (/^[\t\r\n]/.test(text) || /^[=+\-@]/.test(text.trimStart())) text = "'" + text; return `"${text.replaceAll('"', '""')}"`; };
  const csv = [headers.map(escape).join(","), ...records.map(row => headers.map(key => escape(row[key])).join(","))].join("\r\n");
  const url = URL.createObjectURL(new Blob(["\ufeff" + csv], {type: "text/csv;charset=utf-8"}));
  const link = document.createElement("a"); link.href = url; link.download = "fish-brightness-oiliness-crack-candidates.csv"; link.click(); URL.revokeObjectURL(url);
}
function drawBrightnessGrayscale(context, entries, source) {
  if (elements.brightnessView?.value !== "grayscale" || elements.maskPreviewCracks?.checked) return;
  context.fillStyle = "#000"; context.fillRect(0, 0, source.width, source.height);
  const cache = drawBrightnessGrayscale.cache ||= new WeakMap();
  for (const entry of entries) {
    const evidence = surfaceBrightnessEvidence(entry, source), record = evidence.record, bounds = record.crop_bounds;
    if (!evidence.available || !record.grayscale_image || !Array.isArray(bounds) || bounds.length !== 4 || !bounds.every(Number.isFinite) || bounds[0] < 0 || bounds[1] < 0 || bounds[2] > source.width || bounds[3] > source.height || bounds[2] <= bounds[0] || bounds[3] <= bounds[1]) continue;
    let stored = cache.get(record);
    if (!stored) {
      stored = {image: new Image(), ready: false}; cache.set(record, stored);
      const currentData = uploadMaskPreview.data;
      stored.image.onload = () => { stored.ready = true; if (uploadMaskPreview.data === currentData && uploadMaskPreview.file === selectedUpload) renderMaskPreview(); };
      stored.image.src = record.grayscale_image;
    }
    if (stored.ready) { context.imageSmoothingEnabled = false; context.drawImage(stored.image, bounds[0], bounds[1], bounds[2]-bounds[0], bounds[3]-bounds[1]); }
  }
}
function drawSurfaceBinaryPixels(context, entry, source, color = "#fff", feature = "surface_damage") {
  const damage = entry.analysis?.[feature] || {}, mask = damage.binary_mask, bounds = damage.crop_bounds;
  if (inspectionEvidenceScope(damage, entry, source) || damage.coordinate_space !== "crop_local_native_pixels" || mask?.encoding !== "row_runs" || !Array.isArray(mask.runs) || !Array.isArray(mask.shape) || !Array.isArray(bounds) || bounds.length !== 4 || !bounds.every(Number.isInteger)) return;
  const [left, top, right, bottom] = bounds, [height, width] = mask.shape;
  if (left < 0 || top < 0 || right > source.width || bottom > source.height || right-left !== width || bottom-top !== height || width <= 0 || height <= 0) return;
  const valid = run => Array.isArray(run) && run.length === 3 && run.every(Number.isInteger) && run[0] >= 0 && run[0] < height && run[1] >= 0 && run[2] > 0 && run[1]+run[2] <= width;
  if (!mask.runs.every(valid)) return;
  const sx = context.canvas.width/source.width, sy = context.canvas.height/source.height;
  context.save(); context.setTransform(1, 0, 0, 1, 0, 0); context.fillStyle = color;
  for (const [row, start, length] of mask.runs) {
    const x = Math.floor((left+start)*sx), y = Math.floor((top+row)*sy);
    context.fillRect(x, y, Math.max(1, Math.ceil((left+start+length)*sx)-x), Math.max(1, Math.ceil((top+row+1)*sy)-y));
  }
  context.restore();
}
function renderSurfaceVisualization(context, entries, source, line, font) {
  const cracks = elements.maskPreviewCracks?.checked === true;
  const pixelInspection = entries.some(entry => entry.analysis?.inspection_evidence?.crack?.calculated);
  const oiliness = !cracks && elements.brightnessView?.value === "oiliness";
  const color = !cracks && elements.brightnessView?.value === "color";
  const comparing = cracks || globalThis.ViewerUI?.comparing() === true;
  const overlay = elements.crackRedOverlay?.checked === true;
  elements.crackOriginalFigure?.classList.toggle("hidden", !comparing);
  elements.surfaceComparison?.classList.toggle("is-comparing", comparing);
  const comparisonCaption = globalThis.document?.getElementById?.("media-comparison-caption");
  if (comparisonCaption) comparisonCaption.textContent = cracks ? "Original · candidate outlines" : "Original image";
  if (elements.surfaceCaption) elements.surfaceCaption.textContent = cracks ? overlay ? "Red localized crack candidates · original image" : "Binary crack candidates · white pixels on black" : oiliness ? "Oiliness · cyan surface highlights on the original image" : elements.brightnessView?.value === "grayscale" ? "Owned fish brightness · 0% black to 100% white" : "Inspection image · measured brightness per fish";
  if (oiliness) {
    context.drawImage(uploadMaskPreview.image, 0, 0, source.width, source.height);
    context.save(); context.globalAlpha = .75;
    for (const entry of entries) if (surfaceOilinessEvidence(entry, source).available) drawSurfaceBinaryPixels(context, entry, source, "#00e5ff", "oiliness");
    context.restore();
    drawSurfaceBrightnessLabels(context, entries, source, line, font);
  }
  if (color) {
    let painted = false;
    context.save();
    context.globalAlpha = .55;
    for (const entry of entries) {
      const record = entry.analysis?.inspection_evidence?.color;
      if (!record?.calculated || inspectionEvidenceScope(record, entry, source)) continue;
      for (const [key, shade] of [["yellow", "#ffd94d"], ["brown", "#ba7840"], ["specular", "#59e5ff"]]) {
        const binaryMask = record.masks?.[key];
        if (!binaryMask?.runs?.length) continue;
        const layer = {...record, coordinate_space: "crop_local_native_pixels", binary_mask: binaryMask};
        drawSurfaceBinaryPixels(context, {...entry, analysis: {hsvLayer: layer}}, source, shade, "hsvLayer");
        painted = true;
      }
    }
    context.restore();
    if (elements.surfaceCaption) elements.surfaceCaption.textContent = painted
      ? "HSV regions · yellowing, browning and cyan highlights" : "No source-matched HSV regions recorded";
  }
  if (cracks) {
    if (!overlay) { context.fillStyle = "#000"; context.fillRect(0, 0, source.width, source.height); }
    else {
      context.save(); if (pixelInspection) context.filter = "grayscale(1)";
      context.drawImage(uploadMaskPreview.image, 0, 0, source.width, source.height); context.restore();
    }
    context.save(); context.globalAlpha = overlay ? .7 : 1;
    let hasBodyReview = false;
    for (const entry of entries) {
      const damage = entry.analysis?.surface_damage;
      if (!damage?.linear_crack_mask && !damage?.body_openings?.binary_mask) {
        drawSurfaceBinaryPixels(context, entry, source, overlay ? "#ff2020" : "#fff");
        continue;
      }
      // The general damage mask also contains shadows and irregular patches.
      // Draw only the two review layers in the crack view.
      const lines = damage.linear_crack_mask || (damage.crack_review ? damage.binary_mask : null);
      for (const [mask, color] of [[lines, "#ff2020"], [damage.body_openings?.binary_mask, "#ffb529"]]) {
        if (!mask?.runs?.length) continue;
        const layer = {...damage, binary_mask: mask};
        drawSurfaceBinaryPixels(context, {...entry, analysis: {surface_damage: layer}}, source, overlay ? color : "#fff");
      }
      hasBodyReview = true;
    }
    if (hasBodyReview && elements.surfaceCaption) elements.surfaceCaption.textContent = overlay
      ? "Red lines and orange dark body patches · cause unverified"
      : "White pixels show line candidates and dark body patches for review";
    context.restore();
  }
  if (!comparing) return;
  const original = elements.crackOriginalCanvas;
  if (!original) return;
  original.width = context.canvas.width; original.height = context.canvas.height;
  const comparison = original.getContext("2d"); comparison.setTransform(original.width/source.width, 0, 0, original.height/source.height, 0, 0);
  comparison.drawImage(uploadMaskPreview.image, 0, 0, source.width, source.height);
  if (cracks) for (const entry of entries) drawInspectionCracks(comparison, crackOverlayEvidence(entry, source), line, font, uploadMaskPreview.selectedCrack);
}
function renderSurfaceFeatureMonitor(entries, source, container = elements.surfaceFeatureMonitor) {
  if (!container) return;
  container.replaceChildren();
  if (container === elements.surfaceFeatureMonitor) elements.surfaceExport?.classList[entries.length ? "remove" : "add"]("hidden");
  const metric = (value, suffix = "") => typeof value === "number" && Number.isFinite(value) ? `${value.toFixed(2)}${suffix}` : "Unavailable";
  for (const entry of entries) {
    const evidence = surfaceBrightnessEvidence(entry, source), brightness = evidence.available ? evidence.record : {};
    const oilEvidence = surfaceOilinessEvidence(entry, source), oiliness = oilEvidence.available ? oilEvidence.record : {};
    const rawDamage = entry.analysis?.surface_damage || {}, damage = inspectionEvidenceScope(rawDamage, entry, source) ? {} : rawDamage;
    const article = Object.assign(document.createElement("article"), {className: "surface-feature-card"});
    article.dataset.fishId = String(entry.id);
    article.classList.toggle("is-selected", String(entry.id) === elements.maskPreviewFish?.value);
    const select = Object.assign(document.createElement("button"), {type: "button", className: "button quiet", textContent: `Fish #${entry.id} | ${surfaceBrightnessLabel(entry, source)}`});
    select.addEventListener("click", () => selectInspectionFish(entry.id, {revealCard: true})); article.append(select);
    const rows = [["Mean brightness", metric(brightness.mean_brightness, "%")], ["Median brightness", metric(brightness.median_brightness, "%")], ["Brightness variation (SD)", metric(brightness.brightness_std, " percentage points")], ["Owned / complete mask", brightness.brightness_mask_coverage == null ? "Unavailable" : `${(100*brightness.brightness_mask_coverage).toFixed(1)}% · ${brightness.brightness_pixel_count} pixels`], ["Measurement reliability", brightness.measurement_reliability || evidence.reason]];
    const addRows = values => { const dl = document.createElement("dl"); for (const [label, value] of values) { const row = document.createElement("div"); row.append(Object.assign(document.createElement("dt"), {textContent: label}), Object.assign(document.createElement("dd"), {textContent: String(value)})); dl.append(row); } article.append(dl); };
    addRows(rows);
    if (brightness.distribution?.counts?.length) {
      const histogram = Object.assign(document.createElement("div"), {className: "surface-histogram"}); histogram.setAttribute("role", "img");
      histogram.setAttribute("aria-label", `Brightness distribution from 0 to 100 percent: ${brightness.distribution.counts.map((count, i) => `${brightness.distribution.bin_edges[i]} to ${brightness.distribution.bin_edges[i+1]} percent: ${count} pixels`).join("; ")}`);
      const peak = Math.max(1, ...brightness.distribution.counts);
      brightness.distribution.counts.forEach((count, i) => { const bar = document.createElement("i"); bar.style.height = `${count/peak*100}%`; bar.title = `${brightness.distribution.bin_edges[i]}–${brightness.distribution.bin_edges[i+1]}%: ${count} pixels`; histogram.append(bar); }); article.append(histogram);
      article.append(Object.assign(document.createElement("p"), {className: "surface-feature-note", textContent: `Distribution: 0% → 100%. P5 ${metric(brightness.brightness_percentiles?.p5, "%")} · P50 ${metric(brightness.brightness_percentiles?.p50, "%")} · P95 ${metric(brightness.brightness_percentiles?.p95, "%")}. Low/moderate/high thresholds are not calibrated.`}));
    }
    article.append(Object.assign(document.createElement("h4"), {textContent: "Oiliness · surface shine"}));
    addRows([["Highlighted surface", metric(oiliness.highlight_fraction_percent, "%")], ["Highlight / analyzed pixels", oilEvidence.available ? `${oiliness.highlight_pixel_count} / ${oiliness.analyzed_pixel_count}` : "Unavailable"], ["Shine mask coverage", oiliness.mask_coverage == null ? "Unavailable" : metric(100*oiliness.mask_coverage, "%")], ["Shine measurement reliability", oiliness.measurement_reliability || oilEvidence.reason]]);
    article.append(Object.assign(document.createElement("p"), {className: "surface-feature-note", textContent: oilEvidence.available ? "Bright, low-saturation pixels on the owned fish mask. Lighting, moisture and pale scales affect this visual oiliness proxy; it does not measure oil content or change the grade. Choose Oiliness in Surface view to inspect the cyan highlights." : oilEvidence.reason}));
    article.append(Object.assign(document.createElement("h4"), {textContent: "Crack Detection"}));
    if (damage.body_openings) {
      const patches = damage.body_openings;
      addRows([["Large dark body patches", patches.status === "unavailable" ? "Unavailable" : patches.candidates.length],
        ["Belly review", patches.reason]]);
    }
    addRows([["Confirmed candidates", damage.confirmed_count ?? "Unavailable"], ["Suspected candidates (all types)", damage.suspected_count ?? "Unavailable"], ["Split-like / uncertain", damage.suspected_crack_count == null ? "Unavailable" : `${damage.suspected_crack_count} / ${damage.uncertain_count}`], ["Rejected false-positive hypotheses", damage.rejected_count ?? "Unavailable"], ["Candidate skeleton length", metric(damage.total_crack_length_px, " px")], ["Crack-candidate area", metric(damage.crack_area_px, " px²")], ["Crack density (owned surface)", damage.crack_density == null ? "Unavailable" : metric(damage.crack_density*100, "%")], ["Detection reliability", damage.detection_reliability || "unavailable"]]);
    if (damage.structure_counts) {
      const counts = damage.structure_counts;
      addRows([["Open split patterns", counts.split_like], ["Uniform lines", counts.line_only],
        ["Inconclusive shapes", counts.inconclusive], ["Interpretation", "Uniform lines can be natural markings. Confirm damage on the original fish."]]);
    }
    const review = damage.crack_review || {}, thresholds = review.thresholds || {};
    const reviewLabels = {threshold_exceeded: "Review threshold met", below_threshold: "Below review thresholds", no_candidates: "No retained split candidates", unavailable: "Unavailable", limited_evidence: "Limited evidence; review the original"};
    const areaCalculation = typeof damage.crack_area_px === "number" && Number.isFinite(damage.crack_area_px) && typeof damage.foreground_pixel_count === "number" && damage.foreground_pixel_count > 0 && typeof review.area_percent === "number" && Number.isFinite(review.area_percent)
      ? `${damage.crack_area_px} / ${damage.foreground_pixel_count} owned fish pixels × 100 = ${metric(review.area_percent, "%")}` : "Unavailable";
    const spanCalculation = typeof review.longest_span_px === "number" && Number.isFinite(review.longest_span_px) && typeof review.fish_axis_length_px === "number" && Number.isFinite(review.fish_axis_length_px) && review.fish_axis_length_px > 0 && typeof review.longest_span_percent === "number" && Number.isFinite(review.longest_span_percent)
      ? `${metric(review.longest_span_px, " px")} / ${metric(review.fish_axis_length_px, " px")} visible fish length × 100 = ${metric(review.longest_span_percent, "%")}` : "Unavailable";
    addRows([["Review threshold result", reviewLabels[review.status] || "Unavailable; threshold assessment was not recorded"], ["Distinct connected split regions", review.component_count ?? "Unavailable"], ["Affected surface calculation", areaCalculation], ["Area review threshold", metric(thresholds.area_percent, "%")], ["Longest split span calculation", spanCalculation], ["Split-span review threshold", metric(thresholds.span_percent, "% of visible fish length")]]);
    article.append(Object.assign(document.createElement("p"), {className: "surface-feature-note", textContent: `${review.reason || "No crack amount threshold assessment is available for this observation."} Review is flagged when affected area meets its threshold OR the longest connected split span meets its threshold. These are engineering review thresholds, not validated severity or grading cutoffs.`}));
    article.append(Object.assign(document.createElement("p"), {className: "surface-feature-note", textContent: `${damage.reason || "No matching crack evidence."} Length, area and density describe unvalidated split-like pixels. Rejected hypotheses are not measured ground-truth false positives. No automatic grading contribution.`}));
    container.append(article);
  }
}
function renderFeatureCoverage(data, source) {
  const container = elements.featureCoverage;
  if (!container) return;
  container.replaceChildren();
  const completed = uploadMaskPreview.analysisFile === selectedUpload ? uploadMaskPreview.analysis : null;
  if (data && data === uploadMaskPreview.data && completed?.analysis_mode === "video") { data = completed; source = null; }
  const fish = Array.isArray(data?.fish) ? data.fish : [];
  container.classList.toggle("hidden", !fish.length);
  if (!fish.length) return;
  const entries = fish.map(item => inspectionFishEvidenceEntry(item));
  const finite = value => typeof value === "number" && Number.isFinite(value);
  const recordedForFish = (entry, record) => record.frame_id != null && String(record.source_parent_id ?? record.parent_track_id) === String(entry.sourceIdNamespace ? entry.sourceParentId : entry.id);
  const measured = (entry, key, metric) => {
    const record = entry.analysis?.[key] || {}, value = record[metric];
    return (source ? !inspectionEvidenceScope(record, entry, source) : recordedForFish(entry, record)) && record.status === "measured" && finite(value) && value >= 0 && value <= 100;
  };
  const rows = ["Head", "Body", "Tail"].map(region => [region, "Observed", entries.filter(entry => partFor(entry, region).present === true).length]);
  rows.push(["Brightness", "Measured", entries.filter(entry => measured(entry, "brightness", "mean_brightness")).length]);
  rows.push(["Oiliness (shine proxy)", "Measured", entries.filter(entry => measured(entry, "oiliness", "highlight_fraction_percent")).length]);
  rows.push(["Cracks", "Assessed", entries.filter(entry => {
    const damage = entry.analysis?.surface_damage || {};
    return (source ? !inspectionEvidenceScope(damage, entry, source) : recordedForFish(entry, damage)) && ["not_detected", "suspected", "validated"].includes(damage.status) && finite(damage.foreground_pixel_count) && damage.foreground_pixel_count > 0;
  }).length]);
  const video = data.analysis_mode === "video";
  container.append(Object.assign(document.createElement("h3"), {textContent: `Feature coverage · ${fish.length} ${video ? "tracked" : "detected"} fish`}));
  const table = document.createElement("table"), head = document.createElement("thead"), header = document.createElement("tr");
  for (const label of ["Feature", "Result", "Measured / observed / assessed", "Unavailable / not observed", "Total fish"]) { const cell = document.createElement("th"); cell.scope = "col"; cell.textContent = label; header.append(cell); }
  head.append(header); table.append(head);
  const body = document.createElement("tbody");
  for (const [feature, result, count] of rows) {
    const row = document.createElement("tr");
    for (const value of [feature, result, count, fish.length-count, fish.length]) row.append(Object.assign(document.createElement("td"), {textContent: String(value)}));
    body.append(row);
  }
  table.append(body); container.append(table);
  container.append(Object.assign(document.createElement("p"), {className: "surface-feature-note", textContent: "Every fish is included in each total. Unavailable measurements stay visible and are not treated as zero. Crack assessment counts fish checked, including those with no retained candidates. " + (video ? "Totals cover all video tracks using their saved observations. The image and surface cards show one recorded frame; open a fish's Image Features and Measurements in the grouped results for its saved features." : "Highlighting a fish changes the image view; these totals and cards cover all fish.")}));
}
function crackOverlayEvidence(entry, source) {
  const analysis = entry.analysis || {};
  const bodyFeature = analysis.body_feature_measurements?.features?.crack;
  const wholeFeature = analysis.whole_fish_feature_measurements?.features?.crack;
  const selectedFeature = wholeFeature || bodyFeature;
  const damage = (wholeFeature ? analysis.whole_fish_surface_damage
    : bodyFeature ? analysis.body_surface_damage : analysis.surface_damage) || {};
  // The native line evidence and the Body review can have different crop
  // origins. Project the latter only from its own source-bound observation.
  function withBodyPatches(result) {
    const surface = analysis.surface_damage, review = surface?.body_openings;
    if (review?.status !== "review_required" || !Array.isArray(review.candidates)
        || surface.coordinate_space !== "crop_local_native_pixels"
        || inspectionEvidenceScope(surface, entry, source)) return result;
    const crop = surface.crop_bounds;
    if (!Array.isArray(crop) || crop.length !== 4 || !crop.every(Number.isInteger)) return result;
    const [left, top, right, bottom] = crop;
    if (left < 0 || top < 0 || right > source.width || bottom > source.height) return result;
    const owner = surface.source_parent_id ?? surface.parent_track_id;
    const startIndex = (result.candidates.at(-1)?.index ?? -1) + 1;
    for (const [i, patch] of review.candidates.slice(0, 256).entries()) {
      if (!patch) continue;
      const {x, y, width, height} = patch;
      if (![x,y,width,height].every(Number.isInteger) || x < 0 || y < 0 || width <= 0 || height <= 0
          || left+x+width > right || top+y+height > bottom) continue;
      result.candidates.push({id: `${entry.id}:patch:${i}`, index: startIndex + i,
        bbox: [left+x, top+y, left+x+width, top+y+height], contours: [],
        location: {...patch, owner_fish_id: owner}, status: "Estimated", severity: "Unassessed",
        classification: "dark_body_patch", validation: "unverified", outline: "Dark patch bounds",
        reason: review.reason || "Review the original fish for a possible opening."});
    }
    if (result.candidates.length && result.calculated === false) {
      result.calculated = true;
      result.reason = review.reason;
    }
    return result;
  }
  const unavailable = reason => withBodyPatches({candidates: [], reason, damage, calculated: false});
  if (selectedFeature?.measurement_reliable === false) {
    return unavailable(String(selectedFeature.measurement_reason || "Surface measurement unavailable").replaceAll("_", " "));
  }
  const scope = inspectionEvidenceScope(damage, entry, source);
  if (scope) return unavailable(scope);
  if (!["suspected", "validated"].includes(damage.status) && !Array.isArray(damage.candidates)) return unavailable(damage.reason || (Array.isArray(damage.reasons) ? damage.reasons.join("; ") : "") || "No reliable crack evidence was recorded.");
  const finite = value => typeof value === "number" && Number.isFinite(value);
  const bounds = damage.crop_bounds;
  const cropValid = Array.isArray(bounds) && bounds.length === 4 && bounds.every(finite) && bounds[0] >= 0 && bounds[1] >= 0 && bounds[2] > bounds[0] && bounds[3] > bounds[1] && bounds[2] <= source.width && bounds[3] <= source.height;
  const local = damage.coordinate_space === "crop_local_native_pixels";
  if (damage.coordinate_space !== "original_frame" && !(local && cropValid)) return unavailable("Native crack coordinate provenance or crop bounds were not recorded.");
  if (damage.coordinate_space === "original_frame" && bounds != null && !cropValid) return unavailable("Recorded crack crop bounds disagree with the original image.");
  const offset = local ? bounds.slice(0, 2) : [0, 0];
  const provenance = damage.validation_provenance;
  const reviewed = Boolean(typeof provenance === "string" ? provenance.trim() : provenance && typeof provenance === "object" && Object.keys(provenance).length);
  const validated = damage.validation_status === "validated" && damage.mask_validated_for_cracks === true && reviewed;
  const candidates = (Array.isArray(damage.candidates) ? damage.candidates : Array.isArray(damage.locations) ? damage.locations : []).slice(0, 256).flatMap((location, index) => {
    if (!location || ![location.x, location.y, location.width, location.height].every(finite) || location.x < 0 || location.y < 0 || location.width <= 0 || location.height <= 0) return [];
    if (location.owner_fish_id != null && String(location.owner_fish_id) !== String(entry.sourceIdNamespace ? entry.sourceParentId : entry.id)) return [];
    const bbox = [location.x + offset[0], location.y + offset[1], location.x + offset[0] + location.width, location.y + offset[1] + location.height];
    if (bbox[2] > source.width || bbox[3] > source.height || (cropValid && (bbox[0] < bounds[0] || bbox[1] < bounds[1] || bbox[2] > bounds[2] || bbox[3] > bounds[3]))) return [];
    const point = p => Array.isArray(p) && p.length === 2 && p.every(finite) && p[0] + offset[0] >= bbox[0] && p[1] + offset[1] >= bbox[1] && p[0] + offset[0] <= bbox[2] && p[1] + offset[1] <= bbox[3];
    const contours = (Array.isArray(location.contours) ? location.contours : []).slice(0, 64).filter(polygon => Array.isArray(polygon) && polygon.length >= 3 && polygon.length <= 4096 && polygon.every(point)).map(polygon => polygon.map(p => [p[0] + offset[0], p[1] + offset[1]]));
    const severity = validated && location.severity_validated === true && ["minor", "moderate", "major"].includes(location.severity) ? location.severity : "Unassessed";
    const shape = validated || location.accepted === false ? null : location.crack_structure?.finding;
    const dismissed = ["diffuse_band","closed_contour"].includes(shape);
    const type = location.validation_status === "rejected" ? location.candidate_type :
      shape || location.candidate_type;
    return [{id: `${entry.id}:${index}`, index, bbox, contours, location, status: validated ? "Validated" : "Estimated", severity,
      classification: type || "uncertain_defect", validation: dismissed ? "rejected" : location.validation_status || "unvalidated",
      outline: contours.length ? "Detected support outline" : "Recorded candidate bounds", reason: damage.reason || damage.severity_reason || "Surface discontinuity candidate; cause requires review."}];
  });
  return withBodyPatches({candidates, reason: candidates.length ? "Recorded surface-discontinuity candidates; review does not establish a biological fracture." : "No source-matched native crack locations were recorded.", damage});
}
function drawInspectionMeasurements(context, evidence, source, line) {
  const colors = {length: "#d9ff88", maximum: "#65e6ff", representative: "#ffc6ff"};
  for (const measurement of evidence.lines) {
    context.save();
    context.globalAlpha = 1;
    context.lineWidth = line * 1.3;
    context.strokeStyle = colors[measurement.key];
    context.setLineDash(evidence.status === "Validated" ? [] : [line * 4, line * 2]);
    context.beginPath();
    measurement.points.forEach((point, index) => index ? context.lineTo(...point) : context.moveTo(...point));
    context.stroke();
    context.setLineDash([]);
    for (const point of [measurement.points[0], measurement.points.at(-1)]) {
      if (typeof context.arc !== "function") continue;
      context.beginPath();
      context.arc(...point, line * 1.8, 0, Math.PI * 2);
      context.stroke();
    }
    context.restore();
  }
}
function crackCandidateAtPoint(candidates, x, y, tolerance = 0) {
  const contains = polygon => {
    let inside = false;
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const [a, b] = [polygon[i], polygon[j]], dx = b[0] - a[0], dy = b[1] - a[1];
      const fraction = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1)));
      if (Math.hypot(x - a[0] - fraction * dx, y - a[1] - fraction * dy) <= tolerance) return true;
      if ((a[1] > y) !== (b[1] > y) && x < dx * (y - a[1]) / (dy || 1) + a[0]) inside = !inside;
    }
    return inside;
  };
  return candidates.filter(candidate => candidate.contours.length ? candidate.contours.some(contains) : x >= candidate.bbox[0] - tolerance && x <= candidate.bbox[2] + tolerance && y >= candidate.bbox[1] - tolerance && y <= candidate.bbox[3] + tolerance)
    .sort((a, b) => (a.bbox[2] - a.bbox[0]) * (a.bbox[3] - a.bbox[1]) - (b.bbox[2] - b.bbox[0]) * (b.bbox[3] - b.bbox[1]))[0] || null;
}
function drawInspectionCracks(context, evidence, line, font, selectedId = null) {
  for (const candidate of evidence.candidates) {
    if (candidate.validation === "rejected" && !elements.crackRejections?.checked && candidate.id !== selectedId) continue;
    const color = candidate.validation === "rejected" ? "#9baebd" : candidate.classification === "dark_body_patch" ? "#ffb529"
      : ["line_only", "inconclusive", "uncertain_defect"].includes(candidate.classification) ? "#ffda65" : "#ff536b";
    context.save(); context.globalAlpha = 1; context.strokeStyle = "#071d2b"; context.lineWidth = line * 3;
    const outline = () => { if (candidate.contours.length) { maskPreviewPolygons(context, candidate.contours); context.stroke(); } else { const [left, top, right, bottom] = candidate.bbox; context.strokeRect(left, top, right - left, bottom - top); } };
    if (candidate.contours.length) outline(); context.strokeStyle = color; context.lineWidth = candidate.id === selectedId ? line * 1.8 : line;
    context.setLineDash(candidate.status === "Validated" ? [] : [line * 2, line * 2]); outline(); context.setLineDash([]);
    if (candidate.classification === "dark_body_patch" && candidate.id !== selectedId) {
      context.restore();
      continue;
    }
    context.font = `600 ${font * .7}px system-ui`; context.fillStyle = color;
    const confidence = typeof candidate.location.confidence === "number" ? ` · strength ${candidate.location.confidence.toFixed(2)}` : "";
    context.fillText(`#${candidate.index + 1} · ${String(candidate.classification || "uncertain defect").replaceAll("_", " ")} · ${candidate.validation || candidate.status}${confidence}`, candidate.bbox[0] + line, Math.max(font, candidate.bbox[1] - line * 2)); context.restore();
  }
}
function inspectionEvidenceNumber(value, status, unit = "px") {
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? `${Number(value.toFixed(4))}${unit ? ` ${unit}` : ""} · ${status}` : "Unavailable";
}
function showCrackCandidate(entry, candidate, source) {
  uploadMaskPreview.selectedCrack = candidate.id;
  if (elements.maskPreviewFish) elements.maskPreviewFish.value = String(entry.id);
  renderMaskPreview();
  const panel = elements.maskPreviewCrackDetails;
  if (!panel) return;
  globalThis.ViewerUI?.showMediaSurface?.();
  panel.replaceChildren(); panel.classList.remove("hidden");
  const heading = document.createElement("h4"); heading.textContent = `Fish #${entry.id} · Crack candidate ${candidate.index + 1}`;
  const location = candidate.location, [left, top, right, bottom] = candidate.bbox;
  const rows = [
    ["Classification", String(candidate.classification || "uncertain_defect").replaceAll("_", " ")],
    ["Candidate validation", candidate.validation || "unvalidated"],
    ...(candidate.classification === "dark_body_patch" ? [
      ["Position", location.near_body_margin ? "Near body margin · ventral side unverified" : "Body interior"],
      ["Median gray level", location.median_gray_255 ?? "Unavailable"],
      ["Contrast with surrounding body", location.surrounding_contrast_255 ?? "Unavailable"],
      ["Sharp rim", Number.isFinite(location.sharp_rim_fraction) ? `${(100*location.sharp_rim_fraction).toFixed(1)}%` : "Unavailable"],
    ] : []),
    ...(location.crack_structure ? [
      ["Shape evidence", String(location.crack_structure.reason || "inconclusive").replaceAll("_", " ")],
      ["Sharp edges on both sides", Number.isFinite(location.crack_structure.paired_edge_fraction)
        ? `${(location.crack_structure.paired_edge_fraction*100).toFixed(1)}% of ${location.crack_structure.profile_count} owned cross-sections` : "Unavailable"],
    ] : []),
    ["Fish owner", location.owner_fish_id == null ? "Unassigned / uncertain" : `Source Fish #${location.owner_fish_id}`],
    ["Confidence / reliability", typeof location.confidence === "number" ? `${location.confidence.toFixed(3)} heuristic strength; not a calibrated probability` : "Unavailable"],
    ["Location", `Original image (${Number(left.toFixed(2))}, ${Number(top.toFixed(2))}) to (${Number(right.toFixed(2))}, ${Number(bottom.toFixed(2))}) px; frame ${source.frameId}`],
    ["Estimated size", `${Number((right - left).toFixed(2))} × ${Number((bottom - top).toFixed(2))} px candidate bounds`],
    ["Length method", location.length_method || "Unvalidated image support extent"],
    ["Skeleton support extent", inspectionEvidenceNumber(location.skeleton_length_px, "Estimated")],
    ["Median width", inspectionEvidenceNumber(location.median_width_px, "Estimated")],
    ["Candidate area", inspectionEvidenceNumber(location.area_px, "Estimated", "px²")],
    ["Aspect / continuity", `${location.aspect_ratio ?? "Unavailable"} / ${location.continuity ?? "Unavailable"}`],
    ["Contrast / two-sided support", `${location.original_rgb_contrast_255 ?? "Unavailable"} (0–255) / ${location.original_rgb_support_fraction ?? "Unavailable"}`],
    ["Exclusion or review reason", location.exclusion_reason || (location.crack_structure?.reason || "Independent confirmation required").replaceAll("_", " ")],
    ["Severity", candidate.severity], ["Validation", candidate.status === "Validated" ? "Validated with recorded provenance" : "Estimated candidate; not validated as a crack"],
    ["Outline", candidate.outline], ["Interpretation", candidate.reason],
  ];
  panel.append(heading); const list = document.createElement("dl");
  rows.forEach(([label, value]) => { const row = document.createElement("div"); row.append(Object.assign(document.createElement("dt"), {textContent: label}), Object.assign(document.createElement("dd"), {textContent: value})); list.append(row); }); panel.append(list);
}
function overlayPreviewFeedback(entries, source) {
  const measurements = elements.maskPreviewMeasurements?.checked === true;
  const cracks = elements.maskPreviewCracks?.checked === true;
  if (!measurements && !cracks) return "";
  const summarize = rows => rows.slice(0, 3).map(([id, reason]) => `Fish #${id}: ${reason}`).join(" ") + (rows.length > 3 ? ` ${rows.length - 3} more fish have unavailable evidence; see the per-fish details below the image.` : "");
  const messages = [];
  if (!source || !entries.length) {
    if (measurements) messages.push("Measurements unavailable: no matching recorded fish geometry is ready for the selected image and Fish ID.");
    if (cracks) messages.push("Crack overlay unavailable: no matching recorded crack locations are ready for the selected image and Fish ID. This does not establish absence of cracks.");
    return messages.join(" ");
  }
  if (measurements) {
    const evidence = entries.map(entry => ({entry, result: measurementOverlayEvidence(entry, source)}));
    const count = evidence.reduce((total, item) => total + item.result.lines.length, 0), shown = evidence.filter(item => item.result.lines.length).length;
    const missing = evidence.filter(item => !item.result.lines.length).map(({entry, result}) => [entry.id, result.reason]);
    messages.push(count ? `Measurements: showing ${count} supported line${count === 1 ? "" : "s"} on ${shown} fish. Estimated lines are not independently validated; check the individual analyzer for scope and reliability.` : "Measurement overlay unavailable: no source-matched endpoints for this view. Any calculated visible measurements remain in the individual analyzer.");
    if (missing.length) messages.push(summarize(missing));
    if (evidence.some(({result}) => Object.keys(result.geometry).length && !result.geometry.candidate_visualization && !result.geometry.visualization)) messages.push("This result has no recorded measurement endpoints. After the updated backend is running, run analysis once to record them; checkbox changes never rerun models.");
  }
  if (cracks) {
    const evidence = entries.map(entry => ({entry, result: crackOverlayEvidence(entry, source)}));
    const count = evidence.reduce((total, item) => total + item.result.candidates.length, 0);
    const missing = evidence.filter(item => !item.result.candidates.length).map(({entry, result}) => [entry.id, result.reason]);
    messages.push(count ? `Cracks: showing ${count} recorded candidate${count === 1 ? "" : "s"}. Click an outline to inspect its validation and severity.` : "Crack overlay unavailable: no reliable candidate locations were recorded for this selection.");
    if (missing.length) messages.push(summarize(missing));
    messages.push("No reliable crack evidence does not establish absence of cracks.");
  }
  return messages.join(" ");
}
function renderMaskOverlayFeedback(entries, source) {
  const status = elements.maskPreviewOverlayStatus;
  if (!status) return;
  const message = overlayPreviewFeedback(entries, source);
  status.textContent = message; status.classList[message ? "remove" : "add"]("hidden");
}
function renderMaskInspectionEvidence(entries, source) {
  const container = elements.maskPreviewEvidence;
  if (!container) return;
  const open = new Set([...container.querySelectorAll("details[open]")].map(item => item.dataset.fishId));
  container.replaceChildren();
  for (const entry of entries) {
    const geometry = measurementOverlayEvidence(entry, source), cracks = crackOverlayEvidence(entry, source), width = entry.analysis.body_width || {};
    const details = document.createElement("details"); details.dataset.fishId = String(entry.id); details.open = entries.length === 1 || open.has(String(entry.id));
    const summary = document.createElement("summary"); summary.textContent = `Fish #${entry.id} · Geometry: ${geometry.status} · ${cracks.candidates.length ? `${cracks.candidates.length} crack candidate(s)` : "Crack evidence: Unavailable"}`; details.append(summary);
    const addSection = (title, rows) => { const section = document.createElement("section"), heading = document.createElement("h4"), list = document.createElement("dl"); heading.textContent = title; section.append(heading, list); rows.forEach(([label, value]) => { const row = document.createElement("div"); row.append(Object.assign(document.createElement("dt"), {textContent: label}), Object.assign(document.createElement("dd"), {textContent: value})); list.append(row); }); details.append(section); return section; };
    const valueStatus = geometry.status === "Validated" ? "Validated" : "Estimated";
    const hasValue = Object.values(geometry.values).some(value => typeof value === "number" && Number.isFinite(value));
    const metric = (key, lineKey, unit = "px") => inspectionEvidenceNumber(geometry.values[key], geometry.lines.some(row => row.key === lineKey) ? valueStatus : "Estimated diagnostic; overlay unavailable", unit);
    addSection("Geometry", [
      ["Length", metric("fish_length_px", "length")],
      ["Maximum Body width", metric("max_body_width_px", "maximum")],
      ["Representative Body width (central median)", metric("representative_body_width_px", "representative")],
      ["Width / length", metric("relative_width_ratio", "maximum", "")],
      ["Abnormal width", width.abnormality_status || width.width_abnormality || "Unavailable: normal reference not calibrated"],
      ["Overlay reliability", `${geometry.status}: ${geometry.reason}`],
      ["Value reliability", hasValue && geometry.status === "Unavailable" ? "Estimated numeric diagnostics only; placement or ownership is unreliable. No measurement lines are drawn." : geometry.status],
      ["Representative line", geometry.lines.some(row => row.key === "representative") ? "Closest measured central section; its width may differ from the central median." : "Unavailable: no supported section endpoints"],
      ["Contributed to grading", geometry.geometry.used_for_grading === true || width.score_contributed === true ? "Yes; recorded geometry/width contribution" : "No recorded geometry/width contribution"],
    ]);
    const structural = entry.analysis.feature_fusion?.structural || {};
    const structuralContribution = structural.used_for_grading === true && structural.status === "confirmed" && structural.severity_validated === true && structural.source_bound === true && Boolean(structural.validation_provenance && Object.keys(structural.validation_provenance).length);
    const section = addSection("Structural Damage", [
      ["Crack evidence", cracks.candidates.length ? `${cracks.candidates.length} source-matched candidate(s) · ${cracks.candidates.every(item => item.status === "Validated") ? "Validated" : "Estimated; review required"}` : `Unavailable: ${cracks.reason}`],
      ["Interpretation", "No reliable crack evidence does not establish absence of cracks. Surface marks require review."],
      ["Contributed to grading", structuralContribution ? `Yes: ${String(structural.contribution_reason || "reviewed structural rule").replaceAll("_", " ")}` : "No validated structural contribution recorded"],
    ]);
    for (const candidate of cracks.candidates) { const button = Object.assign(document.createElement("button"), {type: "button", className: "button quiet crack-candidate-button", textContent: `#${candidate.index + 1} · ${String(candidate.classification).replaceAll("_", " ")} · ${candidate.validation}`}); button.addEventListener("click", () => showCrackCandidate(entry, candidate, source)); section.append(button); }
    container.append(details);
  }
}
function maskPreviewPolygons(context, polygons) {
  context.beginPath();
  for (const polygon of polygons) {
    polygon.forEach((point, index) => index ? context.lineTo(point[0], point[1]) : context.moveTo(point[0], point[1]));
    context.closePath();
  }
}
function anatomicalAssociationOverlay(entry, source) {
  const evidence = anatomicalAssociationEvidence(entry), output = [];
  const valid = (part, metadata) => {
    const space = part.coordinate_space || metadata.coordinate_space;
    const frame = part.frame_id ?? metadata.frame_id ?? metadata.source?.frame_id;
    const width = part.frame_width_px ?? metadata.frame_width_px ?? metadata.source?.frame_width_px;
    const height = part.frame_height_px ?? metadata.frame_height_px ?? metadata.source?.frame_height_px;
    const box = part.bbox;
    return space === "original_frame" && frame != null && String(frame) === String(source.frameId)
      && width === source.width && height === source.height && Array.isArray(box) && box.length === 4
      && box.every(value => typeof value === "number" && Number.isFinite(value)) && box[0] >= 0 && box[1] >= 0
      && box[2] > box[0] && box[3] > box[1] && box[2] <= source.width && box[3] <= source.height;
  };
  const intersects = box => box[0] < entry.bbox[2] && box[2] > entry.bbox[0] && box[1] < entry.bbox[3] && box[3] > entry.bbox[1];
  for (const part of Array.isArray(evidence.debug.raw_detections) ? evidence.debug.raw_detections : []) {
    if (!part || !valid(part, evidence.debug) || !intersects(part.bbox)) continue;
    output.push({bbox: part.bbox, kind: "raw", color: "#38bdf8", label: `${part.region || "Part"} RAW; ownership unestablished`});
  }
  for (const row of evidence.parts) {
    const part = row.part || {};
    const candidates = row.candidate_parent_ids || row.candidates?.map(candidate => candidate.track_id) || [];
    const relevant = String(row.track_id) === String(evidence.sourceParentId) || candidates.some(id => String(id) === String(evidence.sourceParentId));
    if (!relevant || !valid(part, evidence.association)) continue;
    const owned = entry.sourceIdentityVerified !== false && row.status === "ASSIGNED" && String(row.track_id) === String(evidence.sourceParentId);
    const uncertain = row.status === "AMBIGUOUS" || (row.status === "ASSIGNED" && !owned);
    const kind = owned ? "accepted" : uncertain ? "ambiguous" : "rejected";
    const ownerLabel = entry.associationIdMap && entry.associationIdMap[row.track_id] != null ? `#${entry.associationIdMap[row.track_id]}`
      : entry.sourceIdNamespace || String(evidence.sourceParentId) !== String(entry.id) || entry.sourceIdentityVerified === false ? `source Fish #${row.track_id}` : `#${row.track_id}`;
    const decision = owned ? `ACCEPTED for #${entry.id}` : row.status === "ASSIGNED" ? entry.sourceIdentityVerified === false ? `source assignment #${row.track_id}; display identity unverified` : `owned by ${ownerLabel}; candidate only for #${entry.id}` : `${row.status || "UNASSIGNED"}; candidate only`;
    output.push({bbox: part.bbox, kind, color: owned ? "#22c55e" : uncertain ? "#fbbf24" : "#fb7185", label: `${part.region || "Part"} ${decision}`});
  }
  return output;
}
function drawHeadEndpoints(context, entry, source, line) {
  const integrity = entry?.analysis?.head_integrity, view = integrity?.endpoint_review;
  const valid = p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite)
    && p[0] >= 0 && p[0] < source.width && p[1] >= 0 && p[1] < source.height;
  if (entry?.sourceIdentityVerified === false || entry?.frameMatches === false || !view || view.frame_id == null
      || String(view.frame_id) !== String(source.frameId) || view.coordinate_space !== "original_frame"
      || String(view.parent_id) !== String(entry.sourceParentId ?? entry.id)
      || view.frame_shape?.[0] !== source.height || view.frame_shape?.[1] !== source.width
      || !Array.isArray(view.ends) || view.ends.length !== 2 || !view.ends.every(end => valid(end?.xy))
      || !Array.isArray(view.outline) || view.outline.length < 3 || !view.outline.every(valid)) return "";
  context.save();
  context.lineWidth = line;
  context.strokeStyle = "#67e8f9"; context.fillStyle = "rgba(34,211,238,.13)";
  context.beginPath(); context.moveTo(...view.outline[0]);
  for (const point of view.outline.slice(1)) context.lineTo(...point);
  context.closePath(); context.fill(); context.stroke();
  const head = view.ends.find(end => end.axis === view.anterior);
  const tail = view.ends.find(end => end !== head);
  if (head) {
    const [x, y] = head.xy, angle = Math.atan2(y - tail.xy[1], x - tail.xy[0]);
    context.beginPath(); context.moveTo(...tail.xy); context.lineTo(x, y);
    for (const a of [angle - .45, angle + .45]) {
      context.moveTo(x, y); context.lineTo(x - 8*line*Math.cos(a), y - 8*line*Math.sin(a));
    }
    context.stroke();
  }
  const suspected = integrity.cut_end_confirmed && integrity.state !== "PRESENT";
  for (const end of view.ends) {
    context.fillStyle = end.frame_contact || (end === head && view.anterior_margin_underexposed) ? "#fbbf24" : end === head && suspected ? "#fb7185" : "#67e8f9";
    context.beginPath(); context.arc(...end.xy, 3*line, 0, Math.PI*2); context.fill();
  }
  context.restore();
  const describe = end => end.frame_contact ? "frame contact" : end === head && view.anterior_margin_underexposed ? "dark margin, visibility uncertain" : "inside frame";
  return [head ? "Arrow points toward Head" : "Orientation uncertain", "cyan candidate mask",
    ...view.ends.map((end, i) => (head ? end === head ? "Head" : "Tail" : "End " + (i+1)) + " " + describe(end)),
    suspected && head && !head.frame_contact && !view.anterior_margin_underexposed ? "Rose marks suspected cut" : "",
    integrity.state, integrity.summary, entry.analysis.verdict_reason_text].filter(Boolean).join(" \u00b7 ");
}
function renderAnatomicalAssociationDebug(context, entries, source, selection, line, font) {
  const status = elements.maskPreviewAssociationStatus, legend = elements.maskPreviewAssociationLegend;
  const enabled = elements.maskPreviewAssociation?.checked === true;
  status?.classList[enabled ? "remove" : "add"]("hidden"); legend?.classList[enabled ? "remove" : "add"]("hidden");
  if (!enabled) return;
  if (selection === "all") { if (status) status.textContent = "Highlight one Fish ID to inspect its raw detections and candidate ownership. The debug toggle reuses this analysis."; return; }
  const entry = entries.find(item => String(item.id) === selection);
  const records = entry ? anatomicalAssociationOverlay(entry, source) : [];
  const details = typeof drawHeadEndpoints === "function" && drawHeadEndpoints(context, entry, source, line);
  for (const row of records) {
    const [left, top, right, bottom] = row.bbox;
    context.save(); context.globalAlpha = 1; context.strokeStyle = row.color; context.fillStyle = row.color;
    context.lineWidth = row.kind === "raw" ? line * 2.5 : line * 1.2;
    context.setLineDash(row.kind === "accepted" ? [] : row.kind === "raw" ? [line, line * 2] : [line * 4, line * 2]);
    context.strokeRect(left, top, right - left, bottom - top); context.setLineDash([]);
    context.font = `600 ${font * .7}px system-ui`;
    context.fillText(row.label, left + line, Math.max(font, Math.min(source.height - line, top + (row.kind === "raw" ? font : font * 2))));
    context.restore();
  }
  if (status) status.textContent = records.length ? `Fish #${selection}: ${records.length} recorded diagnostic overlays. Raw and candidate boxes do not establish ownership. Expand this fish's Anatomical Association Debug View for scores and rejection reasons. No models or grading were rerun.` : `Fish #${selection}: no source-matched native-pixel association overlays were recorded. Its diagnostic table remains available; uncertain coordinates are not drawn.`;
  if (details && status) status.textContent = `Fish #${selection} \u00b7 ${details}`;
}
function renderMaskPreview() {
  const data = uploadMaskPreview.data, image = uploadMaskPreview.image;
  if (!elements.maskPreviewAssociation?.checked) {
    elements.maskPreviewAssociationStatus?.classList.add("hidden"); elements.maskPreviewAssociationLegend?.classList.add("hidden");
  }
  const source = maskPreviewSource(data);
  if (!source || !image || uploadMaskPreview.file !== selectedUpload || !elements.maskPreviewCanvas) {
    elements.surfaceFeatureMonitor?.replaceChildren(); elements.surfaceExport?.classList.add("hidden");
    if (typeof renderFeatureCoverage === "function") renderFeatureCoverage(null, null);
    if (typeof renderMaskOverlayFeedback === "function") renderMaskOverlayFeedback([], null);
    elements.maskPreviewEvidence?.replaceChildren(); elements.maskPreviewCrackDetails?.classList.add("hidden");
    globalThis.ViewerUI?.updateMediaEvidence();
    elements.maskPreviewViewport?.classList.add("hidden");
    if (elements.maskPreviewMasks?.checked && elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = "Fish masks are unavailable for this analysis. The original image and bounding-box results remain available.";
    if (elements.maskPreviewAssociation?.checked && elements.maskPreviewAssociationStatus) {
      elements.maskPreviewAssociationStatus.classList.remove("hidden");
      elements.maskPreviewAssociationStatus.textContent = "Anatomical debug overlays are unavailable until the current analysis source image is ready. Recorded diagnostics remain in each fish's evidence panel. No additional inference was requested.";
    }
    return;
  }
  const canvas = elements.maskPreviewCanvas;
  const pixelScale = Math.min(1, 2048 / Math.max(source.width, source.height));
  canvas.width = Math.max(1, Math.round(source.width * pixelScale)); canvas.height = Math.max(1, Math.round(source.height * pixelScale));
  canvas.style.width = `${Math.max(1, Math.min(3, Number(elements.maskPreviewZoom?.value) || 1)) * 100}%`;
  const context = canvas.getContext("2d");
  context.setTransform(canvas.width / source.width, 0, 0, canvas.height / source.height, 0, 0);
  context.drawImage(image, 0, 0, source.width, source.height);
  const opacity = Math.max(0, Math.min(.8, Number(elements.maskPreviewOpacity?.value ?? 40) / 100));
  if (elements.maskPreviewOpacityValue) elements.maskPreviewOpacityValue.textContent = `${Math.round(opacity * 100)}%`;
  const selection = elements.maskPreviewFish?.value || "all";
  const allEntries = maskPreviewEntries(data);
  const entries = allEntries.filter(item => selection === "all" || String(item.id) === selection);
  if (typeof drawBrightnessGrayscale === "function") drawBrightnessGrayscale(context, entries, source);
  const maskMode = elements.maskPreviewMasks ? elements.maskPreviewMasks.checked : true;
  const showMasks = maskMode && elements.maskPreviewShow?.checked !== false && elements.brightnessView?.value !== "grayscale";
  const showBoxes = elements.maskPreviewBoxes?.checked === true || elements.maskPreviewModel1?.checked === true;
  if (elements.maskPreviewViewport && elements.uploadImage && elements.uploadVideo) {
    elements.uploadMediaStage?.classList.remove("hidden");
    if (elements.surfaceFeatureMonitor || maskMode || elements.maskPreviewAssociation?.checked === true || elements.maskPreviewMeasurements?.checked === true || elements.maskPreviewCracks?.checked === true) {
      if (!uploadMaskPreview.mainMedia) uploadMaskPreview.mainMedia = elements.uploadImage.classList.contains("hidden") ? "video" : "image";
      elements.uploadImage.classList.add("hidden"); elements.uploadVideo.classList.add("hidden");
      elements.maskPreviewViewport.classList.remove("hidden"); elements.uploadFishTargets?.classList.add("hidden");
    } else {
      elements.maskPreviewViewport.classList.add("hidden");
      const original = uploadMaskPreview.mainMedia === "video" ? elements.uploadVideo : elements.uploadImage;
      original.classList.remove("hidden"); elements.uploadFishTargets?.classList.remove("hidden");
      if (typeof renderFishClickTargets === "function" && typeof resultDatasets !== "undefined") renderFishClickTargets("upload", resultDatasets.upload.rows);
    }
  }
  const line = Math.max(1.5, source.width / 750), font = Math.max(12, source.width / 75);
  for (const entry of entries) {
    context.save(); context.strokeStyle = entry.gradeColor || entry.color; context.fillStyle = entry.color; context.lineWidth = line;
    if (showMasks && entry.contours.length) {
      maskPreviewPolygons(context, entry.contours);
      context.globalAlpha = opacity; context.fill("evenodd"); context.globalAlpha = .95;
      context.setLineDash(entry.review ? [line * 4, line * 3] : []); context.stroke(); context.setLineDash([]);
      if (entry.conflictContours.length) { context.strokeStyle = "#ff4c68"; context.lineWidth = line * 2;
        maskPreviewPolygons(context, entry.conflictContours); context.stroke(); context.strokeStyle = entry.color; }
    }
    if (showBoxes) {
      const [left, top, right, bottom] = entry.bbox;
      context.globalAlpha = .9; context.strokeRect(left, top, right - left, bottom - top);
    }
    if (elements.maskPreviewModel2?.checked) for (const part of entry.parts) {
      const [left, top, right, bottom] = part.bbox;
      context.globalAlpha = 1; context.strokeStyle = "#fff"; context.lineWidth = Math.max(1, line * .65);
      context.strokeRect(left, top, right - left, bottom - top);
      context.font = `${font * .7}px system-ui`; context.fillStyle = "#fff";
      context.fillText(`${part.region || part.part || "Part"} (assigned)`, left + line, Math.min(source.height - font, top + font));
    }
    if (elements.maskPreviewMeasurements?.checked) drawInspectionMeasurements(context, measurementOverlayEvidence(entry, source), source, line, font);
    if (elements.maskPreviewCracks?.checked) drawInspectionCracks(context, crackOverlayEvidence(entry, source), line, font, uploadMaskPreview.selectedCrack);
    if (!elements.surfaceFeatureMonitor && (showMasks || showBoxes)) {
      const brightnessLabel = typeof surfaceBrightnessLabel === "function" ? ` | ${surfaceBrightnessLabel(entry, source)}` : "";
      const label = `Fish #${entry.id}${brightnessLabel}${entry.contours.length ? entry.review ? " · review" : " · unvalidated" : " · mask unavailable"}`;
      const x = entry.bbox[0], y = Math.max(font + line, entry.bbox[1]);
      context.globalAlpha = 1; context.font = `600 ${font}px system-ui`;
      context.fillStyle = "rgb(7 29 43 / 85%)"; context.fillRect(x, y - font, context.measureText(label).width + line * 4, font + line * 3);
      context.fillStyle = entry.color; context.fillText(label, x + line * 2, y + line);
    }
    context.restore();
  }
  if (typeof renderAnatomicalAssociationDebug === "function") renderAnatomicalAssociationDebug(context, entries, source, selection, line, font);
  if (elements.surfaceFeatureMonitor && typeof drawSurfaceBrightnessLabels === "function") uploadMaskPreview.brightnessLabels = drawSurfaceBrightnessLabels(context, entries, source, line, font);
  if (typeof renderSurfaceVisualization === "function") renderSurfaceVisualization(context, entries, source, line, font);
  if (globalThis.ViewerUI) {
    globalThis.ViewerUI.fitCanvas();
    globalThis.ViewerUI.updateMediaEvidence(allEntries, source);
    globalThis.ViewerUI.updateCoverage();
    elements.surfaceExport?.classList.toggle("hidden", !allEntries.length);
  } else {
    if (typeof renderSurfaceFeatureMonitor === "function") renderSurfaceFeatureMonitor(allEntries, source);
    if (typeof renderFeatureCoverage === "function") renderFeatureCoverage(data, source);
    if (typeof renderMaskInspectionEvidence === "function") renderMaskInspectionEvidence(entries, source);
  }
  if (typeof renderMaskOverlayFeedback === "function") renderMaskOverlayFeedback(entries, source);
  if (uploadMaskPreview.selectedCrack && !entries.some(entry => crackOverlayEvidence(entry, source).candidates.some(candidate => candidate.id === uploadMaskPreview.selectedCrack))) {
    uploadMaskPreview.selectedCrack = null; elements.maskPreviewCrackDetails?.classList.add("hidden");
  }
}
function rememberMaskPreviewAnalysis(analysis, file) {
  uploadMaskPreview.analysisToken = typeof analysis?.preview_analysis_token === "string" ? analysis.preview_analysis_token : null;
  uploadMaskPreview.analysisFile = file;
}
function setMaskViewBusy(busy) {
  elements.maskPreview?.setAttribute("aria-busy", String(busy));
  elements.uploadMediaStage?.setAttribute("aria-busy", String(busy));
  if (busy) elements.maskPreviewLoading?.classList.remove("hidden");
  else elements.maskPreviewLoading?.classList.add("hidden");
}
function restoreOriginalUploadView() {
  elements.maskPreviewViewport?.classList.add("hidden");
  elements.uploadMediaStage?.classList.remove("hidden");
  const original = uploadMaskPreview.mainMedia === "video" || (!uploadMaskPreview.mainMedia && elements.uploadImage?.classList.contains?.("hidden") && elements.uploadVideo?.src) ? elements.uploadVideo : elements.uploadImage;
  original?.classList.remove("hidden"); elements.uploadFishTargets?.classList.remove("hidden");
  if (elements.maskPreviewBoxes) elements.maskPreviewBoxes.checked = true;
  if (elements.maskPreviewMasks) elements.maskPreviewMasks.checked = false;
}
function stopMaskPreparationTimer() {
  if (uploadMaskPreview.prepareTimer) clearInterval(uploadMaskPreview.prepareTimer);
  uploadMaskPreview.prepareTimer = null;
}
async function acceptAutomaticMaskPreview(analysis, file) {
  if (file !== selectedUpload) return false;
  uploadMaskPreview.analysis = analysis; uploadMaskPreview.analysisFile = file;
  if (uploadMaskPreview.preparation && uploadMaskPreview.preparingFile === file) return uploadMaskPreview.preparation;
  const version = uploadMaskPreview.version, started = performance.now();
  const current = () => version === uploadMaskPreview.version && file === selectedUpload;
  elements.maskPreview?.classList.remove("hidden"); setMaskViewBusy(true);
  const tick = () => { if (current() && elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = `Preparing fish-mask view… ${((performance.now() - started) / 1000).toFixed(1)}s`; };
  tick(); stopMaskPreparationTimer(); uploadMaskPreview.prepareTimer = setInterval(tick, 100);
  uploadMaskPreview.preparingFile = file;
  const task = prepareRecordedMaskPreview(analysis, file);
  uploadMaskPreview.preparation = task;
  try { return await task; }
  catch (error) {
    if (current()) {
      restoreOriginalUploadView();
      if (elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = `Mask view failed: ${error.message || error}. The original result is unchanged.`;
    }
    throw error;
  } finally {
    if (current()) { stopMaskPreparationTimer(); setMaskViewBusy(false); uploadMaskPreview.preparation = null; uploadMaskPreview.preparingFile = null; }
  }
}
async function prepareRecordedMaskPreview(analysis, file) {
  let data = analysis?.segmentation_preview;
  let temporarySource = null;
  if (!data && Array.isArray(analysis?.fish) && file === selectedUpload && !isVideoUpload(file)
      ) {
    const recorded = analysis.fish.filter(fish => fish?.analysis?.segmentation?.mask_overlay);
    const overlay = recorded[0]?.analysis.segmentation.mask_overlay;
    if (overlay && overlay.coordinate_space === "original_frame") {
      const originalSource = typeof uploadPreviewUrl === "string" && uploadPreviewUrl ? uploadPreviewUrl : (temporarySource = URL.createObjectURL(file));
      data = {status: "generated", preview_image: originalSource,
        source: {frame_id: overlay.frame_id, frame_width_px: overlay.frame_width_px, frame_height_px: overlay.frame_height_px},
        fish: analysis.fish.map(fish => ({...fish, id: fish.track_id ?? fish.id, parts: fish.parts || [],
          analysis: fish.analysis || {}, segmentation: fish.segmentation || fish.analysis?.segmentation || {}})),
        performance: {segmentation_ms: analysis.performance?.segmentation_processing_ms}};
    }
  }
  if (!data || !maskPreviewSource(data) || typeof data.preview_image !== "string") {
    if (temporarySource) URL.revokeObjectURL(temporarySource);
    if (file === selectedUpload) {
      elements.maskPreview?.classList.remove("hidden");
      if (elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = "Fish masks are unavailable for this analysis. Bounding Boxes displays the original result.";
    }
    return false;
  }
  const version = uploadMaskPreview.version;
  const current = () => version === uploadMaskPreview.version && file === selectedUpload;
  const image = new Image();
  try {
    await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error("The mask source image took too long to load. Switch back to Bounding Boxes and retry.")), 15000);
      image.onload = () => { clearTimeout(timeout); resolve(); };
      image.onerror = () => { clearTimeout(timeout); reject(new Error("The analyzed source image could not be displayed.")); };
      image.src = data.preview_image;
    });
  } finally { if (temporarySource) URL.revokeObjectURL(temporarySource); }
  if (!current()) return false;
  const source = maskPreviewSource(data);
  if (!image.naturalWidth || !image.naturalHeight || Math.abs(image.naturalWidth / image.naturalHeight - source.width / source.height) > Math.max(1 / image.naturalHeight, 1 / source.height)) throw new Error("The mask source dimensions do not match the analyzed image.");
  Object.assign(uploadMaskPreview, {data, image, file});
  elements.maskPreview?.classList.remove("hidden");
  elements.uploadMediaStage?.classList.remove("hidden");
  const entries = maskPreviewEntries(data), masks = entries.filter(entry => entry.contours.length).length;
  maskPreviewLegend(entries); renderMaskPreview();
  const segmentationMs = data.performance?.segmentation_ms;
  const timing = typeof segmentationMs === "number" && Number.isFinite(segmentationMs) ? ` Segmentation ${(segmentationMs / 1000).toFixed(2)}s.` : "";
  const snapshot = data.source?.type === "uploaded_video_snapshot" ? `Mask snapshot from ${data.source.frame_id}. ` : "";
  if (elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = `${snapshot}${masks} candidate mask${masks === 1 ? "" : "s"}; ${entries.filter(entry => entry.review).length} require ownership review.${timing} ${masks ? "Choose Fish Masks to show the shaded view in the main image without rerunning analysis." : data.message || "Masks unavailable; recorded boxes remain available."}`;
  return true;
}
async function setMainViewerMode(mode) {
  if (elements.maskPreviewBoxes) elements.maskPreviewBoxes.checked = mode !== "masks";
  if (elements.maskPreviewMasks) elements.maskPreviewMasks.checked = mode === "masks";
  if (mode !== "masks") { restoreOriginalUploadView(); renderMaskPreview(); return; }
  const file = selectedUpload, version = uploadMaskPreview.version;
  try {
    if (!(uploadMaskPreview.data && uploadMaskPreview.image && uploadMaskPreview.file === file)) {
      if (uploadMaskPreview.analysisFile === file && uploadMaskPreview.analysis) {
        await acceptAutomaticMaskPreview(uploadMaskPreview.analysis, file);
      }
      if (file !== selectedUpload || version !== uploadMaskPreview.version) return;
      if (!uploadMaskPreview.data || !uploadMaskPreview.image) {
        if (isVideoUpload(file)) throw new Error("No mask snapshot was recorded for this video. Its original analysis remains available.");
        if (uploadInFlight) throw new Error("Analysis is still running. Its fish masks will appear when analysis completes.");
        await inspectUploadMasks({viewMode: "masks"});
        return;
      }
    }
    if (file !== selectedUpload || !elements.maskPreviewMasks?.checked) return;
    const entries = maskPreviewEntries(uploadMaskPreview.data), count = entries.filter(entry => entry.contours.length).length;
    if (!count) throw new Error(uploadMaskPreview.data.message || "No usable fish masks were returned for this analysis.");
    renderMaskPreview();
    const hint = elements.maskPreviewShow?.checked === false ? " Mask visibility is off; enable it under Evidence overlays." : Number(elements.maskPreviewOpacity?.value) === 0 ? " Opacity is 0%; increase it to see the masks." : "";
    if (elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = `Showing ${count} cached candidate masks. No models or grading were rerun.${hint}`;
  } catch (error) {
    if (file === selectedUpload && version === uploadMaskPreview.version) {
      setMaskViewBusy(false);
      restoreOriginalUploadView();
      if (elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = `Mask view failed: ${error.message || error}`;
    }
  }
}
function selectInspectionFish(id, {revealCard = false} = {}) {
  const value = id == null ? "all" : String(id);
  if (elements.maskPreviewFish?.value !== value) { uploadMaskPreview.selectedCrack = null; elements.maskPreviewCrackDetails?.classList.add("hidden"); }
  if (elements.maskPreviewFish) elements.maskPreviewFish.value = value;
  renderMaskPreview();
  if (typeof syncResultsSelection === "function") syncResultsSelection("upload", value, {reveal: revealCard});
}
async function openMaskPreviewFishZoom(entry) {
  const source = maskPreviewSource(uploadMaskPreview.data), image = uploadMaskPreview.image;
  if (!source || !image || uploadMaskPreview.file !== selectedUpload) return;
  const snapshots = maskPreviewEntries(uploadMaskPreview.data).map(item => {
    const original = (uploadMaskPreview.data.fish || []).find(fish => fish.id === item.id) || {};
    // A separately generated preview can reuse small numeric IDs. Only the
    // matching analysis supplies a decision for the displayed source.
    const recorded = item.decisionRecord;
    return {...recorded, ...original, id: item.id, track_id: item.id, bbox: item.bbox, parts: item.parts, _maskColor: item.color,
      decisionRecord:recorded,
      ...(item.sourceIdNamespace ? {source_parent_id: item.sourceParentId} : {}),
      analysis: {...recorded?.analysis, ...item.analysis, segmentation: {...item.segmentation, source_parent_bbox: item.bbox, source_parts: item.parts}}};
  });
  const selected = snapshots.find(fish => fish.id === entry.id);
  if (!selected) return;
  const layers = {mask: elements.maskPreviewMasks?.checked === true && elements.maskPreviewShow?.checked !== false,
    boxes: elements.maskPreviewBoxes?.checked === true || elements.maskPreviewModel1?.checked === true,
    parts: elements.maskPreviewModel2?.checked === true, measurements: elements.maskPreviewMeasurements?.checked === true,
    cracks: elements.maskPreviewCracks?.checked === true, opacity: Math.max(0, Math.min(.8, Number(elements.maskPreviewOpacity?.value ?? 40) / 100))};
  selectInspectionFish(entry.id, {revealCard: true});
  await openFishZoom("upload", snapshots, selected, {source: {image, frameId: source.frameId, width: source.width, height: source.height}, layers});
}
function selectMaskPreviewPoint(event, {ignoreCracks = false} = {}) {
  const source = maskPreviewSource(uploadMaskPreview.data), canvas = elements.maskPreviewCanvas;
  if (!source || !canvas) return;
  const bounds = canvas.getBoundingClientRect();
  if (!bounds.width || !bounds.height) return;
  const x = (event.clientX - bounds.left) * source.width / bounds.width;
  const y = (event.clientY - bounds.top) * source.height / bounds.height;
  if (!ignoreCracks && elements.maskPreviewCracks?.checked) {
    const selection = elements.maskPreviewFish?.value || "all";
    for (const entry of maskPreviewEntries(uploadMaskPreview.data).filter(item => selection === "all" || String(item.id) === selection)) {
      const candidate = crackCandidateAtPoint(crackOverlayEvidence(entry, source).candidates, x, y, 5 * source.width / bounds.width);
      if (candidate) { selectInspectionFish(entry.id, {revealCard: true}); showCrackCandidate(entry, candidate, source); return; }
    }
  }
  const polygonContains = polygon => {
    let inside = false;
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const [xi, yi] = polygon[i], [xj, yj] = polygon[j];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  };
  const selection = elements.maskPreviewFish?.value || "all";
  const masks = elements.maskPreviewMasks?.checked === true;
  const entries = maskPreviewEntries(uploadMaskPreview.data);
  let hits = masks ? entries.filter(entry => entry.contours.reduce((inside, polygon) => inside !== polygonContains(polygon), false)) : [];
  if (!hits.length && (!masks || elements.maskPreviewBoxes?.checked || elements.maskPreviewModel1?.checked)) hits = entries.filter(entry => x >= entry.bbox[0] && x <= entry.bbox[2] && y >= entry.bbox[1] && y <= entry.bbox[3]);
  hits.sort((a, b) => Math.hypot(x - (a.bbox[0] + a.bbox[2]) / 2, y - (a.bbox[1] + a.bbox[3]) / 2)
    - Math.hypot(x - (b.bbox[0] + b.bbox[2]) / 2, y - (b.bbox[1] + b.bbox[3]) / 2));
  if (hits.length) {
    selectInspectionFish(hits[0].id, {revealCard: true});
    return hits[0];
  } else if (globalThis.ViewerUI && selection !== "all") selectInspectionFish("all");
}
function stopMaskPreviewTimer() {
  if (uploadMaskPreview.timer) clearInterval(uploadMaskPreview.timer);
  uploadMaskPreview.timer = null;
}
function clearMaskPreview() {
  elements.surfaceFeatureMonitor?.replaceChildren(); elements.surfaceExport?.classList.add("hidden");
  elements.featureCoverage?.replaceChildren(); elements.featureCoverage?.classList.add("hidden");
  elements.maskPreviewOverlayStatus?.classList.add("hidden");
  if (elements.maskPreviewOverlayStatus) elements.maskPreviewOverlayStatus.textContent = "";
  uploadMaskPreview.selectedCrack = null;
  elements.maskPreviewEvidence?.replaceChildren(); elements.maskPreviewCrackDetails?.replaceChildren(); elements.maskPreviewCrackDetails?.classList.add("hidden");
  if (elements.maskPreviewAssociation) elements.maskPreviewAssociation.checked = false;
  elements.maskPreviewAssociationStatus?.classList.add("hidden"); elements.maskPreviewAssociationLegend?.classList.add("hidden");
  const previousMainMedia = uploadMaskPreview.mainMedia;
  uploadMaskPreview.version += 1; uploadMaskPreview.controller?.abort(); stopMaskPreviewTimer();
  stopMaskPreparationTimer(); setMaskViewBusy(false);
  Object.assign(uploadMaskPreview, {data: null, image: null, file: null, controller: null, inFlight: false, startedAt: 0, analysisToken: null, analysisFile: null, mainMedia: null});
  Object.assign(uploadMaskPreview, {analysis: null, preparation: null, preparingFile: null});
  elements.maskPreviewViewport?.classList.add("hidden");
  elements.uploadFishTargets?.classList.remove("hidden");
  if (previousMainMedia === "image") elements.uploadImage?.classList.remove("hidden");
  if (previousMainMedia === "video") elements.uploadVideo?.classList.remove("hidden");
  if (elements.maskPreviewBoxes) elements.maskPreviewBoxes.checked = true;
  if (elements.maskPreviewMasks) elements.maskPreviewMasks.checked = false;
  if (elements.maskPreview) { elements.maskPreview.classList.add("hidden"); elements.maskPreview.setAttribute("aria-busy", "false"); }
  if (elements.maskPreviewCanvas) { elements.maskPreviewCanvas.width = 0; elements.maskPreviewCanvas.height = 0; }
  if (elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = "";
  elements.maskPreviewLegend?.replaceChildren();
  elements.maskPreviewFish?.replaceChildren(Object.assign(document.createElement("option"), {value: "all", textContent: "All fish"}));
  elements.maskPreviewCancel?.classList.add("hidden");
  elements.uploadMediaStage?.classList.remove("hidden");
}
function cancelMaskPreview() {
  if (!uploadMaskPreview.inFlight) return;
  const seconds = (performance.now() - uploadMaskPreview.startedAt) / 1000;
  const saved = {analysis: uploadMaskPreview.analysis, analysisToken: uploadMaskPreview.analysisToken, analysisFile: uploadMaskPreview.analysisFile};
  clearMaskPreview();
  if (saved.analysisFile === selectedUpload) Object.assign(uploadMaskPreview, saved);
  elements.maskPreview?.classList.remove("hidden");
  if (elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = `Mask request canceled after ${seconds.toFixed(1)}s. No masks were applied.`;
  updateUploadControls();
}
function maskPreviewLegend(entries) {
  elements.maskPreviewLegend?.replaceChildren(); elements.maskPreviewFish?.replaceChildren(Object.assign(document.createElement("option"), {value: "all", textContent: "All fish"}));
  for (const entry of entries) {
    const option = Object.assign(document.createElement("option"), {value: String(entry.id), textContent: `Fish #${entry.id}`}); elements.maskPreviewFish?.append(option);
    const item = document.createElement("li"); item.dataset.review = String(entry.review);
    const swatch = document.createElement("span"); swatch.className = "mask-preview-swatch"; swatch.style.color = entry.color;
    const label = document.createElement("span");
    label.textContent = `Fish #${entry.id}: ${!entry.contours.length ? "mask unavailable" : entry.review ? "ownership requires review" : "engineering checks passed; unvalidated"}. ${entry.reason.replaceAll("_", " ")}`;
    item.append(swatch, label); elements.maskPreviewLegend?.append(item);
  }
}
async function inspectUploadMasks({viewMode = null} = {}) {
  if (!selectedUpload || isVideoUpload(selectedUpload) || uploadInFlight || uploadMaskPreview.inFlight) return;
  const file = selectedUpload, analysisToken = uploadMaskPreview.analysisFile === file ? uploadMaskPreview.analysisToken : null;
  const recordedAnalysis = uploadMaskPreview.analysisFile === file ? uploadMaskPreview.analysis : null;
  clearMaskPreview();
  if (viewMode === "masks") { if (elements.maskPreviewMasks) elements.maskPreviewMasks.checked = true; if (elements.maskPreviewBoxes) elements.maskPreviewBoxes.checked = false; }
  const version = uploadMaskPreview.version;
  uploadMaskPreview.file = file; uploadMaskPreview.inFlight = true; uploadMaskPreview.startedAt = performance.now();
  Object.assign(uploadMaskPreview, {analysis: recordedAnalysis, analysisToken, analysisFile: file});
  uploadMaskPreview.controller = new AbortController();
  elements.maskPreview?.classList.remove("hidden"); elements.maskPreview?.setAttribute("aria-busy", "true");
  setMaskViewBusy(true);
  elements.maskPreviewCancel?.classList.remove("hidden");
  const current = () => version === uploadMaskPreview.version && file === selectedUpload;
  const tick = () => { if (current() && elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = `Loading MobileSAM and generating fish masks… ${((performance.now() - uploadMaskPreview.startedAt) / 1000).toFixed(1)}s`; };
  tick(); uploadMaskPreview.timer = setInterval(tick, 100); updateUploadControls();
  let timedOut = false;
  const requestController = uploadMaskPreview.controller;
  const requestTimeout = setTimeout(() => { timedOut = true; requestController.abort(); }, 120000);
  try {
    const response = await fetch("/api/segmentation/preview", {method: "POST", headers: {"Content-Type": file.type || "application/octet-stream", "X-Filename": file.name, ...(analysisToken ? {"X-Preview-Analysis-Token": analysisToken} : {})}, body: file, signal: uploadMaskPreview.controller.signal});
    const data = await response.json().catch(() => ({}));
    if (!current()) return;
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : data.message || `Segmentation failed: HTTP ${response.status}`);
    const source = maskPreviewSource(data), entries = maskPreviewEntries(data), generated = entries.filter(entry => entry.contours.length).length;
    if (!source || data.status !== "generated" || generated === 0) {
      const detail = data.message || "Segmentation returned no usable fish masks. Check MobileSAM setup and the detected fish prompts.";
      const setup = typeof data.setup_command === "string" && data.status !== "no_fish" ? ` Setup: ${data.setup_command}` : "";
      throw new Error(detail + setup);
    }
    if (typeof data.preview_image !== "string" || !data.preview_image.startsWith("data:image/")) throw new Error("Matching original-image preview unavailable; masks withheld.");
    const image = new Image();
    await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error("The returned mask image took too long to load.")), 15000);
      image.onload = () => { clearTimeout(timeout); resolve(); };
      image.onerror = () => { clearTimeout(timeout); reject(new Error("The original-image mask preview could not be decoded.")); };
      image.src = data.preview_image;
    });
    if (!current()) return;
    const ratio = image.naturalWidth / image.naturalHeight, expected = source.width / source.height;
    if (!Number.isFinite(ratio) || Math.abs(ratio / expected - 1) > .015) throw new Error("Original-image preview dimensions disagree with mask coordinates; masks withheld.");
    Object.assign(uploadMaskPreview, {data, image, analysisToken, analysisFile: file});
    maskPreviewLegend(entries); renderMaskPreview();
    const review = entries.filter(entry => entry.contours.length && entry.review).length;
    const seconds = data.performance?.segmentation_ms;
    const timing = typeof seconds === "number" && Number.isFinite(seconds) && seconds >= 0 ? `Segmentation ${(seconds / 1000).toFixed(2)}s` : "Backend segmentation duration unavailable";
    const elapsed = (performance.now() - uploadMaskPreview.startedAt) / 1000;
    elements.maskPreviewStatus.textContent = `Generated ${generated} candidate mask${generated === 1 ? "" : "s"}. ${review ? `${review} require ownership review. ` : "All remain independently unvalidated. "}${timing}; request ${elapsed.toFixed(1)}s. Grading is unchanged.`;
  } catch (error) {
    if (!current()) return;
    uploadMaskPreview.data = null; uploadMaskPreview.image = null;
    restoreOriginalUploadView();
    if (elements.maskPreviewCanvas) { elements.maskPreviewCanvas.width = 0; elements.maskPreviewCanvas.height = 0; }
    const elapsed = (performance.now() - uploadMaskPreview.startedAt) / 1000;
    elements.maskPreviewStatus.textContent = `${timedOut ? "Mask generation timed out after 120 seconds. Check backend availability and retry." : error?.name === "AbortError" ? "Mask request canceled" : error instanceof Error ? error.message : "Segmentation failed"} (${elapsed.toFixed(1)}s). No masks were applied.`;
  } finally {
    clearTimeout(requestTimeout);
    if (!current()) return;
    uploadMaskPreview.inFlight = false; uploadMaskPreview.controller = null; stopMaskPreviewTimer();
    setMaskViewBusy(false);
    elements.maskPreview?.setAttribute("aria-busy", "false"); elements.maskPreviewCancel?.classList.add("hidden"); updateUploadControls();
  }
}
function uploadFileSize(bytes) {
  const size = Math.max(0, Number(bytes) || 0);
  if (!Number.isFinite(size)) return "Size unavailable";
  if (size < 1024) return `${Math.round(size)} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}
function uploadWorkspaceState() {
  return {hasMedia: Boolean(selectedUpload), hasResults: Boolean(selectedUpload && resultDatasets.upload.scope), processing: Boolean(uploadInFlight)};
}
function updateUploadControls() {
  const state = uploadWorkspaceState();
  const canAnalyze = state.hasMedia && uploadAnalysisAvailable() && !state.processing;
  elements.analyze.disabled = !canAnalyze;
  elements.selectUpload.disabled = uploadInFlight;
  elements.uploadInput.disabled = uploadInFlight;
  const removeMedia = $("media-remove");
  if (removeMedia) removeMedia.disabled = uploadInFlight;
  elements.closeUpload.disabled = false;
  elements.uploadMode.disabled = uploadInFlight;
  elements.uploadWorkspace.setAttribute("aria-busy", String(uploadInFlight));
  elements.uploadProgress.classList.toggle("hidden", !uploadInFlight);
  elements.uploadProgress.setAttribute("aria-hidden", String(!uploadInFlight));
  elements.uploadAnalysisProfile.disabled = uploadInFlight;
  const uploadDataset = resultDatasets.upload;
  const analysisReady = state.hasResults && uploadDataset.metadata.analysis_mode !== "part_preview";
  $("upload-research-csv").disabled = !analysisReady || uploadInFlight;
  $("upload-technical-csv").disabled = $("upload-research-csv").disabled;
  $("upload-research-zip").disabled = !analysisReady || uploadInFlight || researchExportInFlight ||
    !(uploadDataset.metadata.learning_source_id ||
      (uploadDataset.metadata.video_job_id && uploadDataset.rows.length) ||
      uploadDataset.rows.some(row => row.learning?.observation_id));
  $("upload-complete-zip").disabled = $("upload-research-zip").disabled;
  $("upload-summary-zip").disabled = $("upload-research-zip").disabled || !uploadDataset.rows.length;
  if (elements.inspectMasks) elements.inspectMasks.disabled = uploadInFlight || !selectedUpload || isVideoUpload(selectedUpload) || uploadMaskPreview.inFlight;
}
function stopUploadTimer() {
  if (uploadTimer) { clearInterval(uploadTimer); uploadTimer = null; }
  uploadStartedAt = 0;
}
function uploadElapsedSeconds() {
  return uploadStartedAt ? (performance.now() - uploadStartedAt) / 1000 : 0;
}
function updateUploadTimer(prefix = uploadTimerPrefix) {
  if (!uploadStartedAt) return;
  uploadTimerPrefix = prefix;
  elements.uploadStatus.textContent = `${prefix} · ${uploadElapsedSeconds().toFixed(1)}s`;
}
function startUploadTimer() {
  stopUploadTimer();
  uploadStartedAt = performance.now();
  updateUploadTimer("Analyzing");
  uploadTimer = setInterval(() => {
    if (uploadInFlight) updateUploadTimer();
  }, 1000);
}
function clearUploadAnalysisState() {
    if (typeof clearMaskPreview === "function") clearMaskPreview();
    if (typeof fishZoomRequestVersion === "number") fishZoomRequestVersion += 1;
    if (typeof fishZoom !== "undefined" && fishZoom.source === "upload" && elements.fishZoomModal) closeFishZoom();
    if (elements.inspectMasks) elements.inspectMasks.disabled = true;
  uploadRequestVersion += 1;
  uploadController?.abort();
  uploadController = null;
  uploadInFlight = false;
  stopUploadTimer();
  resultDatasets.upload = {scope: "", rows: [], metadata: {}};
  $("upload-research-status").textContent = "Run analysis to enable downloads.";
  $("results-research-status").textContent = "";
  resultsSelection.upload = null;
  globalThis.ViewerUI?.syncAnalysis(null);
  if (resultsSource === "upload") {
    resultsFilter = "All";
    selectResultsSource("live");
  }
  elements.uploadResults.classList.add("hidden");
  elements.uploadFishTargets.replaceChildren();
  elements.uploadImage.removeAttribute("src");
  elements.uploadVideo.pause();
  elements.uploadVideo.removeAttribute("src");
  elements.uploadVideo.load();
  elements.uploadImage.classList.add("hidden");
  elements.uploadVideo.classList.add("hidden");
  recentHistoryKey = null;
  mountResultsDashboard(false);
}
function isVideoUpload(file) { return Boolean(file && (file.type.startsWith("video/") || /\.(mp4|mov|webm)$/i.test(file.name))); }
function revokeUploadPreview() {
  if (uploadPreviewUrl) URL.revokeObjectURL(uploadPreviewUrl);
  uploadPreviewUrl = null;
  elements.uploadImage.onerror = null;
  if (uploadFrameTimer) { clearInterval(uploadFrameTimer); uploadFrameTimer = null; }
  uploadFramePositions = null;
  elements.uploadVideo.pause();
  elements.uploadVideo.removeAttribute("src");
  elements.uploadVideo.load();
}
function resetUploadWorkspace() {
  uploadSelectionVersion += 1;
  clearUploadAnalysisState();
  selectedUpload = null;
  globalThis.ViewerUI?.updateFile(null, null);
  elements.uploadInput.value = "";
  elements.uploadStatus.textContent = "";
  elements.uploadResults.classList.add("hidden");
  elements.uploadProgress.classList.add("hidden");
  elements.uploadProgress.setAttribute("aria-hidden", "true");
  mountResultsDashboard(false);
  revokeUploadPreview();
  uploadAnnotatedSource = null;
  elements.uploadFishTargets.replaceChildren();
  elements.uploadImage.removeAttribute("src");
  elements.uploadImage.alt = "Selected or annotated fish photo";
  elements.uploadImage.classList.add("hidden");
  elements.uploadVideo.classList.add("hidden");
  updateUploadControls();
}
function setUploadSelection(file) {
  const selectionVersion = ++uploadSelectionVersion;
  clearUploadAnalysisState();
  selectedUpload = file || null;
  uploadAnnotatedSource = null;
  elements.uploadFishTargets.replaceChildren();
  elements.uploadResults.classList.add("hidden");
  mountResultsDashboard(false);
  if (!selectedUpload) {
    resetUploadWorkspace();
    return;
  }
  elements.uploadStatus.textContent = "Ready to analyze";
  revokeUploadPreview();
  uploadPreviewUrl = URL.createObjectURL(selectedUpload);
  globalThis.ViewerUI?.updateFile(selectedUpload, uploadPreviewUrl);
  const videoUpload = isVideoUpload(selectedUpload);
  if (videoUpload) {
    elements.uploadImage.classList.add("hidden");
    elements.uploadVideo.src = uploadPreviewUrl;
    elements.uploadVideo.classList.remove("hidden");
    elements.uploadVideo.load();
  } else {
    elements.uploadVideo.classList.add("hidden");
    elements.uploadImage.src = uploadPreviewUrl;
    elements.uploadImage.alt = `Selected image preview: ${selectedUpload.name}`;
    elements.uploadImage.classList.remove("hidden");
  }
  elements.uploadImage.onerror = () => {
    if (selectionVersion !== uploadSelectionVersion) return;
    elements.uploadStatus.textContent = "Preview unavailable";
    elements.uploadImage.classList.add("hidden");
    elements.uploadVideo.classList.add("hidden");
  };
  updateUploadControls();
}
function toggleUpload(show) {
  if (!show && uploadInFlight) {
    uploadController?.abort();
    clearUploadAnalysisState();
  }
  elements.uploadMode.setAttribute("aria-expanded", String(show));
  elements.uploadMode.textContent = show ? "Close media analysis" : "Analyze Media";
  if (show) {
    openPanel(elements.uploadWorkspace);
    requestAnimationFrame(() => elements.selectUpload.focus({ preventScroll: true }));
  } else {
    closePanel(elements.uploadWorkspace);
    resetUploadWorkspace();
    elements.uploadMode.focus({ preventScroll: true });
  }
}

document.querySelectorAll(".nav-item[data-view]").forEach((link) => link.addEventListener("click", (event) => {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  navigateWorkspaceView(link.dataset.view);
}));
window.addEventListener("popstate", () => restoreWorkspaceView({ focus: true }));
for (const [stage, selector] of Object.entries(modelSelectors)) {
  for (const id of selector.ids) {
    $(id).addEventListener("change", (event) => void selectRegisteredModel(stage, event.currentTarget.value));
  }
}
$("advanced-diagnostics").addEventListener("toggle", () => { if (selectedView === "live" && $("advanced-diagnostics").open && latestStatus) render(latestStatus); });
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    statusController?.abort(); analyticsController?.abort(); historyController?.abort(); reviewController?.abort();
    historyRequestVersion++; reviewRequestVersion++; historyRequestKey = null; reviewRequestKey = null;
  } else {
    heartbeatRetryAt = 0; historyLoadedRevision = null; reviewLoadedRevision = null; getStatus();
  }
});
const sidebarPreferenceKey = "tamban.sidebarCollapsed";
function applySidebarPreference(collapsed) {
  elements.shell.classList.toggle("sidebar-collapsed", collapsed);
  elements.sidebarToggle.setAttribute("aria-expanded", String(!collapsed));
  const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
  elements.sidebarToggle.setAttribute("aria-label", label);
  elements.sidebarToggle.title = label;
}
try { applySidebarPreference(localStorage.getItem(sidebarPreferenceKey) === "true"); } catch { /* Storage may be disabled. */ }
document.querySelectorAll(".sidebar .nav-item[data-tooltip]").forEach((item) => { item.title = item.dataset.tooltip; });
elements.sidebarToggle.addEventListener("click", () => {
  const collapsed = !elements.shell.classList.contains("sidebar-collapsed");
  applySidebarPreference(collapsed);
  try { localStorage.setItem(sidebarPreferenceKey, String(collapsed)); } catch { /* The toggle remains usable in this window. */ }
});
for (const menu of [$("system-status"), $("dataset-tools"), $("camera-setup")]) {
  document.addEventListener("click", (event) => {
    if (!activePanel && menu.open && !menu.contains(event.target) && event.target !== elements.scrim) menu.open = false;
  });
  menu.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || !menu.open) return;
    menu.open = false;
    menu.querySelector("summary").focus();
  });
}
elements.start.addEventListener("click", () => postControl("/api/inspection/start"));
elements.stop.addEventListener("click", () => postControl("/api/inspection/stop"));
elements.previewMode.addEventListener("click", () => { rawPreview = !rawPreview; detachStream(); if (latestStatus) renderCamera(latestStatus); });
elements.reset.addEventListener("click", () => { if (window.confirm("Reset this session? Live counters will reset. Saved inspection records will remain in the local database.")) postControl("/api/session/reset"); });
elements.uploadMode.addEventListener("click", () => toggleUpload(elements.uploadWorkspace.classList.contains("hidden")));
elements.inspectMasks?.addEventListener("click", () => {
  void inspectUploadMasks();
});
for (const control of [elements.maskPreviewShow, elements.maskPreviewModel1, elements.maskPreviewModel2, elements.maskPreviewMeasurements, elements.maskPreviewCracks, elements.maskPreviewAssociation, elements.maskPreviewOpacity, elements.maskPreviewZoom, elements.brightnessView, elements.crackRedOverlay, elements.crackRejections]) control?.addEventListener("input", () => {
  if (control === elements.maskPreviewZoom && globalThis.ViewerUI) { globalThis.ViewerUI.fitCanvas(); return; }
  if (control === elements.brightnessView && ["grayscale", "oiliness", "color"].includes(control.value) && elements.maskPreviewCracks) elements.maskPreviewCracks.checked = false;
  if (control === elements.maskPreviewAssociation && control.checked && $("media-research")) $("media-research").open = true;
  if (control === elements.crackRedOverlay && control.checked && elements.maskPreviewCracks) elements.maskPreviewCracks.checked = true;
  renderMaskPreview();
});
elements.surfaceExport?.addEventListener("click", exportSurfaceEvidenceCsv);
elements.maskPreviewBoxes?.addEventListener("change", () => { if (elements.maskPreviewBoxes.checked) void setMainViewerMode("boxes"); });
elements.maskPreviewMasks?.addEventListener("change", () => { if (elements.maskPreviewMasks.checked) void setMainViewerMode("masks"); });
elements.maskPreviewFish?.addEventListener("input", () => selectInspectionFish(elements.maskPreviewFish.value, {revealCard: true}));
elements.maskPreviewCanvas?.addEventListener("click", selectMaskPreviewPoint);
elements.maskPreviewCanvas?.addEventListener("dblclick", event => {
  const fish = selectMaskPreviewPoint(event);
  if (fish) void openMaskPreviewFishZoom(fish);
});
elements.maskPreviewCancel?.addEventListener("click", cancelMaskPreview);
elements.liveDisplayBoxes?.addEventListener("input", () => setLiveVisualizationMode("boxes"));
elements.liveDisplayMasks?.addEventListener("input", () => setLiveVisualizationMode("masks"));
elements.closeUpload.addEventListener("click", () => toggleUpload(false));
elements.selectUpload.addEventListener("click", () => { if (!uploadInFlight) elements.uploadInput.click(); });
elements.uploadInput.addEventListener("change", () => setUploadSelection(elements.uploadInput.files?.[0] || null));
for (const eventName of ["dragenter", "dragover"]) {
  elements.uploadMediaStage.addEventListener(eventName, (event) => {
    if (!Array.from(event.dataTransfer?.types || []).includes("Files")) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = uploadInFlight ? "none" : "copy";
    elements.uploadMediaStage.classList.toggle("is-dragging", !uploadInFlight);
  });
}
elements.uploadMediaStage.addEventListener("dragleave", (event) => {
  if (!elements.uploadMediaStage.contains(event.relatedTarget)) {
    elements.uploadMediaStage.classList.remove("is-dragging");
  }
});
elements.uploadMediaStage.addEventListener("drop", (event) => {
  event.preventDefault();
  elements.uploadMediaStage.classList.remove("is-dragging");
  if (uploadInFlight) return;
  const files = event.dataTransfer?.files;
  if (!files?.length) return;
  if (files.length > 1) {
    elements.uploadStatus.textContent = "Select one image or video at a time.";
    return;
  }
  if (!/\.(jpe?g|png|webp|mp4|mov|webm)$/i.test(files[0].name)) {
    elements.uploadStatus.textContent = "Choose JPG, PNG, WebP, MP4, MOV or WebM media.";
    return;
  }
  setUploadSelection(files[0]);
});
elements.uploadImage.addEventListener("load", () => renderFishClickTargets("upload", resultDatasets.upload.rows));
elements.video.addEventListener("load", () => renderFishClickTargets("live", Array.isArray(latestStatus?.active_tracks) ? latestStatus.active_tracks : []));
function refreshFishInspectionLayout() {
  renderFishClickTargets("upload", resultDatasets.upload.rows);
  renderFishClickTargets("live", Array.isArray(latestStatus?.active_tracks) ? latestStatus.active_tracks : []);
  if (!elements.fishZoomModal.classList.contains("hidden")) renderFishZoom();
}
window.addEventListener("resize", refreshFishInspectionLayout);
elements.uploadWorkspace.addEventListener("animationend", refreshFishInspectionLayout);
elements.uploadImage.addEventListener("animationend", refreshFishInspectionLayout);
if (typeof ResizeObserver === "function") {
  const fishInspectionResize = new ResizeObserver(refreshFishInspectionLayout);
  for (const target of [elements.uploadImage, elements.uploadMediaStage, elements.liveMediaStage, elements.fishZoomViewport]) if (target) fishInspectionResize.observe(target);
}
elements.fishZoomClose.addEventListener("click", closeFishZoom);
elements.fishZoomModal.querySelector("[data-fish-zoom-close]").addEventListener("click", closeFishZoom);
elements.fishZoomIn.addEventListener("click", () => { fishZoom.scale = Math.min(6, fishZoom.scale * 1.25); renderFishZoom(); });
elements.fishZoomOut.addEventListener("click", () => { fishZoom.scale = Math.max(.5, fishZoom.scale / 1.25); renderFishZoom(); });
elements.fishZoomReset.addEventListener("click", () => { if (fishZoom.detection) selectFishZoom(fishZoom.detection); });
[elements.fishZoomOriginal, elements.fishZoomAnnotations, elements.fishZoomModel1, elements.fishZoomModel2, elements.fishZoomMask, elements.fishZoomMeasurements, elements.fishZoomCracks].filter(Boolean).forEach((toggle) => toggle.addEventListener("change", renderFishZoom));
elements.fishZoomViewport.addEventListener("click", selectFishZoomCrackPoint);
elements.fishZoomViewport.addEventListener("wheel", (event) => { event.preventDefault(); fishZoom.scale = Math.max(.5, Math.min(6, fishZoom.scale * (event.deltaY < 0 ? 1.1 : .9))); renderFishZoom(); }, {passive: false});
elements.fishZoomViewport.addEventListener("pointerdown", (event) => { fishZoom.dragging = true; fishZoom.suppressCrackClick = false; fishZoom.pointerStartX = event.clientX; fishZoom.pointerStartY = event.clientY; fishZoom.lastX = event.clientX; fishZoom.lastY = event.clientY; elements.fishZoomViewport.classList.add("is-dragging"); elements.fishZoomViewport.setPointerCapture(event.pointerId); });
elements.fishZoomViewport.addEventListener("pointermove", (event) => { if (!fishZoom.dragging) return; if (Math.hypot(event.clientX - fishZoom.pointerStartX, event.clientY - fishZoom.pointerStartY) > 4) fishZoom.suppressCrackClick = true; fishZoom.panX += event.clientX - fishZoom.lastX; fishZoom.panY += event.clientY - fishZoom.lastY; fishZoom.lastX = event.clientX; fishZoom.lastY = event.clientY; renderFishZoom(); });
elements.fishZoomViewport.addEventListener("pointerup", (event) => { fishZoom.dragging = false; elements.fishZoomViewport.classList.remove("is-dragging"); elements.fishZoomViewport.releasePointerCapture(event.pointerId); });
elements.fishZoomViewport.addEventListener("pointercancel", () => { fishZoom.dragging = false; elements.fishZoomViewport.classList.remove("is-dragging"); });
elements.fishZoomModal.addEventListener("keydown", handleFishZoomKeydown);
function playAnnotatedVideoFrames(frames, filename, positions) {
  let frameIndex = 0;
  uploadFramePositions = positions?.[0] || [];
  elements.uploadImage.src = frames[0];
  uploadAnnotatedSource = frames[0];
  elements.uploadImage.alt = `Annotated video analysis result: ${filename}`;
  elements.uploadImage.classList.remove("hidden");
  uploadFrameTimer = setInterval(() => {
    if (document.hidden || elements.uploadWorkspace.classList.contains("hidden")) return;
    frameIndex = (frameIndex + 1) % frames.length;
    uploadFramePositions = positions?.[frameIndex] || [];
    // The image load handler places targets once these pixels are ready.
    elements.uploadFishTargets?.replaceChildren();
    elements.uploadImage.src = frames[frameIndex];
    uploadAnnotatedSource = frames[frameIndex];
  }, 120);
}
async function waitForVideoAnalysis(jobId, requestVersion, upload) {
  while (requestVersion === uploadRequestVersion && upload === selectedUpload) {
    const response = await fetch(`/api/analyze-video/${encodeURIComponent(jobId)}`, {signal: uploadController?.signal});
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
    if (payload.status !== "complete") {
      const progress = Number.isFinite(payload.progress) ? ` ${payload.progress}%` : "";
      const frames = Number.isFinite(payload.processed_frames) ? ` (${payload.processed_frames} frames)` : "";
      updateUploadTimer(`Processing video${progress}${frames}`);
    }
    if (payload.status === "error") throw new Error(payload.error || "Video analysis failed.");
    if (payload.status === "complete") return payload.result;
    await new Promise((resolve) => setTimeout(resolve, 450));
  }
  return null;
}
elements.analyze.addEventListener("click", async () => {
  if (!selectedUpload || uploadInFlight) return;
  const upload = selectedUpload;
  const analysisProfile = elements.uploadAnalysisProfile.value;
  const fullEvidence = analysisProfile === "full";
  setUploadSelection(upload);
  closeFishZoom();
  const requestVersion = ++uploadRequestVersion;
  uploadController?.abort();
  uploadController = new AbortController();
  uploadInFlight = true;
  startUploadTimer();
  elements.analyze.classList.add("is-analyzing");
  const videoUpload = isVideoUpload(upload);
  updateUploadTimer(videoUpload ? "Uploading video" : "Analyzing");
  updateUploadControls();
  try {
    const response = await fetch(videoUpload ? "/api/analyze-video" : "/api/analyze-image", {
      method: "POST",
      headers: {
        "Content-Type": upload.type || "application/octet-stream",
        "X-Filename": upload.name,
        "X-Analysis-Profile": analysisProfile,
        ...(fullEvidence && !videoUpload && inspectionTokens.has(upload)
          ? {"X-Inspection-Token": inspectionTokens.get(upload)} : {}),
      },
      body: upload,
      signal: uploadController.signal,
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
    if (requestVersion !== uploadRequestVersion || upload !== selectedUpload) return;
    const analysis = videoUpload ? await waitForVideoAnalysis(payload.job_id, requestVersion, upload) : payload;
    if (analysis?.inspection_token) inspectionTokens.set(upload, analysis.inspection_token);
    else inspectionTokens.delete(upload);
    if (!analysis) return;
    if (!videoUpload && typeof rememberMaskPreviewAnalysis === "function") rememberMaskPreviewAnalysis(analysis, upload);
    const gradingBackend = analysis.performance?.segmentation_backend || analysis.counting?.segmentation_backend || "";
    const isVideo = videoUpload;
    const isPartPreview = analysis.analysis_mode === "part_preview";
    revokeUploadPreview();
    if (isVideo && Array.isArray(analysis.annotated_frames) && analysis.annotated_frames.length) {
      playAnnotatedVideoFrames(analysis.annotated_frames, upload.name, analysis.frame_tracks);
    } else {
      elements.uploadImage.src = analysis.annotated_image;
      uploadAnnotatedSource = analysis.annotated_image;
      elements.uploadImage.alt = `Annotated analysis result: ${upload.name}`;
      elements.uploadImage.classList.remove("hidden");
    }
    const resultMetadata = {
      source_name: upload.name,
      analyzed_at: analysis.analyzed_at || analysis.source_metadata?.analyzed_at || "",
      analysis_mode: analysis.analysis_mode || "whole_fish",
      model_info: latestStatus?.model_info,
      model2_id: analysis.model2_id || null,
      performance: analysis.performance || analysis.source_metadata?.performance || {},
      counting: analysis.counting || analysis.source_metadata?.counting || null,
      frames_processed: analysis.frames_processed ?? null,
      segmentation_backend_requested: gradingBackend,
      video_job_id: videoUpload ? payload.job_id : null,
      learning_source_id: analysis.learning_source?.source_id || null,
      results_schema_version: analysis.results_schema_version || null,
    };
    let fish = isPartPreview ? [] : analysis.fish;
    let normalizationError = null;
    if (!isPartPreview) {
      try { fish = await normalizeInspectionFish(fish, resultMetadata, analysis.results_schema_version); }
      catch (error) { normalizationError = error instanceof Error ? error.message : "Body width analysis is incomplete; restart the backend and analyze again."; }
    }
    if (requestVersion !== uploadRequestVersion || upload !== selectedUpload) return;
    const elapsed = uploadElapsedSeconds();
    resultMetadata.time_to_result_ms = Math.round(elapsed * 1000);
    renderResultsDashboard(fish, {source: "upload", complete: true, scope: `upload:${requestVersion}`, metadata: {...resultMetadata, normalization_error: normalizationError}});
    globalThis.ViewerUI?.syncAnalysis(analysis);
    renderFishClickTargets("upload", fish);
    elements.resultsSource.querySelector('option[value="upload"]').disabled = false;
    resultsFilter = "All"; selectResultsSource("upload"); mountResultsDashboard(true);
    elements.uploadResults.classList.remove("hidden");
    const retentionIssue = analysis.case_learning_status?.reason;
    $("upload-research-status").textContent = isPartPreview ? "Research exports require whole-fish analysis."
      : retentionIssue || (fish?.length ? "Download grades, timing and evidence for this analysis."
        : "No fish were detected. The CSV records the run outcome.");
    elements.uploadStatus.textContent = normalizationError || (isPartPreview
      ? `Part preview: ${analysis.parts_detected || 0} parts; individual fish grading is unavailable.`
      : `${fullEvidence ? "Full evidence" : "Quick grade"} · ${elapsed.toFixed(1)}s${videoUpload ? ` · ${analysis.frames_processed} sampled frames` : ""}${fullEvidence && gradingBackend === "mobilesam_experimental" ? segmentationCompletionNote(fish) : ""}`);
    if (!isPartPreview) {
      void acceptAutomaticMaskPreview(analysis, upload)
        .then(ready => {
          if (!ready && requestVersion === uploadRequestVersion) renderFeatureCoverage(analysis, null);
        })
        .catch(error => {
          if (requestVersion === uploadRequestVersion) {
            elements.maskPreviewStatus.textContent = `Mask display unavailable: ${error instanceof Error ? error.message : "source image mismatch"}.`;
            renderFeatureCoverage(analysis, null);
          }
        });
    }
  } catch (error) {
    if (requestVersion !== uploadRequestVersion) return;
    const elapsed = uploadElapsedSeconds();
    if (error?.name === "AbortError") {
      elements.uploadStatus.textContent = `Analysis canceled after ${elapsed.toFixed(1)}s`;
    } else {
      elements.uploadStatus.textContent = `${error instanceof Error ? error.message : `${videoUpload ? "Video" : "Image"} analysis failed.`} (${elapsed.toFixed(1)}s)`;
    }
  } finally {
    if (requestVersion !== uploadRequestVersion) return;
    uploadInFlight = false;
    uploadController = null;
    stopUploadTimer();
    elements.analyze.textContent = "Run analysis";
    elements.analyze.classList.remove("is-analyzing");
    updateUploadControls();
  }
});
// Associate each one-use receipt with the selected File until it is released.
const inspectionTokens = new WeakMap();
function pixelBox(box) {
  if (!Array.isArray(box) || box.length < 4) return null;
  const [left, top, right, bottom] = box.slice(0, 4).map(finiteNumber);
  if ([left, top, right, bottom].some((value) => value == null)) return null;
  const width = right - left; const height = bottom - top;
  return width > 0 && height > 0 ? { left, top, right, bottom, width, height, area: width * height } : null;
}
function pixelBoxText(box) {
  const dimensions = pixelBox(box);
  return dimensions ? `${Math.round(dimensions.width)} x ${Math.round(dimensions.height)} px` : "Not available";
}

ensureAnatomicalExportFields();
$("advanced-saved-analytics").addEventListener("toggle", syncAdvancedAnalytics);
$("history-filters").addEventListener("submit", () => { advancedHistoryScope = {}; });
$("history-session-list").addEventListener("click", () => { advancedHistoryScope = {}; }, {capture: true});
$("feature-fusion-mode").addEventListener("change", (event) => postSettings({feature_fusion_mode: event.target.value}));
$("feature-weight-profile").addEventListener("change", (event) => postSettings({feature_weight_profile: event.target.value}));
$("feature-measurement-profile").addEventListener("change", (event) => postSettings({feature_measurement_profile: event.target.value}));
window.TambanInspection = {openHistoricalAnalysis: openHistoryAnalysis};
bindHistoryAnalytics(); elements.historyPrev.addEventListener("click", () => { if (historyState.page > 1) { historyState.page -= 1; loadHistory(); } }); elements.historyNext.addEventListener("click", () => { if (historyState.page < historyState.totalPages) { historyState.page += 1; loadHistory(); } });
elements.resultsSource.addEventListener("change", () => selectResultsSource(elements.resultsSource.value));
for (const grade of ["All", ...sessionGradeBuckets]) $("results-grade-filter").add(new Option(grade === "All" ? "All grades" : grade, grade));
for (const status of ["", "Tracking", "Completed", "Needs review", "Ungraded"]) $("results-status-filter").add(new Option(status || "Any status", status));
$("results-grade-filter").addEventListener("change", event => setResultsGrade(event.target.value));
for (const [id, event] of [["results-search", "input"], ["results-status-filter", "change"], ["results-sort", "change"]]) {
  $(id).addEventListener(event, () => {
    resultsPageSize = 50;
    renderResultsDashboard(null, {renderOnly: true});
  });
}
$("feature-monitor").addEventListener("toggle", renderFeatureCounters);
$("feature-legacy").addEventListener("toggle", () => {
  featureMonitorKey = "";
  recentHistoryKey = null;
  renderResultsDashboard(null, {renderOnly: true});
});
$("results-export-research").addEventListener("click", () => exportResearchDataset());
$("upload-summary-zip").addEventListener("click", () => exportResearchDataset(false, true, false, true));
$("upload-research-zip").addEventListener("click", () => exportResearchDataset(false, true));
$("upload-complete-zip").addEventListener("click", () => exportResearchDataset(false, true, true));
$("upload-research-csv").addEventListener("click", () => exportResultsCsv(true, false));
$("upload-technical-csv").addEventListener("click", () => exportResultsCsv(true, true));
$("export-research-button").addEventListener("click", () => exportResearchDataset(true));
elements.resultsExportCsv.addEventListener("click", () => exportResultsCsv(false, false)); elements.resultsExportPdf.addEventListener("click", exportResultsPdf);
elements.reviewPrev.addEventListener("click", () => { if (reviewState.page > 1) { reviewState.page -= 1; loadReviewQueue(); } }); elements.reviewNext.addEventListener("click", () => { if (reviewState.page < reviewState.totalPages) { reviewState.page += 1; loadReviewQueue(); } });
elements.settingsButton.addEventListener("click", openSettings); elements.closeSettings.addEventListener("click", closeSettings); elements.openConfidence.addEventListener("click", openSettings); elements.closeCameraCalibration.addEventListener("click", closeCameraCalibration); elements.scrim.addEventListener("click", () => { closeSettings(); closeCameraCalibration(); closeExport(); closePanel(elements.uploadWorkspace); });
elements.exportButton.addEventListener("click", () => window.Station ? window.Station.exports() : openExport()); elements.closeExport.addEventListener("click", closeExport); elements.cancelExport.addEventListener("click", closeExport);
$("open-camera-controls").addEventListener("click", openCameraCalibration);
elements.exposureMode.addEventListener("change", () => {
  const manual = elements.exposureMode.value === "manual";
  elements.exposureEv.disabled = !manual;
  if (!manual) { elements.exposureEv.value = "0"; elements.exposureValue.textContent = exposureEvText(0); }
  queueCameraExposure({mode: manual ? "manual" : "auto", ev: manual ? Number(elements.exposureEv.value) : 0});
});
elements.exposureEv.addEventListener("input", () => {
  elements.exposureValue.textContent = exposureEvText(elements.exposureEv.value);
  queueCameraExposure({mode: "manual", ev: Number(elements.exposureEv.value)}, true);
});
elements.exposureEv.addEventListener("change", () => queueCameraExposure({mode: "manual", ev: Number(elements.exposureEv.value)}));
elements.exposureReset.addEventListener("click", () => {
  elements.exposureMode.value = "auto";
  elements.exposureEv.value = "0";
  elements.exposureEv.disabled = true;
  elements.exposureValue.textContent = exposureEvText(0);
  queueCameraExposure({reset: true});
});
elements.calibrationMode.addEventListener("change", () => postCameraSettings({ calibration_mode: elements.calibrationMode.checked }));
  elements.cameraReset.addEventListener("click", () => cameraRequest("/api/camera/reset")); elements.cameraLoadProfile.addEventListener("click", () => cameraRequest("/api/camera/profile/load")); elements.cameraSaveProfile.addEventListener("click", () => cameraRequest("/api/camera/profile/save", undefined, "Inspection profile saved. Record references and explicitly confirm when the physical setup is reviewed.")); elements.cameraLock.addEventListener("click", () => cameraRequest("/api/camera/lock", { locked: !Boolean(cameraCalibrationStatus?.locked) }));
  elements.cameraRecordEmptyReference.addEventListener("click", () => cameraRequest("/api/camera/reference", { scene_type: "empty_conveyor" }, "Empty-conveyor reference recorded. Save the profile before confirmation."));
  elements.cameraRecordFishReference.addEventListener("click", () => cameraRequest("/api/camera/reference", { scene_type: "representative_fish" }, "Representative-fish reference recorded for acquisition monitoring only."));
  elements.cameraConfirmProfile.addEventListener("click", () => {
    const installation = researchInstallationPayload();
    const missing = Object.entries(installation).filter(([, value]) => !value).map(([key]) => key.replaceAll("_", " "));
    if (missing.length) { setCameraCalibrationMessage(`Confirmation needs: ${missing.join(", ")}.`, true); return; }
    cameraRequest("/api/camera/profile/confirm", { operator_confirmed: true, operator_name: elements.cameraOperatorName.value.trim() || null, installation }, "Calibration profile explicitly confirmed. Lock the camera before collecting study data.");
  });
elements.cameraDeviceRefresh.addEventListener("click", () => { void loadCameraDevices(); });
elements.cameraDeviceSelect.addEventListener("change", () => {
  const index = Number.parseInt(elements.cameraDeviceSelect.value, 10);
  if (Number.isInteger(index)) void selectCameraDevice(index);
});
if (elements.liveCameraSelect) elements.liveCameraSelect.addEventListener("change", () => {
  const index = Number.parseInt(elements.liveCameraSelect.value, 10);
  if (Number.isInteger(index)) void selectCameraDevice(index);
});
elements.slider.addEventListener("input", () => setConfidence(elements.slider.value)); elements.slider.addEventListener("change", () => setConfidence(elements.slider.value, true)); elements.confidenceMinus.addEventListener("click", () => setConfidence(Number(elements.slider.value) - 1, true)); elements.confidencePlus.addEventListener("click", () => setConfidence(Number(elements.slider.value) + 1, true)); elements.resetConfidence.addEventListener("click", () => setConfidence(defaultConfidence * 100, true));
elements.qualitySlider.addEventListener("input", () => setQualityConfidence(elements.qualitySlider.value)); elements.qualitySlider.addEventListener("change", () => setQualityConfidence(elements.qualitySlider.value, true)); elements.qualityConfidenceMinus.addEventListener("click", () => setQualityConfidence(Number(elements.qualitySlider.value) - 1, true)); elements.qualityConfidencePlus.addEventListener("click", () => setQualityConfidence(Number(elements.qualitySlider.value) + 1, true)); elements.resetQualityConfidence.addEventListener("click", () => setQualityConfidence(defaultQualityConfidence * 100, true));
elements.debugRuntimeEnabled.addEventListener("change", () => postRuntimeDiagnostics({ enabled: elements.debugRuntimeEnabled.checked }));
elements.debugPause.addEventListener("click", () => postRuntimeDiagnostics({ paused: !Boolean(latestStatus?.runtime_diagnostics?.paused) }));
Object.entries(overlayControls).forEach(([name, controls]) => controls.filter(Boolean).forEach((control) => control.addEventListener("change", () => setOverlay(name, control.checked))));
function selectedExportRange() { return document.querySelector("input[name=export-range]:checked").value; }
function anatomicalVerificationExportFields() {
  return ["anatomical_verification_status", "anatomical_secondary_activated", "anatomical_automatic_rejection",
    "anatomical_missing_regions", "anatomical_rejection_reason", "anatomical_verification_reason", "anatomical_verification",
    ...["head", "body"].flatMap(region => [`model2_${region}_detected`, `model2_${region}_detection_status`,
      `model2_${region}_detection_confidence`, `${region}_anatomical_state`, `${region}_anatomical_source`,
      `${region}_anatomical_confidence`, `${region}_anatomical_reason`]),
    "anatomical_fish_id", "anatomical_frame_id", "anatomical_review_reason", "anatomical_uncertainty_causes", "needs_review_reason",
    "model2_tail_detected", "model2_tail_detection_status", "model2_tail_detection_confidence", "anatomical_geometry_caveat",
    ...["head", "body"].flatMap(region => [`${region}_anatomical_evidence_summary`, `${region}_anatomical_evidence`])];
}
function ensureAnatomicalExportFields() {
  const container = document.querySelector(".export-fields");
  if (!container || container.querySelector('input[value="anatomical_verification"]')) return;
  const label = document.createElement("label");
  const input = document.createElement("input"); input.type = "checkbox"; input.value = "anatomical_verification"; input.checked = true;
  label.append(input, document.createTextNode(" Head / Body verification, optional Tail, supporting evidence and review reason")); container.append(label);
}
function syncExportRangeControls() {
  const range = selectedExportRange();
  elements.dateRange.classList.toggle("hidden", range !== "custom");
  elements.exportSession.multiple = range === "selected_sessions";
  elements.exportSessionRange.classList.toggle("hidden", !["specific_session", "selected_sessions"].includes(range));
  if (range === "specific_session" && !exportSessionsLoading && (elements.exportSession.disabled || !elements.exportSession.options.length)) void loadExportSessions();
  updateExportSelection();
}
document.querySelectorAll("input[name=export-range]").forEach((input) => input.addEventListener("change", syncExportRangeControls));
function exportScope() {
  const range = selectedExportRange();
  const custom = range === "custom";
  const specificSession = range === "specific_session";
  const start = custom ? elements.exportStartDate.value || null : null;
  const end = custom ? elements.exportEndDate.value || null : null;
  const payload = { range: specificSession ? "current_session" : range, start_date: start, end_date: end };
  if (start && end && start > end) return { error: "Start date must be on or before end date." };
  if (["latest_completed", "selected_sessions", "current_session"].includes(range)) {
    if (exportSessionsLoading) return {error: "Loading inspection runs..."};
    if (range === "selected_sessions") {
      payload.range = "current_session";
      payload.session_ids = [...elements.exportSession.selectedOptions].map(option => option.value).filter(Boolean);
      if (!payload.session_ids.length) return {error: "Select at least one session."};
    } else {
      payload.range = "current_session";
      payload.session_id = range === "latest_completed" ? latestCompletedId : latestStatus?.durable_session?.session_id;
      if (!payload.session_id) return {error: "No matching session. Choose another run."};
    }
  }
  if (specificSession) {
    if (exportSessionsLoading) return { error: "Loading inspection runs…" };
    if (exportSessionsError || elements.exportSession.disabled || !elements.exportSession.value) {
      return { error: exportSessionsError || "Choose an inspection run." };
    }
    payload.session_id = elements.exportSession.value;
  }
  return { payload };
}
function updateExportSelection({ preserveFeedback = false } = {}) {
  const hasFields = $("export-all-evidence").checked || Boolean(document.querySelector(".export-fields input:checked"));
  const { error, payload } = exportScope();
  const selected = payload?.session_ids || [payload?.session_id];
  const preview = exportChoices.filter(row => selected.includes(row.session_id));
  $("export-scope-summary").textContent = preview.map(row =>
    `${row.started_at} / ${row.session_id} / ${row.event_count} completed`).join("\n");
  const unavailable = exportInFlight || researchExportInFlight || Boolean(error);
  $("confirm-export-button").disabled = unavailable || !hasFields;
  $("export-research-button").disabled = unavailable;
  $("export-fields-error").classList.toggle("hidden", hasFields);
  if (!preserveFeedback && !exportInFlight && !researchExportInFlight) $("export-feedback").textContent = error || "";
}
elements.exportForm.addEventListener("change", updateExportSelection);
elements.exportForm.addEventListener("input", updateExportSelection);
elements.exportForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (exportInFlight || researchExportInFlight) return;
  const fields = [...document.querySelectorAll(".export-fields input:checked")].map((input) => input.value);
  if (fields.includes("provisional_grade")) fields.push(...["grade","provisional_score","provisional_support_percent",
    "provisional_display","primary_withholding_code","primary_withholding_reason","additional_blocking_reasons",
    "verdict_reason_code","verdict_reason","reason_codes","decision_audit"].filter(field=>!fields.includes(field)));
  if (fields.includes("anatomical_verification")) fields.push(...anatomicalVerificationExportFields().filter(field => !fields.includes(field)));
  const completeAnalysis = $("export-all-evidence").checked;
  const invalidSelection = !completeAnalysis && !fields.length;
  $("export-fields-error").classList.toggle("hidden", !invalidSelection);
  if (invalidSelection) return;
  const scope = exportScope();
  if (scope.error) { updateExportSelection(); return; }
  const payload = {
    ...scope.payload,
    format: document.querySelector("input[name=export-format]:checked").value,
    fields,
    complete_analysis: completeAnalysis,
  };
  exportInFlight = true;
  updateExportSelection({ preserveFeedback: true });
  $("export-feedback").textContent = "Preparing export…";
  try {
    const response = await fetch("/api/export", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    if (!response.ok) { const error = await response.json(); throw new Error(error.detail || "Export failed."); }
    const blob = await response.blob();
    const anchor = document.createElement("a");
    const disposition = response.headers.get("content-disposition") || "";
    const name = disposition.match(/filename="?([^";]+)"?/)?.[1] || `sardinella_inspection.${payload.format}`;
    anchor.href = URL.createObjectURL(blob); anchor.download = name; document.body.append(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(anchor.href); closeExport();
  } catch (error) {
    $("export-feedback").textContent = error instanceof Error ? `Export unavailable: ${error.message}` : "Export unavailable.";
  } finally {
    exportInFlight = false;
    updateExportSelection({ preserveFeedback: true });
  }
});

function showLanLogin() {
  $("lan-logout").classList.add("hidden");
  const dialog = $("lan-login-dialog"); if (!dialog.open) dialog.showModal();
}
$("lan-login-dialog").addEventListener("cancel", (event) => event.preventDefault());
$("lan-login-form").addEventListener("submit", async (event) => {
  event.preventDefault(); const token = $("lan-token").value; $("lan-token").value = ""; $("lan-login-message").textContent = "Signing in...";
  try {
    const response = await fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }) });
    const data = await response.json(); if (!response.ok) throw new Error(data.detail || "Sign-in failed.");
    lanCsrf = data.csrf_token; $("lan-login-message").textContent = ""; $("lan-login-dialog").close();
    $("lan-logout").textContent = `Sign out (${data.role})`; $("lan-logout").classList.remove("hidden");
    restoreWorkspaceView();
    void loadModelSelector();
    void loadCameraDevices();
    getStatus();
  } catch (error) { $("lan-login-message").textContent = error instanceof Error ? error.message : "Sign-in failed."; }
});
$("lan-logout").addEventListener("click", async () => {
  try {
    const response = await fetch("/api/auth/logout", { method: "POST" });
    if (!response.ok) throw new Error("Sign out failed.");
    lanCsrf = null; detachStream(); showLanLogin();
  } catch (_) { $("lan-logout").textContent = "Sign out failed; try again"; }
});
async function initializeLanSecurity() {
  try {
    const response = await fetch("/api/auth/mode", { cache: "no-store" }); if (!response.ok) throw new Error("Security profile unavailable.");
    lanEnabled = Boolean((await response.json()).lan_security); lanReady = true;
    if (lanEnabled) {
      const sessionResponse = await fetch("/api/auth/session", { cache: "no-store" });
      if (sessionResponse.ok) { const session = await sessionResponse.json(); lanCsrf = session.csrf_token; $("lan-logout").textContent = `Sign out (${session.role})`; $("lan-logout").classList.remove("hidden"); }
      else showLanLogin();
    }
    if (!lanEnabled || lanCsrf) {
      restoreWorkspaceView();
      void loadModelSelector();
      void loadCameraDevices();
    }
    getStatus();
  } catch (_) { lanReady = false; setTimeout(initializeLanSecurity, 3000); }
}
initializeLanSecurity(); setInterval(getStatus, 900); setInterval(loadResultsDashboard, 2500);
