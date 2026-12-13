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
  cameraPill: $("camera-pill"), modelPill: $("model-pill"), devicePill: $("device-pill"), liveModelSelector: $("live-model-selector"),
  alert: $("alert"), alertTitle: $("alert-title"), alertCopy: $("alert-copy"), alertDetails: $("alert-details"),
  liveBadge: $("live-badge"), inspectionState: $("inspection-state"), webcam: $("webcam-button"), liveCameraSelect: $("live-camera-select"), start: $("start-button"), emptyStart: $("empty-start-button"), reset: $("reset-button"),
  video: $("video-feed"), placeholder: $("video-placeholder"), placeholderTitle: $("placeholder-title"), placeholderCopy: $("placeholder-copy"), liveMediaStage: $("live-media-stage"), liveFishTargets: $("live-fish-targets"),
  feedFps: $("feed-fps"), feedResolution: $("feed-resolution"), previewMode: $("preview-mode-button"), previewDescription: $("preview-mode-description"),
  resultEmpty: $("result-empty"), resultActive: $("result-active"), resultEmptyTitle: $("result-empty-title"), resultEmptyCopy: $("result-empty-copy"),
  decision: $("decision"), resultFish: $("result-fish"), resultLabel: $("result-label"), confidence: $("confidence"), confidenceBar: $("confidence-bar"), resultProcessing: $("result-processing"), resultTime: $("result-time"), latestFeatures: $("latest-feature-list"), classificationPolicy: $("classification-policy"),
  latestVerdictDetails: $("latest-verdict-details"), latestVerdictStatus: $("latest-verdict-status"), latestVerdictReason: $("latest-verdict-reason"), latestDetectionConfidence: $("latest-detection-confidence"), latestModel2Evidence: $("latest-model2-evidence"), latestCoverage: $("latest-coverage"), latestEffectiveWeights: $("latest-effective-weights"),
  uploadMode: $("upload-mode-button"), closeUpload: $("close-upload-button"), uploadWorkspace: $("upload-workspace"), uploadInput: $("upload-input"), selectUpload: $("select-upload-button"), uploadFileName: $("upload-file-name"), analyze: $("analyze-button"), uploadStatus: $("upload-status"), uploadProgress: $("upload-analysis-progress"), uploadImage: $("upload-result-image"), uploadVideo: $("upload-result-video"), uploadResults: $("upload-results"), uploadMediaStage: $("upload-media-stage"), uploadFishTargets: $("upload-fish-targets"),
  uploadDropZone: $("upload-drop-zone"), removeUpload: $("remove-upload-button"), uploadFileDetails: $("upload-file-details"), uploadViewerEmpty: $("upload-viewer-empty"),
  segmentationOptions: $("upload-segmentation-options"), segmentationExperiment: $("upload-mobilesam"), segmentationNote: $("upload-segmentation-note"), inspectMasks: $("inspect-upload-masks"),
  maskPreview: $("upload-mask-preview"), maskPreviewCanvas: $("upload-mask-canvas"), maskPreviewStatus: $("upload-mask-status"), maskPreviewShow: $("upload-mask-show"), maskPreviewModel1: $("upload-mask-model1"), maskPreviewModel2: $("upload-mask-model2"), maskPreviewOpacity: $("upload-mask-opacity"), maskPreviewOpacityValue: $("upload-mask-opacity-value"), maskPreviewFish: $("upload-mask-fish"), maskPreviewZoom: $("upload-mask-zoom"), maskPreviewCancel: $("upload-mask-cancel"), maskPreviewLegend: $("upload-mask-legend"),
  maskPreviewBoxes: $("upload-display-boxes"), maskPreviewMasks: $("upload-display-masks"), maskPreviewCracks: $("upload-mask-cracks"), maskPreviewMeasurements: $("upload-mask-measurements"), maskPreviewEvidence: $("upload-mask-evidence"), maskPreviewCrackDetails: $("upload-crack-details"),
  maskPreviewAssociation: $("upload-association-debug"), maskPreviewAssociationStatus: $("upload-association-debug-status"), maskPreviewAssociationLegend: $("upload-association-debug-legend"), maskPreviewOverlayStatus: $("upload-mask-overlay-status"),
  maskPreviewViewport: $("upload-mask-viewport"),
  maskPreviewLoading: $("upload-mask-loading"),
  liveDisplayBoxes: $("live-display-boxes"), liveDisplayMasks: $("live-display-masks"),
  fishZoomModal: $("fish-zoom-modal"), fishZoomClose: $("fish-zoom-close"), fishZoomViewport: $("fish-zoom-viewport"), fishZoomCanvas: $("fish-zoom-canvas"), fishZoomTitle: $("fish-zoom-title"), fishZoomSubtitle: $("fish-zoom-subtitle"), fishZoomLevel: $("fish-zoom-level"), fishZoomDetails: $("fish-zoom-details"), fishZoomChoices: $("fish-zoom-choices"), fishZoomIn: $("fish-zoom-in"), fishZoomOut: $("fish-zoom-out"), fishZoomReset: $("fish-zoom-reset"), fishZoomOriginal: $("fish-zoom-original"), fishZoomAnnotations: $("fish-zoom-annotations"), fishZoomModel1: $("fish-zoom-model1"), fishZoomModel2: $("fish-zoom-model2"), fishZoomMask: $("fish-zoom-mask"), fishZoomCracks: $("fish-zoom-cracks"),
  fishZoomMeasurements: $("fish-zoom-measurements"),
  maskPreviewBrightness: $("upload-mask-brightness"), fishZoomBrightness: $("fish-zoom-brightness"),
  kpiGrid: $("kpi-grid"), featureCounterGrid: $("feature-counter-grid"), threshold: $("threshold"), openConfidence: $("open-confidence-button"),
  gradeChartEmpty: $("grade-chart-empty"), gradeChart: $("grade-chart"), gradeDonut: $("grade-donut"), gradeTotal: $("grade-total"), gradeLegend: $("grade-legend"),
  featureChartEmpty: $("feature-chart-empty"), featureChart: $("feature-chart"), throughputChartEmpty: $("throughput-chart-empty"), throughputChart: $("throughput-chart"), throughputLine: $("throughput-line"), throughputCaption: $("throughput-caption"),
  confidenceChartEmpty: $("confidence-chart-empty"), confidenceChart: $("confidence-chart"), averageGradeConfidence: $("average-grade-confidence"),
  recentEmpty: null, recentWrap: null, recentHistoryBody: null, viewAll: $("view-all-button"), resultsDashboard: $("recent-inspections"), resultsSource: $("results-source"), resultsCounts: $("results-counts"), resultsGroups: $("results-groups"), resultsSummary: $("results-summary"), resultsExportCsv: $("results-export-csv"), resultsExportPdf: $("results-export-pdf"),
  historyEmpty: $("history-empty"), historyWrap: $("history-table-wrap"), historyBody: $("history-body"), historySession: $("history-session"), historySearch: $("history-search"), historyGrade: $("history-grade"), historyFeature: $("history-feature"), historyConfidence: $("history-confidence"), historyFilter: $("history-filter-button"), historyPrev: $("history-prev"), historyNext: $("history-next"), historyPage: $("history-page"),
  reviewEmpty: $("review-empty"), reviewWrap: $("review-table-wrap"), reviewBody: $("review-body"), reviewPrev: $("review-prev"), reviewNext: $("review-next"), reviewPage: $("review-page"),
  exportButton: $("export-button"), sidebarExport: $("sidebar-export"), exportModal: $("export-modal"), exportForm: $("export-form"), closeExport: $("close-export-button"), cancelExport: $("cancel-export-button"), dateRange: $("date-range"), exportSessionRange: $("export-session-range"), exportSession: $("export-session"), exportSessionStatus: $("export-session-status"), exportStartDate: $("export-start-date"), exportEndDate: $("export-end-date"),
  settingsButton: $("settings-button"), sidebarSettings: $("sidebar-settings"), settingsDrawer: $("settings-drawer"), closeSettings: $("close-settings-button"), scrim: $("scrim"),
  cameraCalibrationDrawer: $("camera-calibration-drawer"), closeCameraCalibration: $("close-camera-calibration-button"),
  openCameraControls: $("open-camera-controls"), exposureMode: $("camera-exposure-mode"), exposureEv: $("camera-exposure-ev"), exposureValue: $("camera-exposure-value"), exposureReset: $("camera-exposure-reset"), exposureSource: $("camera-exposure-source"), exposureStatus: $("camera-exposure-status"),
  cameraDeviceName: $("camera-device-name"), cameraConnection: $("camera-connection"), cameraLockBadge: $("camera-lock-badge"), cameraCaptureResolution: $("camera-capture-resolution"), cameraProcessingResolution: $("camera-processing-resolution"), cameraHardwareFps: $("camera-hardware-fps"), cameraBackend: $("camera-backend"), cameraProfileName: $("camera-profile-name"), cameraLockState: $("camera-lock-state"),
  calibrationMode: $("calibration-mode-toggle"), cameraControlNote: $("camera-control-note"), cameraControlList: $("camera-control-list"), imageStatistics: $("image-statistics-section"), statFrameBrightness: $("stat-frame-brightness"), statFishBrightness: $("stat-fish-brightness"), statBackgroundBrightness: $("stat-background-brightness"), statContrast: $("stat-contrast"), cameraConditionWarning: $("camera-condition-warning"),
  cameraReset: $("camera-reset-button"), cameraLoadProfile: $("camera-load-profile-button"), cameraSaveProfile: $("camera-save-profile-button"), cameraLock: $("camera-lock-button"), cameraCalibrationMessage: $("camera-calibration-message"),
  cameraDeviceSelect: $("camera-device-select"), cameraDeviceRefresh: $("camera-device-refresh-button"), cameraDeviceNote: $("camera-device-note"),
  cameraProfileConfirmation: $("camera-profile-confirmation"), cameraRecordEmptyReference: $("camera-record-empty-reference-button"), cameraRecordFishReference: $("camera-record-fish-reference-button"), cameraOperatorName: $("camera-operator-name"), cameraInstallationDeviceIdentity: $("camera-install-device-identity"), cameraInstallationHeight: $("camera-install-camera-height"), cameraInstallationAngle: $("camera-install-camera-angle"), cameraInstallationConveyor: $("camera-install-conveyor-position"), cameraInstallationLighting: $("camera-install-lighting-position"), cameraConfirmProfile: $("camera-confirm-profile-button"),
  slider: $("confidence-slider"), settingsThreshold: $("settings-threshold"), confidenceMinus: $("confidence-minus"), confidencePlus: $("confidence-plus"), resetConfidence: $("reset-confidence-button"),
  qualitySlider: $("quality-confidence-slider"), settingsQualityThreshold: $("settings-quality-threshold"), qualityConfidenceMinus: $("quality-confidence-minus"), qualityConfidencePlus: $("quality-confidence-plus"), resetQualityConfidence: $("reset-quality-confidence-button"),
  detectorModelName: $("detector-model-name"), detectorModelStatus: $("detector-model-status"), detectorCheckpoint: $("detector-checkpoint"), detectorDevice: $("detector-device"), detectorThreshold: $("detector-threshold"),
  segmenterModelName: $("segmenter-model-name"), segmenterModelStatus: $("segmenter-model-status"), segmenterCheckpoint: $("segmenter-checkpoint"), segmenterDevice: $("segmenter-device"), segmenterInference: $("segmenter-inference"), model2Selector: $("model2-selector"), model2SelectorStatus: $("model2-selector-status"),
  settingsResolution: $("settings-resolution"), settingsFps: $("settings-fps"), settingsQualityMode: $("settings-quality-mode"), settingsQualityInterval: $("settings-quality-interval"), settingsQualityRoiPadding: $("settings-quality-roi-padding"),
  runtimeDiagnostics: $("runtime-diagnostics"), runtimeDiagnosticsNote: $("runtime-diagnostics-note"), runtimeDiagnosticsValues: $("runtime-diagnostics-values"), debugRuntimeEnabled: $("debug-runtime-enabled"), debugPause: $("debug-pause-button"), hardNegativeList: $("hard-negative-list"),
  debugModel2Raw: $("debug-model2-raw"), debugModel2Associated: $("debug-model2-associated"), debugModel2Rejected: $("debug-model2-rejected"), debugModel2Labels: $("debug-model2-labels"), debugRoiBoundary: $("debug-roi-boundary"),
};

const overlayControls = {
  part_overlays: [$("toggle-part-overlays"), $("settings-part-overlays")], damage_overlays: [$("toggle-damage-overlays")], fish_measurements: [$("toggle-measurement-overlays")], fish_brightness: [$("toggle-fish-brightness")], fish_ids: [$("toggle-fish-ids"), $("settings-fish-ids")],
  grades: [$("toggle-grades"), $("settings-grades")], confidence: [$("toggle-confidence"), $("settings-confidence")],
  features: [$("toggle-features"), $("settings-features")], outlines: [$("toggle-outlines"), $("settings-outlines")],
  model2_raw_boxes: [$("debug-model2-raw")], model2_associated_boxes: [$("debug-model2-associated")],
  model2_rejected_boxes: [$("debug-model2-rejected")], model2_labels: [$("debug-model2-labels")], roi_boundary: [$("debug-roi-boundary")],
};
const viewMeta = {
  live: ["Live Inspection", "Real-time Sardinella Lemuru quality inspection"],
  capture: ["Camera Capture", "Raw research photos, session provenance and local backup"],
  annotation: ["Dataset Annotation", "Local proposals, anatomical review and verified training exports"],
  history: ["Inspection History", "Fish inspection records by session"],
  analytics: ["Analytics", "Saved inspection activity, grading evidence and processing performance"],
  review: ["Review Queue", "Ungraded fish that need an operator decision"],
  model: ["Model", "Local inference availability and operator-safe configuration"],
};
const theme = getComputedStyle(document.documentElement);
const gradeColors = Object.freeze({"Class A": "#087664", "Class B": "#175cba", "Class C": "#b54d0a", "Rejected": "#b52e40", "Ungraded": "#546c7a"});
// The backend treats these as an exclusive partition of every counted fish.
const sessionGradeBuckets = ["Class A", "Class B", "Class C", "Rejected", "Ungraded"];

let latestStatus = null;
let analyticsSnapshot = null;
let analyticsSnapshotKey = null;
let analyticsRequestInFlight = false;
let analyticsController = null;
let streamAttached = false;
let streamReady = false;
let rawPreview = false;
let selectedUpload = null;
let uploadInFlight = false;
let uploadSelectionVersion = 0;
let uploadRequestVersion = 0;
let uploadController = null;
let uploadTimer = null;
let uploadStartedAt = 0;
let uploadPreviewUrl = null;
let uploadFrameTimer = null;
let uploadAnnotatedSource = null;
const uploadMaskPreview = {data: null, image: null, file: null, version: 0, controller: null, inFlight: false, timer: null, startedAt: 0, analysisToken: null, analysisFile: null, mainMedia: null, selectedCrack: null};
const fishZoom = { image: null, detection: null, detections: [], source: "", crop: null, scale: 1, panX: 0, panY: 0, dragging: false, lastX: 0, lastY: 0, previousFocus: null, frameId: null, nativeWidth: null, nativeHeight: null };
const viewerTransforms = {live: {x: 0, y: 0}, upload: {x: 0, y: 0}};
const viewerFishFocus = {live: null, upload: null};
const viewerFocusContexts = {live: null, upload: null};
let lastTouchFishZoom = -Infinity;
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
let partQualityChart = null;
let colorTrendChart = null;
let decisionTimingChart = null;
let statusRequestInFlight = false;
let statusController = null;
let cameraCalibrationStatus = null;
let exposureTimer = null, exposurePending = null, exposureRequestInFlight = false;
let exposureRefreshInFlight = false, exposureLastRefresh = 0, exposureRevision = 0;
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
let renderedAnalytics = null;
let cameraRenderKey = null;
let alertRenderKey = null;
let latestEvidenceKey = null;
let recentHistoryKey = null;
let resultsFilter = "All";
let resultsEvents = [];
let resultsRenderedFilter = null;
let resultsSource = "live";
let renderedResultsSource = "live";
const resultDatasets = {live: {scope: "", rows: [], metadata: {}}, upload: {scope: "", rows: [], metadata: {}}};
const resultDisclosureStates = new Map();
const resultsHomeAnchor = document.createComment("Unified inspection results location");
elements.resultsDashboard.before(resultsHomeAnchor);
let historyRowsKey = null;
let reviewRowsKey = null;
let modelSelectorModels = [];
let modelSelectorLoading = false;
let modelSelectorChanging = false;
const cameraControlTimers = new Map();
const kpiCards = new Map();
const secondaryKpiCards = new Map();
const featureCards = new Map();
const PREVIEW_IMAGE_LOAD_WINDOW_MS = 5000;
const PREVIEW_IMAGE_LOAD_SAMPLE_LIMIT = 300;
// Existing detectors and the separately grouped V3 segmentation checkpoints.
// Display names, compatibility, and availability always come from the model registry.
const MODEL2_SELECTOR_IDS = ["yolo26m_partdet", "fasterrcnn_r50fpn_v2", "effnetv2m_retinanet", "yolo26_v3_seg", "resnet50_maskrcnn_v3", "efficientnet_maskrcnn_v3"];
const MODEL2_V3_IDS = new Set(["yolo26_v3_seg", "resnet50_maskrcnn_v3", "efficientnet_maskrcnn_v3"]);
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
  element.className = `compact-status ${stateClass(state)}`;
  element.replaceChildren(document.createElement("i"), Object.assign(document.createElement("b"), { textContent: label }), Object.assign(document.createElement("em"), { textContent: value }));
}
function setText(id, value) { const element = $(id); if (element) element.textContent = value; }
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
function fishZoomGrade(fish) {
  if (typeof aiFinalGrade === "function") return aiFinalGrade(fish);
  const analysis = fish?.analysis || fish?.quality_analysis || {}, fusion = analysis.feature_fusion;
  const grade = fusion?.schema_version === "feature_fusion_v1" ? fusion.final_grade
    : [fish?.ai_final_grade, analysis.ai_final_grade, fish?.final_grade, analysis.final_grade, fish?.quality, analysis.quality, fish?.final_class, fish?.grade].find(value => value != null && value !== "");
  return ["Class A", "Class B", "Class C", "Rejected", "Ungraded"].includes(grade) ? grade : "Ungraded";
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
  // Hit targets use the same contain/cover scale as the annotated media,
  // including its zoom and translation.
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
  if (kind === "upload" && (media.classList?.contains("hidden") || (elements.maskPreviewViewport && !elements.maskPreviewViewport.classList.contains("hidden")))) { targetLayer.replaceChildren(); return; }
  const nativeSource = kind === "upload" && uploadMaskPreview.file === selectedUpload ? maskPreviewSource(uploadMaskPreview.data) : null;
  const geometry = fishZoomGeometry(media, stage, nativeSource);
  if (!geometry) { targetLayer.replaceChildren(); return; }
  const previous = new Map(Array.from(targetLayer.children || []).map(target => [target.dataset.fishId, target]));
  detections.filter((fish) => fishZoomBox(fish?.bbox)).forEach((fish) => {
    const [left, top, right, bottom] = fishZoomBox(fish.bbox);
    const identity = String(fishZoomId(fish));
    const reused = previous.get(identity);
    const target = reused || document.createElement("button"); target.type = "button"; target.className = "fish-click-target";
    previous.delete(identity); target.inspectionFish = fish;
    target.style.left = `${geometry.left + left * geometry.scale}px`; target.style.top = `${geometry.top + top * geometry.scale}px`;
    target.style.width = `${Math.max(18, (right - left) * geometry.scale)}px`; target.style.height = `${Math.max(18, (bottom - top) * geometry.scale)}px`;
    const grade = fishZoomGrade(fish), color = gradeColors[grade] || gradeColors.Ungraded;
    target.dataset.fishId = String(fishZoomId(fish)); target.dataset.grade = grade;
    target.dataset.label = `Fish #${fishZoomId(fish)} · ${grade}`;
    target.style.borderColor = color; target.style.color = color;
    target.setAttribute("aria-label", `Select ${target.dataset.label}`);
    target.title = `${target.dataset.label}. Double-click, or press Shift+Enter or Z, to zoom this fish.`;
    target.setAttribute("aria-pressed", String(targetLayer.dataset.selection === String(fishZoomId(fish))));
    target.classList.toggle("is-selected", targetLayer.dataset.selection === String(fishZoomId(fish)));
    if (!reused) {
      target.addEventListener("click", (event) => {
        event.stopPropagation();
        selectInspectionFish(fishZoomId(target.inspectionFish), {revealCard: true, source: kind});
      });
      target.addEventListener("dblclick", event => {
        event.preventDefault(); event.stopPropagation();
        if (performance.now() - lastTouchFishZoom > 500) focusInspectionFish(kind, target.inspectionFish);
      });
      target.addEventListener("keydown", event => {
        if (event.key.toLowerCase() === "z" || event.key === "Enter" && event.shiftKey) {
          event.preventDefault(); event.stopPropagation(); focusInspectionFish(kind, target.inspectionFish);
        }
      });
      targetLayer.append(target);
    }
  });
  for (const stale of previous.values()) stale.remove?.();
  if (targetLayer.dataset.selection && !detections.some(fish => String(fishZoomId(fish)) === targetLayer.dataset.selection)) delete targetLayer.dataset.selection;
  if (typeof syncFishZoomActions === "function") syncFishZoomActions();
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
  const segmentation = event?.analysis?.segmentation || event?.quality_analysis?.segmentation || {};
  const isExperimental = segmentation.backend === "mobilesam_experimental" || segmentation.experimental === true;
  const reasons = Array.isArray(segmentation.reasons) ? segmentation.reasons.filter(Boolean).join("; ") : segmentation.reason || "";
  const score = segmentation.mask_score_unvalidated ?? segmentation.mask_score;
  const timings = segmentation.timings || {};
  const ms = value => typeof value === "number" && Number.isFinite(value) && value >= 0 ? `${Number(value.toFixed(3))} ms` : "Unavailable: not recorded";
  const ownership = String(segmentation.ownership_status || "unavailable").replaceAll("_", " ");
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
    ["Mask effect on grading", "None; experimental mask-assisted association is shadow evidence only"],
    ["Shadow ownership", segmentation.shadow_association ? "Recorded for comparison; not applied to the active verdict" : "Unavailable: no shadow association recorded"],
  ];
}
function segmentationCompletionNote(fish) {
  const records = Array.isArray(fish) ? fish : [];
  if (!records.length) return "; no fish detected, so no candidate mask was requested";
  const unavailable = records.filter(item => /unavailable|error|missing|disabled/i.test(String(item.analysis?.segmentation?.status || "unavailable"))).length;
  if (unavailable) return `; MobileSAM unavailable for ${unavailable} of ${records.length} fish, see each mask explanation`;
  const unreliable = records.filter(item => /unreliable|ambiguous|conflict|reject/i.test(String(item.analysis?.segmentation?.ownership_status || item.analysis?.segmentation?.status || ""))).length;
  return unreliable ? `; ${unreliable} experimental mask${unreliable === 1 ? " requires" : "s require"} ownership review, grading is unchanged` : "; experimental candidates are unvalidated and do not change grades";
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
  return [["Fish ID", `#${fishZoomId(fish)}`], ["Original AI Grade", fishZoomGrade(fish)], ["Human-Verified Grade", globalThis.TambanFeatureMonitor?.gradeSources(fish).human_verified_grade || "Not reviewed"], ["Learning-Assisted Grade", globalThis.TambanFeatureMonitor?.gradeSources(fish).learning_assisted_grade || "Unavailable"], ["Original AI support", Number.isFinite(Number(confidence)) ? formatPercent(Number(confidence) * 100) : "—"], ["Dimensions", box ? `${Math.round(box[2] - box[0])} × ${Math.round(box[3] - box[1])} px` : "—"], ["Association", associationText], ["Ownership evidence", ownershipNote], ["Structural damage", damageText], ...maskRows];
}
function renderFishZoomDetails(fish) {
  elements.fishZoomDetails.replaceChildren();
  const rows = fishZoomDetailRows(fish);
  if (fishZoomAnalysis(fish).segmentation?.backend === "mobilesam_experimental") rows.push(["Candidate overlay", segmentationOverlayEvidence(fish, fishZoom.frameId, fishZoom.nativeWidth, fishZoom.nativeHeight).reason]);
  if (typeof inspectionFishEvidenceEntry === "function" && typeof measurementOverlayEvidence === "function" && typeof crackOverlayEvidence === "function") {
    const source = {width: fishZoom.nativeWidth, height: fishZoom.nativeHeight, frameId: fishZoom.frameId};
    const entry = inspectionFishEvidenceEntry(fish);
    const geometry = measurementOverlayEvidence(entry, source), cracks = crackOverlayEvidence(entry, source);
    const number = value => typeof value === "number" && Number.isFinite(value) && value >= 0 ? String(Number(value.toFixed(3))) : "Unavailable";
    rows.push(["Geometry", geometry.status], ["Geometry reliability", geometry.reason]);
    const whole=Boolean(entry.analysis?.whole_fish_feature_measurements);
    for (const [label, key] of whole?[["Length / height (px)","fish_length_px"],["Maximum silhouette width (px)","max_perpendicular_width_px"],["Median silhouette width (px)","median_perpendicular_width_px"],["Width / length","anatomical_width_to_length_ratio"]]:[["Length (px)", "fish_length_px"], ["Maximum Body width (px)", "max_body_width_px"], ["Representative Body width (px)", "representative_body_width_px"], ["Body width / fish length", "relative_width_ratio"]]) {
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
  globalThis.TambanLearning?.appendAction(elements.fishZoomDetails, fish, refreshUploadLearning);
}
function refreshUploadLearning() {
  const data = resultDatasets.upload;
  if (!data?.rows) return;
  renderResultsDashboard(data.rows, {source: "upload", complete: true, metadata: data.metadata, scope: data.scope});
  renderFishClickTargets("upload", data.rows);
  if (uploadMaskPreview.data) renderMaskPreview();
  if (fishZoom.detection && fishZoom.source === "upload") renderFishZoomDetails(fishZoom.detection);
}
function fishZoomRelativeBox(box, crop) { const value = fishZoomBox(box); return value && [value[0] - crop[0], value[1] - crop[1], value[2] - crop[0], value[3] - crop[1]]; }
function drawFishZoomOverlay(context, fish, crop, width, height) {
  const featureDisplay=globalThis.TambanViewerFeatures?.get(fishZoom.source || "upload");
  if (featureDisplay?.original||elements.fishZoomCracks?.checked&&featureDisplay?.crackMode==='original') return;
  const crackInspect=elements.fishZoomCracks?.checked&&['mask','candidates','compare'].includes(featureDisplay?.crackMode);
  const analysis = fishZoomAnalysis(fish); const mainBox = fishZoomRelativeBox(fish?.bbox, crop);
  const segmentation = analysis.segmentation || {};
  const experimental = segmentation.backend === "mobilesam_experimental" || segmentation.experimental === true;
  const candidate = experimental ? segmentationOverlayEvidence(fish, fishZoom.frameId, fishZoom.nativeWidth, fishZoom.nativeHeight) : null;
  const annotations = !crackInspect&&elements.fishZoomAnnotations.checked && (!experimental || candidate.frame_matches);
  if (annotations && elements.fishZoomModel1?.checked !== false && mainBox) { context.strokeStyle = gradeColors[fishZoomGrade(fish)] || gradeColors.Ungraded; context.lineWidth = Math.max(2, width / 280); context.strokeRect(mainBox[0], mainBox[1], mainBox[2] - mainBox[0], mainBox[3] - mainBox[1]); }
  if (annotations && elements.fishZoomModel2?.checked !== false && Array.isArray(fish?.parts)) fish.parts.forEach((part) => {
    const box = fishZoomRelativeBox(part.bbox, crop); if (!box) return;
    context.strokeStyle = "#b4b4b4"; context.lineWidth = Math.max(1, width / 420); context.strokeRect(box[0], box[1], box[2] - box[0], box[3] - box[1]);
  });
  // Raw/unassigned detections remain in diagnostic evidence. They are not
  // this parent's anatomy and must not be painted into its normal viewer.
  if (!crackInspect&&elements.fishZoomMask.checked) {
    if (experimental) {
      const entry=inspectionFishEvidenceEntry(fish,candidate.frame_matches), source={width:fishZoom.nativeWidth,height:fishZoom.nativeHeight,frameId:fishZoom.frameId};
      const opacity=typeof fishZoom.maskOpacity==='number'?fishZoom.maskOpacity:.12;
      context.save();context.translate(-crop[0],-crop[1]);
      globalThis.TambanViewerFeatures?.wholeMask(context,entry,source,Math.max(1,width/420),elements.fishZoomMeasurements?.checked ? .06 : opacity,
        !elements.fishZoomCracks?.checked&&!elements.fishZoomBrightness?.checked);
      context.restore();
    } else {
      const mask = analysis.fish_mask?.polygon || analysis.fish_mask?.points || analysis.mask?.polygon || analysis.mask?.points;
      if (Array.isArray(mask) && mask.length > 2) {
        context.fillStyle = maskPreviewColor(fishZoomId(fish), fishZoomGrade(fish)); context.globalAlpha = .12; context.beginPath(); mask.forEach((point, index) => { const x = Array.isArray(point) ? point[0] : point.x; const y = Array.isArray(point) ? point[1] : point.y; if (index) context.lineTo(x - crop[0], y - crop[1]); else context.moveTo(x - crop[0], y - crop[1]); }); context.closePath(); context.fill(); context.globalAlpha = 1;
      }
    }
  }
  if (typeof inspectionFishEvidenceEntry === "function") {
    const source = {width: fishZoom.nativeWidth, height: fishZoom.nativeHeight, frameId: fishZoom.frameId,viewBounds:crop};
    const entry = inspectionFishEvidenceEntry(fish, !experimental || candidate.frame_matches);
    const line = Math.max(1, width / 420), font = Math.max(9, width / 38);
    // Both views draw the same original-frame evidence. The existing modal
    // transform handles image scaling/pan; only the native crop origin differs.
    context.save(); context.translate(-crop[0], -crop[1]);
    const display = globalThis.TambanViewerFeatures?.get(fishZoom.source || "upload");
    if (display?.original) {context.restore();return;}
    const inspection=crackInspect?globalThis.TambanViewerFeatures?.crackInspection(context,fishZoom.image,[entry],source,display):null;
    context.save();if(inspection?.active)globalThis.TambanViewerFeatures?.clipCrackComparison(context,source,display);
    const otherLayers=!inspection?.active||display?.crackMode!=='candidates';
    if (otherLayers&&elements.fishZoomBrightness?.checked) globalThis.TambanViewerFeatures?.brightness(context, fishZoom.image, entry, source, display);
    if (otherLayers&&display?.texture) globalThis.TambanViewerFeatures?.texture(context, entry, source, line);
    if (otherLayers&&elements.fishZoomMeasurements?.checked && typeof measurementOverlayEvidence === "function" && typeof drawInspectionMeasurements === "function") {
      const measured = measurementOverlayEvidence(entry, source);
      drawInspectionMeasurements(context, measured, source, line, font, entry);
      if (!measured.lines.length) globalThis.TambanViewerFeatures?.bodyMeasurements(context, entry, source, line, font);
      globalThis.TambanViewerFeatures?.measurementLabels(context,measured,source,line,font,
        fishZoom.detections.map(f=>inspectionFishEvidenceEntry(f)),[]);
    }
    if (elements.fishZoomCracks?.checked && typeof crackOverlayEvidence === "function" && typeof drawInspectionCracks === "function") {
      drawInspectionCracks(context, crackOverlayEvidence(entry, source), line, font, fishZoom.selectedCrackId, globalThis.TambanViewerFeatures?.get(fishZoom.source || "upload"));
    }
    context.restore();
    if(inspection?.active&&display?.crackMode==='compare'){context.fillStyle='rgba(240,248,255,.9)';context.fillRect(inspection.split-line/2,0,line,source.height);}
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
  const display=globalThis.TambanViewerFeatures?.get(fishZoom.source||'upload');
  if (elements.fishZoomOriginal.checked||display?.original||elements.fishZoomCracks?.checked&&['original','compare'].includes(display?.crackMode)) context.drawImage(fishZoom.image, left * sourceScaleX, top * sourceScaleY, cropWidth * sourceScaleX, cropHeight * sourceScaleY, x, y, drawWidth, drawHeight);
  else { context.fillStyle = "#172b29"; context.fillRect(x, y, drawWidth, drawHeight); }
  context.save(); context.translate(x, y); context.scale(drawScale, drawScale);context.beginPath();context.rect(0,0,cropWidth,cropHeight);context.clip(); drawFishZoomOverlay(context, fishZoom.detection, fishZoom.crop, cropWidth, cropHeight); context.restore();
  elements.fishZoomLevel.textContent = `${Math.round(fishZoom.scale * 100)}%`;
}
function selectFishZoom(fish) {
  const displayed = segmentationSnapshotObservation(fish, fishZoom.frameId);
  fishZoom.selectedCrackId = null; fishZoom.drawTransform = null;
  fishZoom.detection = displayed; const box = fishZoomBox(displayed?.bbox);
  if (!box) { fishZoom.crop = null; elements.fishZoomTitle.textContent = `Fish #${fishZoomId(fish)}`; elements.fishZoomSubtitle.textContent = "Matching mask-frame bounding box unavailable; overlay withheld"; renderFishZoomDetails(displayed); return; }
  const width = fishZoom.nativeWidth || fishZoom.image.naturalWidth; const height = fishZoom.nativeHeight || fishZoom.image.naturalHeight; const padding = Math.max(12, Math.round(Math.max(box[2] - box[0], box[3] - box[1]) * .12));
  fishZoom.crop = [Math.max(0, box[0] - padding), Math.max(0, box[1] - padding), Math.min(width, box[2] + padding), Math.min(height, box[3] + padding)]; fishZoom.scale = 1; fishZoom.panX = 0; fishZoom.panY = 0;
  elements.fishZoomTitle.textContent = `Fish #${fishZoomId(fish)}`; elements.fishZoomSubtitle.textContent = `${fishZoom.source === "live" ? "Live frame frozen for inspection" : "Selected inspection frame"} · pipeline continues normally`;
  renderFishZoomDetails(displayed); renderFishZoom();
}
function selectFishZoomCrackPoint(event) {
  if (!elements.fishZoomCracks?.checked || !fishZoom.crop || !fishZoom.drawTransform || fishZoom.suppressCrackClick
      || typeof inspectionFishEvidenceEntry !== "function" || typeof crackOverlayEvidence !== "function") return;
  const bounds = elements.fishZoomCanvas.getBoundingClientRect(), transform = fishZoom.drawTransform;
  if (!bounds.width || !bounds.height || transform.scale <= 0) return;
  const x = fishZoom.crop[0] + ((event.clientX - bounds.left) * transform.viewWidth / bounds.width - transform.x) / transform.scale;
  const y = fishZoom.crop[1] + ((event.clientY - bounds.top) * transform.viewHeight / bounds.height - transform.y) / transform.scale;
  const source = {width: fishZoom.nativeWidth, height: fishZoom.nativeHeight, frameId: fishZoom.frameId};
  const evidence = crackOverlayEvidence(inspectionFishEvidenceEntry(fishZoom.detection), source);
  const tolerance = 5 * Math.max(transform.viewWidth / bounds.width, transform.viewHeight / bounds.height) / transform.scale;
  const selected = typeof crackCandidateAtPoint === "function" ? crackCandidateAtPoint(evidence.candidates, x, y, tolerance)
    : evidence.candidates.filter(item => x >= item.bbox[0] && x <= item.bbox[2] && y >= item.bbox[1] && y <= item.bbox[3])
      .sort((a, b) => (a.bbox[2] - a.bbox[0]) * (a.bbox[3] - a.bbox[1]) - (b.bbox[2] - b.bbox[0]) * (b.bbox[3] - b.bbox[1]))[0];
  if (!selected) return;
  fishZoom.selectedCrackId = selected.id;
  renderFishZoomDetails(fishZoom.detection); renderFishZoom();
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
      for (const [key, control] of [["mask", elements.fishZoomMask], ["boxes", elements.fishZoomModel1], ["parts", elements.fishZoomModel2], ["measurements", elements.fishZoomMeasurements], ["cracks", elements.fishZoomCracks], ["brightness", elements.fishZoomBrightness]]) if (control && typeof options.layers[key] === "boolean") control.checked = options.layers[key];
      if (elements.fishZoomAnnotations) elements.fishZoomAnnotations.checked = true;
      fishZoom.maskOpacity = options.layers.opacity;
    }
    elements.fishZoomModal.classList.remove("hidden"); document.body.classList.add("panel-open"); selectFishZoom(selected);
    elements.fishZoomChoices.replaceChildren();
    if (detections.length > 1) {
      elements.fishZoomChoices.classList.remove("hidden"); detections.forEach((fish) => { const button = document.createElement("button"); button.type = "button"; button.className = "button quiet"; button.textContent = `Fish #${fishZoomId(fish)} · ${fishZoomGrade(fish)}`; button.addEventListener("click", () => {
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
  if (streamAttached) return;
  resetBrowserPreviewImageLoads();
  elements.video.src = `/api/video-feed${rawPreview ? "/raw" : ""}?t=${Date.now()}`;
  streamAttached = true;
}
elements.video.addEventListener("load", () => {
  if (!streamAttached) return;
  streamReady = true;
  if (latestStatus?.inspection_status === "running") {
    recordBrowserPreviewImageLoad();
    // MJPEG load is not a per-frame signal. Backend acquisition freshness
    // decides whether the viewer is active, even when a last image remains.
    if (cameraPresentation(latestStatus).camera === "active") elements.placeholder.classList.add("hidden");
  }
});
elements.video.addEventListener("error", () => {
  detachStream();
  elements.placeholder.classList.remove("hidden");
  elements.placeholderTitle.textContent = "Camera feed interrupted";
  elements.placeholderCopy.textContent = "Reconnecting to the inspection feed…";
  elements.liveBadge.textContent = "VIEWER RECONNECTING";
  elements.liveBadge.className = "live-badge warning";
});

function renderAlert(data) {
  const modelIssue = data.model_status !== "ready";
  const segmenterIssue = data.runtime_mode !== "part_preview" && ["unavailable", "error"].includes(data.segmenter_status);
  const inspectionIssue = data.inspection_status === "errored";
  const visible = modelIssue || segmenterIssue || inspectionIssue;
  elements.alert.classList.toggle("hidden", !visible);
  if (!visible) return;
  if (modelIssue) {
    elements.alertTitle.textContent = "Detection Model unavailable";
    elements.alertCopy.textContent = data.upload_analysis_available
      ? "Live camera needs the Model 1 fish-detector checkpoint."
      : "Model checkpoint could not be loaded.";
    elements.alertDetails.textContent = data.message || "No diagnostic details supplied.";
  } else if (segmenterIssue) {
    elements.alertTitle.textContent = "Quality Model unavailable";
    elements.alertCopy.textContent = "Model 1 can still show candidates. Confirmation and grading need reliable fish evidence.";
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
  setCompactStatus(elements.cameraPill, "Camera", presentation.cameraLabel, presentation.camera === "active" ? "connected" : presentation.camera === "loading" ? "connecting" : presentation.camera === "stalled" ? "attention" : data.camera_status);
  const qualityStatus = data.model_info?.quality?.status || data.segmenter_status;
  const modelState = data.model_status !== "ready" ? data.model_status : qualityStatus;
  setCompactStatus(elements.modelPill, preview ? "Part model" : "M1 / M2", preview ? titleCase(data.model_status) : `${titleCase(data.model_status)} / ${titleCase(qualityStatus)}`, preview ? data.model_status : modelState);
  const device = data.model_info?.detector?.device ?? "—";
  const deviceKey = String(device).trim().toLowerCase();
  const recognizedDevice = deviceKey === "cpu" || deviceKey === "cuda" || /^\d+$/.test(deviceKey) || /^cuda:\d+$/.test(deviceKey);
  setCompactStatus(elements.devicePill, "Device", String(device).toUpperCase(), recognizedDevice ? "healthy" : "neutral");
  elements.inspectionState.className = `inspection-state ${stateClass(presentation.state)}`;
  elements.inspectionState.replaceChildren(document.createElement("i"), document.createTextNode(presentation.ai === "paused" ? "Preview active · AI paused" : presentation.ai === "running" ? "Inspection processing" : running ? "Inspection waiting for frames" : "Inspection stopped"));
  elements.liveBadge.className = `live-badge ${stateClass(presentation.state)}`;
  elements.liveBadge.textContent = inspection === "running" && !streamReady && presentation.camera === "active" ? "CONNECTING VIEWER" : presentation.badge;
  elements.start.disabled = controlRequestInFlight || inspection === "stopping" || (!running && data.model_status !== "ready");
  elements.start.textContent = running ? "Stop inspection" : "Start inspection";
  elements.start.classList.toggle("danger", running);
  elements.start.classList.toggle("primary", !running);
  elements.emptyStart.disabled = elements.start.disabled;
  elements.emptyStart.textContent = running ? "Stop inspection" : "Start inspection";
  elements.emptyStart.classList.toggle("danger", running);
  elements.emptyStart.classList.toggle("primary", !running);
  elements.webcam.disabled = controlRequestInFlight || running || data.model_status !== "ready";
  elements.webcam.textContent = presentation.camera === "active" ? "Camera connected" : presentation.camera === "loading" ? "Connecting camera" : "Use webcam";
  elements.webcam.setAttribute("aria-pressed", String(presentation.camera === "active"));
  // Keep the main control in the action row as a single start/stop toggle.
  elements.start.classList.remove("hidden");
  elements.emptyStart.classList.add("hidden");
  elements.reset.disabled = controlRequestInFlight || ["starting", "stopping"].includes(inspection);
  updateUploadControls();
  if (running) attachStream();
  else if (streamAttached) detachStream();
  const viewerReady = inspection === "running" && streamReady && presentation.camera === "active";
  elements.placeholder.classList.toggle("hidden", viewerReady);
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
  } else if (presentation.camera === "stalled") {
    elements.placeholderTitle.textContent = "Camera has stopped returning frames";
    elements.placeholderCopy.textContent = "Stop inspection, check the camera connection and device selection, then start again. Camera controls show device diagnostics.";
  } else if (inspection === "running" && !streamReady) {
    elements.placeholderTitle.textContent = "Connecting to inspection camera…";
    elements.placeholderCopy.textContent = rawPreview ? "Waiting for the first raw camera frame." : "Waiting for the first processed camera frame.";
  } else {
    elements.placeholderTitle.textContent = "Ready for inspection";
    elements.placeholderCopy.textContent = data.model_status === "ready"
      ? "Start inspection to connect the camera and view live evidence."
      : "The local model is unavailable. See the status message above.";
  }
  const fps = presentation.aiFps;
  elements.feedFps.textContent = `Camera: ${data.live_frame_status ? presentation.captureFps.toFixed(1) : "—"} FPS · AI: ${fps.toFixed(1)} FPS`;
  elements.feedFps.title = "Camera FPS counts acquired frames; AI FPS counts successfully processed frames in the last second. Browser MJPEG load events do not measure camera FPS.";
  const frameSize = presentation.resolution;
  elements.feedResolution.textContent = Array.isArray(frameSize) ? `${frameSize[0]} × ${frameSize[1]}` : "—";
  elements.settingsResolution.textContent = elements.feedResolution.textContent;
  elements.settingsFps.textContent = `${fps.toFixed(1)} FPS`;
  renderFishClickTargets("live", Array.isArray(data.active_tracks) ? data.active_tracks : []);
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
  if (event?.analysis?.verdict_source === "Independent Anatomical Rejection"
      || event?.analysis?.verdict_reason_code === "UG_ANATOMICAL_REJECTION_PENDING") return null;
  const fusion = event?.analysis?.feature_fusion;
  const lock = event?.analysis?.grade_lock;
  const direct = event?.analysis?.verdict_source === "Model 1 Direct Rejection";
  if (!direct && fusion?.schema_version === "feature_fusion_v1" && (!lock?.locked || lock.grade === fusion.final_grade)
      && ["Class A", "Class B", "Class C", "Rejected", "Ungraded"].includes(fusion.final_grade)) return typeof fusion.final_support === "number" && Number.isFinite(fusion.final_support) ? fusion.final_support : null;
  if (direct || lock?.locked) return event?.analysis?.final_score ?? event?.quality_confidence;
  return eventValue(event, "final_score", "provisional_score", "best_evidence_score", "quality_confidence");
}
function model2BestEvidence(event) {
  if (event?.analysis?.verdict_source === "Model 1 Direct Rejection") return { grade: null, score: null };
  return { grade: eventValue(event, "best_evidence_class", "provisional_grade", "quality"), score: eventValue(event, "best_evidence_score", "provisional_score", "quality_confidence") };
}
function aiFinalGrade(event) {
  const analysis = event?.analysis || event?.quality_analysis || {}, fusion = analysis.feature_fusion;
  const lock = analysis.grade_lock;
  if (lock?.locked === true && ["Class A", "Class B", "Class C", "Rejected"].includes(lock.grade)) return lock.grade;
  const grade = fusion?.schema_version === "feature_fusion_v1" ? fusion.final_grade
    : [event?.ai_final_grade, analysis.ai_final_grade, event?.final_grade, analysis.final_grade, event?.quality, analysis.quality, event?.final_class, event?.grade].find(value => value != null && value !== "");
  return ["Class A", "Class B", "Class C", "Rejected", "Ungraded"].includes(grade) ? grade : "Ungraded";
}
function manualGrade(event) { return eventValue(event, "manual_grade"); }
function verdictStatus(event) { return String(eventValue(event, "verdict_status") || "NOT_AVAILABLE").toUpperCase(); }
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
  const analysis = analysisFor(event), primary = analysis.whole_fish_feature_measurements;
  const wholeFishColor = analysis.color?.["Whole Fish"];
  const brightness = primary ? primary.features?.color?.measurement_reliable === true
    ? primary.features.color.raw_measurements?.mean_value : null : wholeFishColor?.mean_value;
  rows.push(["Brightness", brightness == null ? "Not measured" : `${scoreText(brightness)} (HSV value)`, brightness == null ? "unmeasured" : "detected"]);
  const damageEvidence = surfaceDamageEvidence(event);
  rows.push(["Cracks", damageEvidence.state, damageEvidence.suspected || damageEvidence.validated ? "detected" : "unmeasured"]);
  return rows;
}
function surfaceDamageEvidence(event) {
  const analysis = event?.analysis || {};
  const damage = analysis.whole_fish_feature_measurements ? analysis.whole_fish_surface_damage || {}
    : analysis.body_surface_damage || analysis.surface_damage || {};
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
  const anatomy = event?.analysis?.anatomical_measurements || {};
  const integrity = event?.analysis?.head_integrity || {};
  const anatomyMeasured = anatomy.status === "measured";
  const anatomyNumber = (value) => anatomyMeasured && typeof value === "number" && Number.isFinite(value) ? numberText(value) : "Unavailable";
  const integrityEvidence = Array.isArray(integrity.evidence) ? integrity.evidence.map((item) => String(item).replaceAll("_", " ")).join("; ") : "";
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
    ["Anatomical length (px, MobileSAM)", anatomyNumber(anatomy.anatomical_length_px)],
    ["Maximum Body width (px, MobileSAM)", anatomyNumber(anatomy.max_body_width_px)],
    ["Width-to-length ratio", anatomyNumber(anatomy.width_to_length_ratio)],
    ["Head-to-Body size ratio", anatomy.head_to_body_size_ratio == null ? "Unavailable" : anatomyNumber(anatomy.head_to_body_size_ratio)],
    ["Measurement orientation (degrees)", anatomyNumber(anatomy.orientation_degrees)],
    ["Head integrity", integrity.classification ? String(integrity.classification).replaceAll("_", " ") : "Not assessed"],
    ["Head-integrity grade effect", integrity.grade_effect ? String(integrity.grade_effect).replaceAll("_", " ") : "Not assessed"],
    ["Head-integrity mask eligible", integrity.mask_eligibility?.eligible === true ? "Yes" : integrity.mask_eligibility ? "No" : "Not assessed"],
    ["Head-integrity severed end", integrity.cut_end_confirmed === true ? "Confirmed" : integrity.classification ? "Not confirmed" : "Not assessed"],
    ["Head-integrity cut character", integrity.cut_character ? String(integrity.cut_character).replaceAll("_", " ") : "Not established"],
    ["Head-integrity geometry decision", integrity.geometry_decision ? String(integrity.geometry_decision).replaceAll("_", " ") : "Not established"],
    ["Head-integrity near-end width ratios", Array.isArray(integrity.end_geometry) ? integrity.end_geometry.map((end) => `${String(end.axis || "").replaceAll("_", " ")}: ${Object.entries(end.near_end_width_ratios || {}).map(([name, value]) => `${name} ${value}`).join(", ")}`).join("; ") : "Not measured"],
    ["Head-integrity width profile", Array.isArray(integrity.width_profile_ratio) ? integrity.width_profile_ratio.join(", ") : "Not measured"],
    ["Head-integrity orientation reliable", integrity.orientation_reliable === true ? "Yes" : integrity.classification ? "No" : "Not assessed"],
    ["Head-integrity posterior source", integrity.posterior_source ? String(integrity.posterior_source).replaceAll("_", " ") : "Not established"],
    ["Head-integrity ownership reliable", integrity.reliable_ownership === true ? "Yes" : integrity.classification ? "No" : "Not assessed"],
    ["Head-integrity withheld reasons", Array.isArray(integrity.withheld_reasons) && integrity.withheld_reasons.length ? integrity.withheld_reasons.map((item) => String(item).replaceAll("_", " ")).join("; ") : "None recorded"],
    ["Head-integrity evidence", integrityEvidence || integrity.summary || "No head-integrity evidence recorded"],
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
function renderLatest(data) {
  const evidenceKey = JSON.stringify([data.current_detection, data.latest_event, data.runtime_mode]);
  if (latestEvidenceKey === evidenceKey) return;
  latestEvidenceKey = evidenceKey;
  const event = data.current_detection || data.latest_event; const hasEvent = Boolean(event); const liveTrack = Boolean(event?.live_track); const status = verdictStatus(event); const manual = manualGrade(event); const aiGrade = aiFinalGrade(event); const support = weightedFinalSupport(event); const evidence = model2BestEvidence(event); const reason = verdictReason(event);
  elements.resultEmpty.classList.toggle("hidden", hasEvent); elements.resultActive.classList.toggle("hidden", !hasEvent); elements.latestVerdictDetails.classList.toggle("hidden", !hasEvent);
  const verdictClass = aiGrade === "Rejected" ? "error" : aiGrade === "Ungraded" || needsReview(event) ? "warning" : "healthy";
  elements.decision.className = `decision ${hasEvent ? verdictClass : "neutral"}`; elements.decision.textContent = hasEvent ? (liveTrack ? "LIVE FISH" : readableVerdictStatus(status).toUpperCase()) : "WAITING";
  elements.latestFeatures.replaceChildren(Object.assign(document.createElement("p"), {className: "muted", textContent: "Complete evidence and measurements appear once in the grouped fish results below."}));
  $("result-panel").style.setProperty("--grade-color", gradeColors[aiGrade] || gradeColors.Ungraded);
  if (data.runtime_mode === "part_preview") {
    elements.resultEmpty.classList.remove("hidden");
    elements.resultActive.classList.add("hidden");
    elements.latestVerdictDetails.classList.add("hidden");
    elements.resultEmptyTitle.textContent = "Part evidence preview";
    elements.resultEmptyCopy.textContent = "Raw part detections do not establish a whole-fish grade.";
    elements.decision.textContent = "RESEARCH";
    elements.decision.className = "decision warning";
    elements.latestFeatures.replaceChildren();
    elements.classificationPolicy.textContent = "Fish counting and final grading are disabled in this mode.";
    return;
  }
  elements.resultEmptyTitle.textContent = "Ready for the next fish";
  elements.resultEmptyCopy.textContent = "The current track and its quality evidence will appear here.";
  if (!hasEvent) { elements.classificationPolicy.textContent = "Model 1 detection, Model 2 evidence, and final weighted support are reported separately."; return; }
  elements.resultFish.textContent = event.fish_label || `Fish #${event.track_id}`; elements.resultLabel.textContent = aiGrade; const verdictLabel = elements.resultLabel.closest(".grade-readout")?.querySelector("span"); if (verdictLabel) verdictLabel.textContent = liveTrack ? "LIVE AI VERDICT" : "FINAL AI VERDICT";
  elements.confidence.textContent = scoreText(support); elements.confidenceBar.style.width = `${Math.max(0, Math.min(100, (asFraction(support) || 0) * 100))}%`;
  const source = globalThis.TambanFeatureMonitor?.gradeSources(event)?.verdict_source;
  const confidenceLabel = elements.confidence.closest("div")?.querySelector("dt"); if (confidenceLabel) confidenceLabel.textContent = source === "Model 1 Direct Rejection" ? "Model 1 temporal confidence" : "Weighted final support";
  elements.resultProcessing.textContent = formatMs(event.processing_time_ms); elements.resultTime.textContent = liveTrack ? "Live track" : formatTime(event.timestamp);
  elements.latestVerdictStatus.textContent = manual ? "Manual final grade recorded" : readableVerdictStatus(status); elements.latestVerdictReason.textContent = reason.text || (needsReview(event) ? "The AI did not meet the configured final-verdict acceptance rules." : "No structured verdict reason was supplied.");
  elements.latestDetectionConfidence.textContent = scoreText(model1Confidence(event)); elements.latestModel2Evidence.textContent = `${evidence.grade || "-"} ${scoreText(evidence.score)}`; elements.latestCoverage.textContent = `${coverageText(event)} (${observedRegions(event).join(" / ") || "no regions"})`; elements.latestEffectiveWeights.textContent = effectiveWeightText(event);
  elements.classificationPolicy.textContent = manual ? `Manual final grade: ${manual}. Original AI verdict remains ${aiGrade}; Model 1 detection and Model 2 evidence are retained separately.` : needsReview(event) ? "This is not a Rejected fish. The AI does not have enough reliable evidence for an automatic final grade." : "Model 1 detection, Model 2 evidence, and final weighted support are separate measurements.";
  if (source) elements.classificationPolicy.textContent = manual ? `Manual final grade: ${manual}. Original AI verdict source: ${source}` : source;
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
  const processingTiming = data.runtime_diagnostics?.timings?.total_processing;
  const latency = processingTiming?.mean ?? data.analytics?.average_processing_time_ms;
  for (const [id, value] of [["live-stat-total", data.counters?.total], ["live-stat-a", grades["Class A"]], ["live-stat-b", grades["Class B"]], ["live-stat-c", grades["Class C"]], ["live-stat-rejected", grades.Rejected], ["live-stat-ungraded", grades.Ungraded]]) {
    const target = $(id); if (target) target.textContent = value == null ? "—" : String(value);
  }
  const cards = [
    ["Fish detected", total, "Since reset", true],
    ["Processing FPS", `${cameraPresentation(data).aiFps.toFixed(1)}`, "Successfully AI-processed frames in the last second"],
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

function renderFeatureCounters(data) {
  const counters = Object.entries(data.feature_counters || {});
  reconcileCards(elements.featureCounterGrid, featureCards, counters, ([name, detail]) => {
    let record = featureCards.get(name);
    if (!record) {
      const card = document.createElement("article");
      const title = document.createElement("span"); title.textContent = name;
      const value = document.createElement("strong");
      const note = document.createElement("small");
      card.append(title, value, note);
      record = { card, value, note };
      featureCards.set(name, record);
    }
    record.card.className = `feature-counter${detail.available ? "" : " unavailable"}`;
    const valueText = detail.available ? String(detail.count || 0) : "Not measured";
    if (record.value.textContent !== valueText) record.value.textContent = valueText;
    const noteText = String(detail.source || "");
    if (record.note.textContent !== noteText) record.note.textContent = noteText;
    return record.card;
  });
}

function ensureAnalysisCharts() {
  if (partQualityChart && colorTrendChart && decisionTimingChart) return;
  const grid = document.querySelector("#analytics-section .analytics-grid"); if (!grid) return;
  const makeCard = (title) => { const card = document.createElement("article"); card.className = "chart-card surface"; const heading = document.createElement("h3"); heading.textContent = title; const chart = document.createElement("div"); chart.className = "bar-chart"; card.append(heading, chart); grid.append(card); return chart; };
  partQualityChart = makeCard("Average part quality scores");
  colorTrendChart = makeCard("Colour measurement trend");
  decisionTimingChart = makeCard("Conveyor decision timing");
}
function appendMetricRow(container, label, fraction, value) {
  const row = document.createElement("div"); row.className = "bar-row"; const name = document.createElement("span"); name.textContent = label; const track = document.createElement("i"); track.style.setProperty("--bar-width", `${Math.max(0, Math.min(100, fraction * 100))}%`); const amount = document.createElement("b"); amount.textContent = value; row.append(name, track, amount); container.append(row);
}
function renderAnalytics(analytics) {
  const reasons = $("ungraded-reasons");
  if (reasons) {
    reasons.replaceChildren();
    const counts = analytics?.ungraded_reasons;
    if (!counts || typeof counts !== "object" || Array.isArray(counts)) {
      reasons.textContent = analytics?.has_data ? "Reasons not available" : "Waiting for inspection data";
    } else if (!Object.keys(counts).length) {
      reasons.textContent = "No AI Ungraded reasons recorded";
    } else {
      Object.entries(counts).sort((a, b) => Number(b[1]) - Number(a[1]) || a[0].localeCompare(b[0])).forEach(([reason, count]) => {
        const row = document.createElement("div"); row.className = "legend-row";
        row.append(Object.assign(document.createElement("span"), { textContent: reason }), Object.assign(document.createElement("b"), { textContent: String(count) }));
        reasons.append(row);
      });
    }
  }
  ensureAnalysisCharts();
  const hasData = Boolean(analytics?.has_data);
  [elements.gradeChartEmpty, elements.featureChartEmpty, elements.throughputChartEmpty, elements.confidenceChartEmpty].forEach((element) => element.classList.toggle("hidden", hasData));
  elements.gradeChart.classList.toggle("hidden", !hasData); elements.featureChart.classList.toggle("hidden", !hasData); elements.throughputChart.classList.toggle("hidden", !hasData);
  const confidenceAvailable = analytics?.average_grade_confidence != null;
  elements.confidenceChart.classList.toggle("hidden", !confidenceAvailable);
  elements.confidenceChartEmpty.classList.toggle("hidden", confidenceAvailable);
  if (!hasData) {
    [partQualityChart, colorTrendChart, decisionTimingChart].filter(Boolean).forEach((chart) => {
      chart.classList.add("chart-empty");
      chart.textContent = "Waiting for inspection data";
    });
    return;
  }
  [partQualityChart, colorTrendChart, decisionTimingChart].filter(Boolean).forEach((chart) => chart.classList.remove("chart-empty"));
  const distribution = analytics.grade_distribution || {}; const total = Object.values(distribution).reduce((sum, value) => sum + Number(value || 0), 0);
  let offset = 0; const segments = []; const colors = { ...gradeColors };
  Object.keys(distribution).forEach((name) => { if (!colors[name]) colors[name] = gradeColors.Ungraded; });
  Object.entries(colors).filter(([name]) => name in distribution).forEach(([name, color]) => { const portion = total ? (Number(distribution[name] || 0) / total) * 100 : 0; segments.push(`${color} ${offset}% ${offset + portion}%`); offset += portion; });
  elements.gradeDonut.style.background = `conic-gradient(${segments.join(", ")})`;
  elements.gradeTotal.textContent = String(total);
  elements.gradeLegend.replaceChildren();
  Object.entries(colors).filter(([name]) => name in distribution).forEach(([name, color]) => { const row = document.createElement("div"); row.className = "legend-row"; row.style.setProperty("--legend-color", color); const label = document.createElement("span"); label.textContent = name; const value = document.createElement("b"); value.textContent = String(distribution[name] || 0); row.append(label, value); elements.gradeLegend.append(row); });
  elements.featureChart.replaceChildren();
  const features = analytics.feature_counts || {}; const measurable = Object.entries(features).filter(([, detail]) => detail.available);
  const max = Math.max(1, ...measurable.map(([, detail]) => Number(detail.count || 0)));
  measurable.forEach(([name, detail]) => { const row = document.createElement("div"); row.className = "bar-row"; const label = document.createElement("span"); label.textContent = name; const track = document.createElement("i"); track.style.setProperty("--bar-width", `${(Number(detail.count || 0) / max) * 100}%`); const value = document.createElement("b"); value.textContent = String(detail.count || 0); row.append(label, track, value); elements.featureChart.append(row); });
  if (partQualityChart) { partQualityChart.replaceChildren(); const scores = analytics.average_part_quality_scores || {}; ["Body", "Head", "Tail"].forEach((region) => { const score = scores[region]; appendMetricRow(partQualityChart, region, Number(score || 0) / 100, score == null ? "—" : formatPercent(score)); }); }
  if (colorTrendChart) { colorTrendChart.replaceChildren(); const trend = analytics.color_trend || []; if (!trend.length) { const note = document.createElement("span"); note.textContent = "No measured HSV samples"; colorTrendChart.append(note); } else trend.slice(-6).forEach((sample) => appendMetricRow(colorTrendChart, formatTime(sample.timestamp), Number(sample.mean_hue_deg || 0) / 360, `${Number(sample.mean_hue_deg).toFixed(1)}° / ${formatPercent(sample.yellow_ratio_proxy)}`)); }
  if (decisionTimingChart) {
    decisionTimingChart.replaceChildren();
    const average = finiteNumber(analytics.average_first_detection_to_decision_ms);
    const statuses = analytics.decision_deadline_status_counts && typeof analytics.decision_deadline_status_counts === "object" ? analytics.decision_deadline_status_counts : {};
    const statusCount = (value) => Math.max(0, finiteNumber(value) ?? 0);
    const met = statusCount(statuses.met); const missed = statusCount(statuses.missed); const notConfigured = statusCount(statuses.not_configured);
    if (average == null) {
      decisionTimingChart.append(Object.assign(document.createElement("span"), { textContent: "No finalized decision-timing measurement yet" }));
    } else {
      const averageLine = document.createElement("p"); averageLine.textContent = `Average first detection to decision: ${formatMs(average)}`; decisionTimingChart.append(averageLine);
      const configuredTotal = Math.max(1, met + missed);
      appendMetricRow(decisionTimingChart, "Deadline met", met / configuredTotal, String(met));
      appendMetricRow(decisionTimingChart, "Deadline missed", missed / configuredTotal, String(missed));
      const unconfigured = document.createElement("p"); unconfigured.textContent = `No deadline configured: ${notConfigured}`; decisionTimingChart.append(unconfigured);
    }
    const scope = typeof analytics.decision_timing_scope === "string" && analytics.decision_timing_scope.trim()
      ? analytics.decision_timing_scope.trim()
      : "Elapsed time from first persistent Model 1 detection to the virtual count-line decision; it is not physical entry or actuator confirmation.";
    decisionTimingChart.append(Object.assign(document.createElement("small"), { textContent: scope }));
  }
  const throughput = analytics.throughput || []; const maxTotal = Math.max(1, ...throughput.map((item) => Number(item.total || 0))); const denominator = Math.max(1, throughput.length - 1);
  const points = throughput.map((item, index) => `${(index / denominator) * 560},${166 - (Number(item.total || 0) / maxTotal) * 142}`).join(" ");
  elements.throughputLine.setAttribute("points", points || "0,166");
  const trendLabel = Number(analytics.trend_events_total || 0) > throughput.length ? `latest ${throughput.length}` : `${throughput.length}`;
  elements.throughputCaption.textContent = `${total} fish · ${trendLabel} observations`;
  if (confidenceAvailable) elements.averageGradeConfidence.textContent = `Track-mean M1 detection confidence ${formatPercent(analytics.average_detection_confidence)} · final support ${formatPercent(analytics.average_grade_confidence)}`;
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
  button.textContent = event.fish_label || `Fish #${event.track_id}`;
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
  const grade = aiFinalGrade(event);
  return sessionGradeBuckets.includes(grade) ? grade : "Ungraded";
}
function resultValue(value) {
  if (value == null || value === "") return "—";
  if (typeof value === "number") return Number.isFinite(value) ? String(Math.round(value * 100) / 100) : "—";
  return String(value);
}
function resultEvidenceRows(event) {
  const analysis = event?.analysis && typeof event.analysis === "object" ? event.analysis : {};
  const detection = analysis.model1_detection && typeof analysis.model1_detection === "object" ? analysis.model1_detection : {};
  const weights = analysis.effective_weights || analysis.weighted_weights || {};
  const parts = Array.isArray(event?.parts) ? event.parts : [];
  const geometry = analysis.geometric_support || {};
  const source = globalThis.TambanFeatureMonitor?.gradeSources(event)?.verdict_source;
  if (source === "Model 1 Direct Rejection") {
    const evidence = analysis.model1_direct_rejection || {};
    return [
      ["Final verdict source", source],
      ["Lowest Model 1 confidence across qualifying observations", scoreText(evidence.minimum_confidence)],
      ["Qualifying observations", evidence.observations ?? "Not recorded"],
      ["Model 1 Rejected threshold", scoreText(evidence.threshold)],
    ];
  }
  if (source === "Independent Anatomical Rejection" || analysis.verdict_reason_code === "UG_ANATOMICAL_REJECTION_PENDING") {
    const head = analysis.head_integrity || {};
    const temporal = analysis.anatomical_rejection_temporal || {};
    return [
      ["Final verdict source", source || "Awaiting independent anatomical confirmation"],
      ["Anatomical evidence", head.summary || "Recorded geometry"],
      ["Independent live observations", temporal.independent_frames?.length ?? "Still image"],
      ["Weighted class support", "Anatomical decision"],
    ];
  }
  return [
    ["Final verdict source", source || "No final verdict"],
    ["Model 1 prediction", detection.predicted_label || event?.final_class || "Not recorded"],
    ["Model 1 detection", scoreText(detection.confidence ?? event?.final_confidence)],
    ...["Body", "Head", "Tail"].map((region) => {
      const part = analysis.part_results?.[region];
      return [`Model 2 ${region}`, part?.present ? `${part.grade || "Observed"} · ${scoreText(part.grade_confidence)} part confidence` : partEvidenceText(parts, region)];
    }),
    ["Effective weights", Object.keys(weights).length ? Object.entries(weights).map(([key, value]) => `${key}: ${resultValue(value)}`).join(" · ") : effectiveWeightText(event)],
    ["Original weighted classification", geometry.original_grade || "Not recorded"],
    ["Original weighted support", scoreText(geometry.original_support)],
    ["Final combined support", scoreText(weightedFinalSupport(event))],
    ["Grade margin", scoreText(analysis.grade_margin)],
    ["Anatomical association", String(analysis.quality_inference?.association?.status || "Not recorded").replaceAll("_", " ")],
    ["Ungraded reason", resultGrade(event) === "Ungraded" ? (verdictReason(event).text || analysis.verdict_reason_text || "Evidence was missing or unreliable.") : "—"],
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
function finalExplanationRows(event) {
  const analysis = event.analysis || {}; const geometry = analysis.geometric_support || {}; const width = analysis.body_width || {};
  const fusion = analysis.feature_fusion || {}; const structural = fusion.structural || {}; const eligibility = fusion.eligibility || {};
  const structuralValidated = structural.status === "confirmed" && structural.severity_validated === true && structural.source_bound === true && Boolean(structural.validation_provenance && Object.keys(structural.validation_provenance).length);
  const reason = verdictReason(event);
  return [
    ["Original weighted grade", fusion.primary_anatomical?.grade || fusion.original_grade || geometry.original_grade || "Not recorded"],
    ...(event?.analysis?.supporting_feature_fusion ? supportingFeatureRows(event) : []),
    ...(!analysis.supporting_feature_fusion ? [["Geometric support", typeof geometry.class_c_points === "number" ? `${resultValue(geometry.class_c_points)} / 10 points` : width.score_status || "Unavailable"],
    ["Geometric contribution", String(geometry.contribution_reason || width.contribution_reason || "Not recorded").replaceAll("_", " ")],
    ...(fusion.development_support ? [["Development feature contribution", `${Number(fusion.development_support.total_score_shift || 0).toFixed(4)} normalized support; ${String(fusion.development_support.reason || "unavailable").replaceAll("_", " ")}. Provisional thresholds; calibration pending.`]] : []),
    ...(fusion.development_support ? Object.entries(fusion.development_support.features || {}).map(([name, feature]) => [
      `Provisional ${name} contribution`, `${Number(feature.applied_shift || 0).toFixed(4)} normalized support; ${String(feature.reason || "unavailable").replaceAll("_", " ")}`]) : []),
    ["Structural contribution", structuralValidated && structural.used_for_grading === true ? `${structural.severity || "Reviewed damage"}: ${String(structural.contribution_reason || "Validated policy applied").replaceAll("_", " ")}` : String(structural.contribution_reason || "No validated structural grading contribution").replaceAll("_", " ")]] : []),
    ["Class A eligibility", structuralValidated && eligibility.rule_applied === true && eligibility.class_a_eligible === false ? `Restricted: ${eligibility.reason || "Validated structural eligibility rule"}` : "No validated structural eligibility restriction recorded"],
    ["Final combined AI grade", aiFinalGrade(event)],
    ["Width changed classification", analysis.supporting_feature_fusion ? analysis.supporting_feature_fusion.components?.size?.actual_influence?.changed_classification ? "Yes" : "No" : geometry.width_changed_classification === true ? "Yes" : geometry.width_changed_classification === false ? "No" : "Not recorded"],
    ...(manualGrade(event) ? [["Operator-reviewed final grade", manualGrade(event)]] : []),
    ["Decision reason", reason.text || (analysis.explanation || []).join(" ") || "Model 2 evidence and configured acceptance safeguards determine the final grade."],
    ["Head integrity", analysis.head_integrity?.summary || "No head-integrity assessment recorded"],
    ...(aiFinalGrade(event) === "Ungraded" ? [["Next step", "Review the reason above and acquire a clear view with reliable Model 2 Body evidence; geometric support cannot bypass missing evidence."]] : []),
  ];
}
function supportingFeatureRows(event) {
  const report = event?.analysis?.supporting_feature_fusion;
  if (!report) return [];
  const number = value => typeof value === "number" && Number.isFinite(value) ? Number(value.toFixed(5)) : "Unavailable";
  const vector = values => Object.entries(values || {}).map(([key, value]) => `${key}: ${number(value)}`).join("; ");
  const rows = [["Overall grading policy", "Model 2 70%; size 15%; surface damage 5%; HSV 5%; texture 5%. Unavailable components excluded; valid weights renormalized."],
    ["Overall decision", String(report.reason || "Unavailable").replaceAll("_", " ")]];
  for (const [name, component] of Object.entries(report.components || {})) {
    const label = {model2: "Model 2", size: "Size / anatomy", crack: "Surface damage", color: "HSV color", texture: "Texture"}[name] || name;
    const raw = Object.entries(component.raw_measurements || {}).map(([key, value]) => `${key.replaceAll("_", " ")}: ${value && typeof value === "object" ? JSON.stringify(value) : number(value)}`).join("; ");
    rows.push([`${label} measurements`, raw || "Unavailable"],
      [`${label} reliability`, `${component.measurement_reliable ? "Measurement checks passed" : "Unreliable/unavailable"}; ${String(component.reason || "Unavailable").replaceAll("_", " ")}`],
      [`${label} weight`, `${number(component.configured_weight * 100)}% configured; ${number(component.effective_weight * 100)}% effective${report.contribution_applied ? "" : "; weighted mixture not applied"}`],
      [`${label} class evidence`, vector(component.class_evidence)],
      [`${label} weighted class evidence`, vector(report.contribution_applied ? component.weighted_contribution : Object.fromEntries(Object.keys(component.weighted_contribution || {}).map(grade => [grade, 0])))]);
    rows.push([`${label} applied mixture weight`, `${number(report.contribution_applied ? component.effective_weight * 100 : 0)}%`]);
    if (component.measurement_scope) rows.push([`${label} measurement scope`, component.measurement_scope.replaceAll("_", " ")]);
    if (component.calibration_basis) {
      const validation = component.calibration_validation || {};
      rows.push([`${label} calibration`, `${component.calibration_validated ? "Passed" : "Failed"}; ${component.calibration_basis.replaceAll("_", " ")}; label scope: ${String(component.label_scope || "Unavailable").replaceAll("_", " ")}`],
        [`${label} validation evidence`, `Brier ${number(validation.balanced_brier)}; prior ${number(validation.prior_balanced_brier)}; source-group improvement 90% interval: ${(validation.source_group_bootstrap_improvement_90_interval || []).map(number).join(" to ")}`],
        [`${label} class reference ranges`, JSON.stringify(component.class_reference_ranges || {})]);
    }
    if (name !== "model2") rows.push([`${label} actual influence`, component.actual_influence?.used
      ? `Without this feature: ${component.actual_influence.grade_without_feature}; final-class support change ${number(component.actual_influence.final_class_support_delta)}; changed class: ${component.actual_influence.changed_classification ? "Yes" : "No"}`
      : `Excluded or decision protected: ${String(component.reason || report.reason || "Unavailable").replaceAll("_", " ")}`]);
  }
  return rows;
}
function geometryStructuralRows(event) {
  const analysis = event.analysis || {}, geometry = analysis.fish_geometry || {}, width = analysis.body_width || {};
  const sampling = geometry.sampling || {}, estimated = sampling.estimated === true;
  const measured = geometry.status === "measured" && !estimated;
  const values = measured ? geometry : geometry.candidate_measurements || {};
  const numeric = value => typeof value === "number" && Number.isFinite(value) ? String(Number(value.toFixed(4))) : "Unavailable";
  const read = key => `${numeric(values[key])}${typeof values[key] === "number" && !measured ? " (estimate; unvalidated)" : ""}`;
  const anatomy = analysis.anatomical_measurements || {};
  const integrity = analysis.head_integrity || {};
  const anatomyMeasured = anatomy.status === "measured";
  const anatomyNumber = value => anatomyMeasured ? numeric(value) : "Unavailable";
  const integrityEvidence = Array.isArray(integrity.evidence) ? integrity.evidence.map((item) => String(item).replaceAll("_", " ")).join("; ") : "";
  return [
    ["Anatomical length (px)", read("fish_length_px")], ["Maximum Body width (px)", read("max_body_width_px")],
    ["Representative central Body width (px)", read("representative_body_width_px")],
    ["Body width / fish length", read("relative_width_ratio")],
    ["Anatomical height / width (centerline length / Body width)", read("anatomical_height_to_width_ratio")],
    ["Color support contribution", analysis.supporting_feature_fusion?.components?.color?.reason || analysis.feature_fusion?.color?.contribution_reason || "Not calibrated"],
    ["Body width / Body length", read("body_width_to_length_ratio")],
    ["Whole-fish oriented length / width", read("whole_fish_length_to_width_ratio")],
    ["Body profile width variability (CV)", read("body_width_profile_cv")],
    ["Normal reference range", Array.isArray(width.normal_reference_range) && width.normal_reference_range.length === 2 ? width.normal_reference_range.map(numeric).join(" – ") : "Not calibrated"],
    ["Width abnormality", width.abnormality_status || width.score_status || "Not calibrated"],
    ["Class C supporting points", typeof width.class_c_supporting_points === "number" ? `${numeric(width.class_c_supporting_points)} / 10` : "Not calibrated"],
    ["Measurement reliability", `${geometry.reliability || "Unavailable"}${Array.isArray(geometry.reasons) && geometry.reasons.length ? `: ${geometry.reasons.join("; ").replaceAll("_", " ")}` : ""}`],
    ["Body-region validation", geometry.body_region_validated === true && !estimated ? "Reviewed Body support recorded" : "Body anatomy not independently validated"],
    ["Units", "Pixels and dimensionless image ratios; centimeters require validated physical calibration"],
    ["Anatomical length (px, MobileSAM)", anatomyNumber(anatomy.anatomical_length_px)],
    ["Maximum Body width (px, MobileSAM)", anatomyNumber(anatomy.max_body_width_px)],
    ["Width-to-length ratio", anatomyNumber(anatomy.width_to_length_ratio)],
    ["Head-to-Body size ratio", anatomy.head_to_body_size_ratio == null ? "Unavailable" : anatomyNumber(anatomy.head_to_body_size_ratio)],
    ["Measurement orientation (degrees)", anatomyNumber(anatomy.orientation_degrees)],
    ["Head integrity", integrity.classification ? String(integrity.classification).replaceAll("_", " ") : "Not assessed"],
    ["Head-integrity grade effect", integrity.grade_effect ? String(integrity.grade_effect).replaceAll("_", " ") : "Not assessed"],
    ["Head-integrity mask eligible", integrity.mask_eligibility?.eligible === true ? "Yes" : integrity.mask_eligibility ? "No" : "Not assessed"],
    ["Head-integrity severed end", integrity.cut_end_confirmed === true ? "Confirmed" : integrity.classification ? "Not confirmed" : "Not assessed"],
    ["Head-integrity cut character", integrity.cut_character ? String(integrity.cut_character).replaceAll("_", " ") : "Not established"],
    ["Head-integrity geometry decision", integrity.geometry_decision ? String(integrity.geometry_decision).replaceAll("_", " ") : "Not established"],
    ["Head-integrity near-end width ratios", Array.isArray(integrity.end_geometry) ? integrity.end_geometry.map((end) => `${String(end.axis || "").replaceAll("_", " ")}: ${Object.entries(end.near_end_width_ratios || {}).map(([name, value]) => `${name} ${value}`).join(", ")}`).join("; ") : "Not measured"],
    ["Head-integrity width profile", Array.isArray(integrity.width_profile_ratio) ? integrity.width_profile_ratio.join(", ") : "Not measured"],
    ["Head-integrity orientation reliable", integrity.orientation_reliable === true ? "Yes" : integrity.classification ? "No" : "Not assessed"],
    ["Head-integrity posterior source", integrity.posterior_source ? String(integrity.posterior_source).replaceAll("_", " ") : "Not established"],
    ["Head-integrity ownership reliable", integrity.reliable_ownership === true ? "Yes" : integrity.classification ? "No" : "Not assessed"],
    ["Head-integrity withheld reasons", Array.isArray(integrity.withheld_reasons) && integrity.withheld_reasons.length ? integrity.withheld_reasons.map((item) => String(item).replaceAll("_", " ")).join("; ") : "None recorded"],
    ["Head-integrity evidence", integrityEvidence || integrity.summary || "No head-integrity evidence recorded"],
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
    const status = row.status === "ASSIGNED" ? `ASSIGNED to ${sourceIds ? "source " : ""}Fish #${row.track_id}${owned ? sourceIds ? ` (display Fish #${evidence.id})` : "" : " (candidate only here)"}` : row.status || "Not recorded";
    for (const candidate of candidates) rows.push([
      `${part.region || "Part"}: ${part.source_class_name || part.grade || "detector candidate"}`,
      show(part.confidence), show(part.bbox), show(parentIds),
      candidate ? `Fish #${candidate.track_id}: ${show(candidate.score)}` : "Not recorded",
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
function inspectionResultOverlayEvidence(event, source) {
  if (source !== "upload" || uploadMaskPreview.file !== selectedUpload || !uploadMaskPreview.data) return null;
  const nativeSource = maskPreviewSource(uploadMaskPreview.data);
  const entry = maskPreviewEntries(uploadMaskPreview.data).find(row => String(row.id) === String(fishZoomId(event)));
  return entry && nativeSource ? {entry, source: nativeSource} : null;
}
function appendResultCard(parent, event) {
  const grade = resultGrade(event); const details = document.createElement("details"); details.className = "result-fish-card";
  const cardSource = resultsSource;
  details.dataset.grade = grade; details.style.borderLeftColor = gradeColors[grade] || gradeColors.Ungraded;
  const key = resultIdentity(event, resultDatasets[resultsSource].scope); const expanded = resultDisclosureStates.get(resultsSource) || new Set();
  details.dataset.fishKey = key; details.dataset.disclosureKey = `fish:${key}`;
  details.dataset.inspectionFishId = String(event.track_id ?? event.id ?? event.fish_id ?? "");
  const summary = document.createElement("summary"); const title = document.createElement("strong");
  const gradeLabel = event.analysis?.grading_evidence_mode === "experimental_unvalidated" ? "Experimental AI Grade (unvalidated)" : "Original AI Grade";
  title.textContent = `${event.fish_label || `Fish #${event.track_id ?? event.id ?? event.fish_id ?? "?"}`} · ${gradeLabel}: ${grade}`;
  const support = document.createElement("b"); support.textContent = `AI support: ${scoreText(weightedFinalSupport(event))}`;
  const provenance=globalThis.TambanFeatureMonitor?.gradeSources?.(event);
  const sourceLabels=provenance?Object.assign(document.createElement('span'),{className:'result-grade-sources',textContent:`Human-Verified Grade: ${provenance.human_verified_grade||'Not reviewed'} · Learning-Assisted Grade: ${provenance.learning_assisted_grade||'Unavailable'}`}):null;
  const matchingOverlay = inspectionResultOverlayEvidence(event, cardSource);
  const mask = maskReliabilitySummary(matchingOverlay ? {...event, segmentation: matchingOverlay.entry.segmentation} : event);
  const status = document.createElement("span"); status.className = "mask-reliability-indicator";
  status.textContent = mask.status === "Validated" ? "✓ Mask" : "⚠ Mask";
  status.title = `${mask.status}: ${mask.reason}`; status.setAttribute("aria-label", `Mask reliability: ${mask.status}. ${mask.reason}`);
  summary.append(title, status, support); if(sourceLabels)summary.append(sourceLabels); details.append(summary);
  let built = false;
  const populate = () => {
    if (!details.open || built) return; built = true;
    const body = document.createElement("div"); body.className = "result-fish-details";
    const overview = document.createElement("section"); overview.className = "fish-result-overview";
    overview.append(Object.assign(document.createElement("h4"), {textContent: "Overview"}));
    appendResultTable(overview, ["Result", "Recorded value"], [
      ["Original AI Grade", aiFinalGrade(event)], ["Original AI support", scoreText(weightedFinalSupport(event))],
      ["Final verdict source", provenance?.verdict_source || "No final verdict"],
      ["Human-Verified Grade", provenance?.human_verified_grade||'Not reviewed'],
      ["Learning-Assisted Grade", provenance?.learning_assisted_grade||'Unavailable'],
      ["Mask reliability", mask.status],
      ...(manualGrade(event) ? [["Separate operator review", manualGrade(event)]] : []),
      [grade === "Ungraded" ? "Ungraded reason" : "Decision", verdictReason(event).text || "No decision explanation recorded."],
    ]);
    const actions = document.createElement("div"); actions.className = "fish-result-actions";
    const zoom = Object.assign(document.createElement("button"), {type: "button", className: "button quiet", textContent: "Zoom fish"});
    zoom.addEventListener("click", () => {
      const entry = cardSource === "upload" ? maskPreviewEntries(uploadMaskPreview.data).find(row => String(row.id) === details.dataset.inspectionFishId) : null;
      if (entry && uploadMaskPreview.image) void openMaskPreviewFishZoom(entry);
      else void openFishZoom(cardSource, resultDatasets[cardSource]?.rows || [event], event);
    });
    actions.append(zoom);
    if (cardSource === "upload") globalThis.TambanLearning?.appendAction(actions, event, refreshUploadLearning);
    overview.append(actions); body.append(overview);
    if (globalThis.TambanFeatureMonitor) {
      const monitor = document.createElement("section"); monitor.setAttribute("aria-label", "Per-fish feature diagnostics");
      globalThis.TambanFeatureMonitor.renderFish(monitor, event, {expanded, disclosurePrefix: key, onInspect: (feature) => {
        void openFishZoom(cardSource, resultDatasets[cardSource]?.rows || [event], event,
          {layers: {mask: feature === "sam", measurements: feature === "size", cracks: feature === "crack"}});
      }});
      body.append(monitor);
    }
    lazyResultSection(body, "Model 1 / Model 2 Evidence", `${key}:A`, (section) => {
      appendResultTable(section, ["Evidence", "Recorded value"], resultEvidenceRows(event));
      const scores = event.analysis?.geometric_support?.original_scores || event.analysis?.weighted_scores || {};
      appendResultTable(section, ["Class", "Original weighted support (0–1)"], sessionGradeBuckets.filter((name) => name !== "Ungraded").map((name) => [name, scores[name]]));
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "Detection confidence, part confidence, weighted support and geometric points describe different evidence; support is not measured accuracy."}));
    }, expanded);
    lazyResultSection(body, "Geometry", `${key}:B`, (section) => {
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "Unreliable measurements remain visible as diagnostics. Grade support is not measured accuracy; geometric support cannot bypass missing evidence."}));
      appendResultTable(section, ["Measurement / evidence", "Value"], geometryStructuralRows(event));
      const evidence = inspectionResultOverlayEvidence(event, cardSource);
      if (evidence) appendResultTable(section, ["Source-matched geometry", "Value and reliability"], inspectionGeometryRows(evidence.entry, evidence.source));
    }, expanded);
    lazyResultSection(body, "Crack Detection", `${key}:cracks`, (section) => {
      appendResultTable(section, ["Damage evidence", "Recorded value"], surfaceDamageRows(event));
      const evidence = inspectionResultOverlayEvidence(event, cardSource);
      if (evidence) {
        const cracks = crackOverlayEvidence(evidence.entry, evidence.source);
        for (const candidate of cracks.candidates) {
          const inspect = Object.assign(document.createElement("button"), {type: "button", className: "button quiet crack-candidate-button", textContent: `Inspect candidate ${candidate.index + 1} · ${candidate.status} · ${candidate.severity}`});
          inspect.addEventListener("click", () => { selectInspectionFish(evidence.entry.id, {source: "upload"}); showCrackCandidate(evidence.entry, candidate, evidence.source); });
          section.append(inspect);
        }
      }
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "No reliable crack evidence does not establish absence of cracks. Only independently calibrated, reliable surface evidence can contribute; the feature monitor shows actual use."}));
    }, expanded);
    lazyResultSection(body, "Mask Reliability", `${key}:G`, (section) => {
      appendResultTable(section, ["Mask evidence", "Recorded value"], [["Reliability", mask.status], ["Explanation", mask.reason], ...segmentationEvidenceRows(event)]);
      const inspect = Object.assign(document.createElement("button"), {type: "button", className: "button quiet", textContent: "Highlight fish mask"});
      inspect.addEventListener("click", () => { void setMainViewerMode("masks").then(() => selectInspectionFish(details.dataset.inspectionFishId, {source: "upload"})); });
      inspect.disabled = cardSource !== "upload"; section.append(inspect);
    }, expanded);
    lazyResultSection(body, "Image Features and Measurements", `${key}:C`, (section) => {
      appendResultTable(section, ["Region", "Status", "Bounding box", ...measurementColumns.map(([, label]) => label)], measurementRows(event));
      appendResultTable(section, ["Texture / mask evidence", "Recorded value"], textureEvidenceRows(event));
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "Primary features use exclusive whole-fish MobileSAM pixels. Body-window measurements remain supplementary. Rectangular ROI color is a legacy diagnostic and may include background. See Feature monitoring for the measurement method, calibration and actual grading use. Brightness uses HSV value (brightness proxy). Physical dimensions require validated calibration. Yellow and highlight values are not validated defect or shininess detection."}));
    }, expanded);
    lazyResultSection(body, "Grading Explanation", `${key}:D`, (section) => {
      appendResultTable(section, ["Decision stage", "Recorded result"], finalExplanationRows(event));
      const metadata = document.createElement("details"); const heading = document.createElement("summary"); heading.textContent = "Model, source and threshold configuration"; metadata.append(heading);
      metadata.addEventListener("toggle", () => {
        if (!metadata.open || metadata.querySelector("pre")) return;
        const pre = document.createElement("pre"); pre.textContent = JSON.stringify(event, null, 2); metadata.append(pre);
      });
      section.append(metadata);
      if (event._inspection_source !== "upload" && event._inspection_source !== "history") appendManualReviewPanel(section, event);
    }, expanded);
    lazyResultSection(body, "Technical diagnostics · Processing and Hardware", `${key}:F`, (section) => {
      appendResultTable(section, ["Processing diagnostic", "Recorded value"], inspectionPerformanceRows(event, resultDatasets[resultsSource].metadata));
    }, expanded);
    lazyResultSection(body, "Anatomical Association Debug View", `${key}:association`, (section) => {
      section.append(Object.assign(document.createElement("p"), {className: "muted", textContent: "Raw detections and candidate parents are diagnostic evidence. A candidate is owned by this fish only when its recorded assignment says so. Missing historical diagnostics are shown as Not recorded."}));
      appendResultTable(section, ["Part / detector label", "Raw confidence (0–1)", "Recorded bounding box", "Candidate Fish IDs", "Candidate matching score", "Orientation compatibility", "Mask compatibility", "Image / crop clipping", "Acceptance thresholds", "Final assignment", "Decision reason", "Failed candidate checks", "Coordinate provenance"], anatomicalAssociationRows(event));
      const inspect = Object.assign(document.createElement("button"), {type: "button", className: "button quiet", textContent: "Show candidates for this fish in main viewer"});
      inspect.disabled = event._inspection_source !== "upload" && resultsSource !== "upload";
      inspect.addEventListener("click", () => { selectInspectionFish(event.track_id ?? event.id ?? event.fish_id); if (elements.maskPreviewAssociation) elements.maskPreviewAssociation.checked = true; renderMaskPreview(); });
      section.append(inspect);
    }, expanded);
    details.append(body);
  };
  summary.addEventListener("click", () => {
    selectInspectionFish(details.dataset.inspectionFishId, {source: cardSource});
  });
  details.addEventListener("toggle", populate); details.open = expanded.has(`fish:${key}`); parent.append(details); populate(); return details;
}
function renderResultsDashboard(history, {source = "live", complete = false, metadata = {}, scope = null, renderOnly = false} = {}) {
  if (!renderOnly) {
    const dataset = resultDatasets[source]; const nextScope = scope || (source === "live" ? resultsScope() : dataset.scope || "photo");
    if (dataset.scope !== nextScope) { dataset.rows = []; resultDisclosureStates.delete(source); dataset.scope = nextScope; }
    dataset.rows = uniqueResultEvents(history, nextScope, dataset.rows, complete).map((event) => ({...event, _inspection_source: source}));
    dataset.metadata = {...dataset.metadata, ...metadata};
  }
  if (!renderOnly && source !== resultsSource) return;
  const dataset = resultDatasets[resultsSource]; const rows = dataset.rows; const key = JSON.stringify([resultsSource, dataset.scope, dataset.metadata, rows]);
  if (key === recentHistoryKey && resultsRenderedFilter === resultsFilter && elements.resultsGroups.childElementCount) return;
  rememberResultsDisclosures(); renderedResultsSource = resultsSource; recentHistoryKey = key; resultsEvents = rows;
  if (resultsSource === "upload") globalThis.TambanViewerFeatures?.update("upload", rows);
  globalThis.TambanFeatureMonitor?.renderOverview(document.getElementById("feature-monitor"), rows,
    {source: dataset.metadata.source_name || (resultsSource === "upload" ? "Uploaded media" : "Live inspection"), processing: resultsSource === "upload" && uploadInFlight});
  resultsRenderedFilter = resultsFilter;
  const counts = Object.fromEntries(["All", ...sessionGradeBuckets].map((grade) => [grade, grade === "All" ? rows.length : rows.filter((event) => resultGrade(event) === grade).length]));
  elements.resultsCounts.replaceChildren();
  const countCards = [
    ["All Fish", "All", counts.All, "all"],
    ["Class A", "Class A", counts["Class A"], "class-a"],
    ["Class B", "Class B", counts["Class B"], "class-b"],
    ["Class C", "Class C", counts["Class C"], "class-c"],
    ["Rejected", "Rejected", counts.Rejected, "rejected"],
    ["Ungraded", "Ungraded", counts.Ungraded, "ungraded"],
  ];
  countCards.forEach(([label, category, count, tone]) => {
    const item = document.createElement(category ? "button" : "div");
    item.className = `results-count-card ${tone}`;
    if (category) {
      item.type = "button";
      item.dataset.resultsFilter = category;
      item.setAttribute("aria-pressed", String(category === resultsFilter));
      item.addEventListener("click", () => {
        resultsFilter = category;
        recentHistoryKey = null;
        renderResultsDashboard(null, {renderOnly: true});
      });
      item.classList.toggle("active", category === resultsFilter);
    } else {
      item.setAttribute("aria-label", `${label}: ${count} fish`);
    }
    item.append(Object.assign(document.createElement("small"), {textContent: label}), Object.assign(document.createElement("strong"), {textContent: String(count)}));
    elements.resultsCounts.append(item);
  });
  elements.resultsSource.value = resultsSource;
  const visible = resultsFilter === "All" ? rows : rows.filter((event) => resultGrade(event) === resultsFilter);
  const sourceName = dataset.metadata.source_name || (resultsSource === "upload" ? "Uploaded photo" : "Live inspection session");
  elements.resultsSummary.textContent = resultsSource === "upload"
    ? `${visible.length} shown / ${rows.length} fish · Counts and groups use Original AI Grade. Human reviews and accepted assistance are shown separately.`
    : `${sourceName} · ${visible.length} shown / ${rows.length} unique fish. Expand a class, then a fish, to inspect its evidence.`;
  elements.resultsSummary.title = sourceName;
  if (dataset.metadata.normalization_error) elements.resultsSummary.textContent += ` ${dataset.metadata.normalization_error}`;
  elements.resultsGroups.replaceChildren();
  const groups = resultsFilter === "All" ? sessionGradeBuckets : [resultsFilter];
  const expanded = resultDisclosureStates.get(resultsSource) || new Set();
  groups.forEach((grade) => {
    const groupRows = visible.filter((event) => resultGrade(event) === grade); if (!groupRows.length && resultsFilter === "All") return;
    const group = document.createElement("details"); group.className = "result-grade-group"; group.dataset.grade = grade; group.dataset.disclosureKey = `group:${grade}`;
    const summary = document.createElement("summary"); summary.append(Object.assign(document.createElement("span"), {textContent: grade}), Object.assign(document.createElement("b"), {textContent: String(groupRows.length)})); group.append(summary);
    let built = false;
    const populate = () => {
      if (!group.open || built) return; built = true; const cards = document.createElement("div"); cards.className = "result-fish-cards"; let rendered = 0;
      const more = document.createElement("button"); more.type = "button"; more.className = "button quiet result-load-more";
      const batch = () => { const end = Math.min(rendered + 50, groupRows.length); for (; rendered < end; rendered++) appendResultCard(cards, groupRows[rendered]); more.textContent = `Show next ${Math.min(50, groupRows.length - rendered)} fish (${rendered} / ${groupRows.length})`; more.hidden = rendered >= groupRows.length; };
      more.addEventListener("click", batch); group.append(cards, more); batch();
    };
    group.ensureFishCard = (identity) => {
      group.open = true; populate();
      const find = () => [...group.querySelectorAll("details[data-inspection-fish-id]")].find(card => card.dataset.inspectionFishId === String(identity));
      let card = find(), more = group.querySelector(".result-load-more");
      while (!card && more && !more.hidden) { more.click(); card = find(); }
      return card;
    };
    group.addEventListener("toggle", populate); group.open = expanded.has(`group:${grade}`) || resultsFilter !== "All"; elements.resultsGroups.append(group); populate();
  });
  if (!visible.length) {
    const empty = document.createElement("p"); empty.className = "history-empty";
    empty.textContent = resultsSource === "upload" && !rows.length
      ? dataset.metadata.analysis_mode === "part_preview" ? "Part preview complete. Individual fish grading is unavailable."
        : "No fish detected. Replace the media or run analysis again."
      : "No fish match this classification yet.";
    elements.resultsGroups.append(empty);
  }
}
function selectResultsSource(source) {
  if (!resultDatasets[source] || source === "upload" && !resultDatasets.upload.scope) return;
  rememberResultsDisclosures(); resultsSource = source; recentHistoryKey = null;
  renderResultsDashboard(null, {renderOnly: true});
  if (source === "live") void loadResultsDashboard();
}
function mountResultsDashboard(inUpload = false) {
  if (inUpload) {
    elements.uploadResults.append(elements.resultsDashboard);
    const complete = Boolean(resultDatasets.upload?.scope);
    // A completed zero-fish analysis still has results and usable exports.
    document.getElementById("upload-results-placeholder")?.classList.toggle("hidden", complete);
    elements.uploadResults.classList.toggle("hidden", !complete);
  }
  else resultsHomeAnchor.after(elements.resultsDashboard);
  if (typeof syncUploadWorkspaceLayout === "function") syncUploadWorkspaceLayout();
}
let resultsRequestInFlight = false;
let loadedResultsRevision = null;
async function loadResultsDashboard() {
  const scope = resultsScope(); const revision = analyticsVersion(latestStatus);
  if (resultsRequestInFlight || selectedView !== "live" || resultsSource !== "live" || loadedResultsRevision === revision) return;
  resultsRequestInFlight = true;
  try {
    const response = await fetch("/api/history?page=1&page_size=100&range_name=current_session");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    let items = data.items || data.recent_history || [];
    for (let page = 2; page <= Number(data.total_pages || 1); page += 1) {
      const pageResponse = await fetch(`/api/history?page=${page}&page_size=100&range_name=current_session`);
      if (!pageResponse.ok) throw new Error(`HTTP ${pageResponse.status}`);
      const pageData = await pageResponse.json();
      items = items.concat(pageData.items || []);
    }
    if (scope !== resultsScope() || revision !== analyticsVersion(latestStatus)) return;
    renderResultsDashboard(items, {source: "live", scope, metadata: {source_name: "Live inspection session", session_id: scope, model_info: latestStatus?.model_info}});
    loadedResultsRevision = revision;
  } catch (error) {
    if (resultsSource === "live") elements.resultsSummary.textContent = `Unable to load fish-level results: ${error.message}`;
  } finally {
    resultsRequestInFlight = false;
  }
}
function selectedResultEvents() { return uniqueResultEvents(resultsEvents, resultDatasets[resultsSource].scope).filter((event) => resultsFilter === "All" || resultGrade(event) === resultsFilter); }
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
  return hasBodyWidthExportEvidence(event) && Boolean(geometry && typeof geometry === "object" &&
    Object.hasOwn(geometry, "original_grade") && Object.hasOwn(geometry, "final_grade"));
}
async function normalizeInspectionFish(fish, sourceMetadata = {}) {
  const rows = Array.isArray(fish) ? fish : [];
  const withRecordedDates = (events) => events.map((event) => {
    const timestamp = recordedResultTimestamp(event, sourceMetadata);
    return timestamp && !event.timestamp ? {...event, timestamp} : event;
  });
  if (rows.every(hasCompleteInspectionAnalysis)) return withRecordedDates(rows);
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
async function ensureNormalizedResultsForExport() {
  const source = resultsSource; const dataset = resultDatasets[source]; const scope = dataset.scope;
  if (dataset.rows.every(hasCompleteInspectionAnalysis)) return true;
  const submittedRows = dataset.rows;
  try {
    const fish = await normalizeInspectionFish(submittedRows, dataset.metadata);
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
function resultExportRecord(event) {
  const analysis = event.analysis || {}; const geometry = analysis.geometric_support || {};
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
  const overallEvidence = analysis.supporting_feature_fusion || {};
  const overallApplied = overallEvidence.contribution_applied === true;
  const originalModel2 = overallEvidence.original_model2_decision || {};
  const record = {
    "Fish ID": event.fish_label || `Fish #${event.track_id ?? event.id ?? event.fish_id ?? "?"}`,
    "Unique identity": resultIdentity(event, resultDatasets[resultsSource].scope),
    "Source": resultDatasets[resultsSource].metadata.source_name || resultsSource,
    "Timestamp": timestamp, "Original weighted grade": geometry.original_grade || "Not recorded",
    "Original weighted support (0-1)": geometry.original_support ?? "", "Final AI grade": aiFinalGrade(event),
    "Original AI Grade": aiFinalGrade(event),
    "Final Verdict Source": globalThis.TambanFeatureMonitor?.gradeSources(event)?.verdict_source || "",
    "Human-Verified Grade": globalThis.TambanFeatureMonitor?.gradeSources?.(event).human_verified_grade || globalThis.TambanLearning?.verified(event) || "",
    "Learning-Assisted Grade": globalThis.TambanFeatureMonitor?.gradeSources?.(event).learning_assisted_grade || "",
    "Displayed grade source": "Original AI Grade",
    "Learning observation ID": event.learning?.observation_id || "",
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
    "Measured fish length (px)": measuredNumber(fishGeometry.fish_length_px),
    "Maximum body width (px)": measuredNumber(fishGeometry.max_body_width_px),
    "Relative body width ratio (segmentation)": measuredNumber(fishGeometry.relative_width_ratio),
    "Anatomical height-to-width ratio (centerline length / Body width)": measuredNumber(fishGeometry.anatomical_height_to_width_ratio),
    "Estimated anatomical height-to-width ratio": estimated ? fishGeometry.candidate_measurements?.anatomical_height_to_width_ratio ?? "" : "",
    "Estimated anatomical width-to-length ratio": estimated ? fishGeometry.candidate_measurements?.anatomical_width_to_length_ratio ?? "" : "",
    "HSV uses fish-only pixels": analysis.color?.["Whole Fish"]?.foreground_only === true,
    "HSV foreground scope": analysis.color?.["Whole Fish"]?.mask_scope || analysis.color?.["Whole Fish"]?.source || "Unavailable",
    "Color support shift": analysis.feature_fusion?.color?.score_shift ?? "",
    "Color support reason": analysis.feature_fusion?.color?.contribution_reason || "Not calibrated",
    "Crack mask support": analysis.surface_damage?.mask_support_status || "Unavailable",
    "Feature grading mode": analysis.feature_fusion?.development_support?.mode || "validated_only",
    "Provisional feature support shift": analysis.feature_fusion?.development_support?.total_score_shift || 0,
    "Provisional feature contributions": JSON.stringify(analysis.feature_fusion?.development_support || {}),
    "Overall configured feature weights": JSON.stringify(analysis.supporting_feature_fusion?.configuration?.weights || {}),
    "Overall effective feature weights": JSON.stringify(Object.fromEntries(Object.entries(analysis.supporting_feature_fusion?.components || {}).map(([key, value]) => [key, value.effective_weight]))),
    "Overall weighted feature evidence": JSON.stringify(analysis.supporting_feature_fusion || {}),
    "Overall weighted mixture applied": overallApplied,
    "Overall applied feature weights": JSON.stringify(Object.fromEntries(Object.entries(overallEvidence.components || {}).map(([name, component]) => [name, name==='model2'&&originalModel2.used===true ? originalModel2.applied_weight : overallApplied ? component.applied_weight ?? component.effective_weight ?? 0 : 0]))),
    "Overall actual weighted contributions": JSON.stringify(Object.fromEntries(Object.entries(overallEvidence.components || {}).map(([name, component]) => [name, name==='model2'&&originalModel2.used===true ? originalModel2.actual_weighted_contribution : Object.fromEntries(Object.entries(component.actual_weighted_contribution || component.weighted_contribution || {}).map(([grade, value]) => [grade, overallApplied ? value : 0]))]))),
    "Fish measurement status": fishGeometry.status || "unavailable",
    "Fish measurement reliability": fishGeometry.reliability || "Unavailable",
    "Fish measurement reliability reasons": Array.isArray(fishGeometry.reasons) ? fishGeometry.reasons.join("; ") : "No per-fish silhouette measurement recorded",
    "Fish measurement method": fishGeometry.method || "Unavailable",
    "Fish orientation (degrees)": measuredNumber(fishGeometry.orientation_degrees),
    "Measurement validation": !estimated && fishGeometry.measurement_validated === true ? "Validated" : "Not validated",
    "Silhouette measurement used for grading": !estimated && fishGeometry.used_for_grading === true,
    "Anatomical length (px, MobileSAM)": analysis.anatomical_measurements?.status === "measured" ? analysis.anatomical_measurements.anatomical_length_px ?? "" : "",
    "Maximum Body width (px, MobileSAM)": analysis.anatomical_measurements?.status === "measured" ? analysis.anatomical_measurements.max_body_width_px ?? "" : "",
    "Width-to-length ratio (MobileSAM)": analysis.anatomical_measurements?.status === "measured" ? analysis.anatomical_measurements.width_to_length_ratio ?? "" : "",
    "Head-to-Body size ratio (MobileSAM)": analysis.anatomical_measurements?.status === "measured" && analysis.anatomical_measurements.head_to_body_size_ratio != null ? analysis.anatomical_measurements.head_to_body_size_ratio : "",
    "Head integrity classification": analysis.head_integrity?.classification || "",
    "Head integrity mask eligible": analysis.head_integrity?.mask_eligibility?.eligible === true ? "Yes" : analysis.head_integrity ? "No" : "",
    "Head integrity severed end": analysis.head_integrity?.cut_end_confirmed === true ? "Confirmed" : analysis.head_integrity ? "Not confirmed" : "",
    "Head integrity cut character": analysis.head_integrity?.cut_character || "",
    "Head integrity geometry decision": analysis.head_integrity?.geometry_decision || "",
    "Head integrity orientation reliable": analysis.head_integrity?.orientation_reliable === true ? "Yes" : analysis.head_integrity ? "No" : "",
    "Head integrity width profile": Array.isArray(analysis.head_integrity?.width_profile_ratio) ? analysis.head_integrity.width_profile_ratio.join(", ") : "",
    "Head integrity posterior source": analysis.head_integrity?.posterior_source || "",
    "Head integrity ownership reliable": analysis.head_integrity?.reliable_ownership === true ? "Yes" : analysis.head_integrity ? "No" : "",
    "Head integrity withheld reasons": Array.isArray(analysis.head_integrity?.withheld_reasons) ? analysis.head_integrity.withheld_reasons.join("; ") : "",
    "Head integrity evidence": Array.isArray(analysis.head_integrity?.evidence) ? analysis.head_integrity.evidence.join("; ") : analysis.head_integrity?.summary || "",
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
  return {...record, ...(globalThis.TambanFeatureMonitor?.exportColumns?.(event)||{}), ...flattenResultData(event, "record"),
    "Estimated fish length (px; sampled mask)": estimatedNumber(candidates.fish_length_px),
    "Estimated maximum body width (px; sampled mask)": estimatedNumber(candidates.max_body_width_px),
    "Estimated relative body width ratio": estimatedNumber(candidates.relative_width_ratio),
    "Estimated geometry interpretation": fusion.development_support?.features?.width?.applied_shift > 0 ? "Native-pixel estimate used for provisional development support only. Biological grading calibration is pending; excluded from centimeter measurement." : samEstimated ? "Native-pixel estimate from an experimental MobileSAM candidate; fish ownership and anatomical boundaries are not validated. Excluded from centimeters and width grading." : estimated ? "Native-pixel estimate from a sampled CPU mask; not validated for anatomical measurement, centimeters, or width grading" : "",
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
    "Anatomical association diagnostics": JSON.stringify(analysis.quality_inference?.association || analysis.association || event.association || {}),
    "Anatomical part decisions and candidate scores": JSON.stringify((analysis.quality_inference?.association || analysis.association || event.association || {}).parts || []),
    "Anatomical inference and clipping provenance": JSON.stringify(analysis.quality_inference || {}),
    "Raw Model 2 detection diagnostics": JSON.stringify(analysis.model2_debug || {}),
  };
}
async function exportResultsCsv() {
  if (!selectedResultEvents().every(hasCompleteInspectionAnalysis) && !await ensureNormalizedResultsForExport()) return;
  const records = selectedResultEvents().map(resultExportRecord);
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
  const blob = new Blob([`\ufeff${lines.join("\r\n")}`], {type: "text/csv;charset=utf-8"}); const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = `fish-inspection-${resultsSource}-${resultsFilter.toLowerCase().replaceAll(" ", "-")}.csv`; link.click(); URL.revokeObjectURL(link.href);
}
let researchExportInFlight = false;
async function exportResearchDataset(fromHistory = false) {
  if (researchExportInFlight) return;
  const status = $(fromHistory ? "export-feedback" : "results-research-status");
  const buttons = [$("results-export-research"), $("export-research-button")].filter(Boolean);
  let payload;
  try {
    if (fromHistory) {
      const range = selectedExportRange();
      if (range === "specific_session" && !elements.exportSession.value) throw new Error("Choose an inspection run.");
      payload = {range: range === "specific_session" ? "current_session" : range,
        start_date: elements.exportStartDate.value || null, end_date: elements.exportEndDate.value || null};
      if (range === "specific_session") payload.session_id = elements.exportSession.value;
    } else {
      const rows = selectedResultEvents();
      if (!rows.length) throw new Error("No fish are selected. Use the inspection export dialog for an empty session snapshot.");
      const observationIds = rows.map(row => row.learning?.observation_id);
      if (observationIds.every(Boolean)) payload = {observation_ids: [...new Set(observationIds)]};
      else if (resultsSource === 'upload' && resultDatasets.upload.metadata.video_job_id) {
        payload = {video_job_id: resultDatasets.upload.metadata.video_job_id, fish_ids: rows.map(row => row.id ?? row.track_id)};
      }
      else if (resultsSource === "live") {
        const sessions = [...new Set(rows.map(row => row.session_id).filter(Boolean))];
        if (sessions.length !== 1 || !rows.every(row => row.session_id === sessions[0] && Number.isInteger(row.track_id)))
          throw new Error("Choose a saved inspection run in the export dialog to export these history records.");
        payload = {session_id: sessions[0], track_ids: rows.map(row => row.track_id), range: "current_session"};
      } else throw new Error("Retained source evidence is unavailable for these results. Analyze the original photo again to create saved observations, then export.");
    }
    researchExportInFlight = true;
    buttons.forEach(button => { button.disabled = true; });
    status.textContent = "Preparing research ZIP with source pixels, feature evidence and split audit…";
    const response = await fetch("/api/export/research", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || `HTTP ${response.status}`);
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = response.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1] || "fish-research-dataset.zip";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    status.textContent = "Research ZIP downloaded. Read manifest.json and provenance/split_audit.json before calibration; missing evidence is listed explicitly.";
  } catch (error) {
    status.textContent = `Research export unavailable: ${error instanceof Error ? error.message : String(error)}`;
  } finally {
    researchExportInFlight = false;
    buttons.forEach(button => { button.disabled = false; });
  }
}
function resultReportHtml(rows = selectedResultEvents()) {
  const htmlEscape = (value) => String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll("\"", "&quot;");
  const table = (headers, values) => `<table><thead><tr>${headers.map((header) => `<th>${htmlEscape(header)}</th>`).join("")}</tr></thead><tbody>${values.map((row) => `<tr>${row.map((value) => `<td>${htmlEscape(value == null || value === "" ? "Not recorded" : value)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  const jsonTable = (value) => table(["Recorded field", "Value"], Object.entries(flattenResultData(value)).map(([key, item]) => [key, typeof item === "string" ? item : String(item)]));
  const distribution = sessionGradeBuckets.map((grade) => [grade, rows.filter((event) => resultGrade(event) === grade).length]);
  const groups = sessionGradeBuckets.map((grade) => [grade, rows.filter((event) => resultGrade(event) === grade)]).filter(([, items]) => items.length);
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
    const featureHtml = `<h4>Feature Measurements and Grading Contributions</h4><p>Configured policy: Model 2 70%, size 15%, crack candidates 5%, color 5%, texture 5%. Applied weights and contributions below are recorded evidence; unavailable or unvalidated features remain excluded. Surface candidates are not confirmed cracks. Raw values retain their recorded measurement scope and units.</p>${(globalThis.TambanFeatureMonitor?.exportRows?.(event)||[]).map(feature=>`<h4>${htmlEscape(feature.label)}</h4>${table(['Feature measurement / evidence','Recorded value'],Object.entries(feature.fields).map(([key,value])=>[key,key.endsWith('(JSON)')?JSON.stringify(JSON.parse(value),null,2):value]))}`).join('')}`;
    const article = `<article><h3>${htmlEscape(event.fish_label || `Fish #${event.track_id ?? event.id ?? "?"}`)} · ${htmlEscape(resultGrade(event))} · Final support ${htmlEscape(scoreText(weightedFinalSupport(event)))}</h3><h4>A. Grading Evidence</h4>${table(["Evidence", "Value"], resultEvidenceRows(event))}${table(["Class", "Original weighted support", "Final combined support"], scores)}${detections.length ? table(["Model 2 label", "Region", "Class", "Confidence (0–1)", "Original bbox (px)"], detections) : "<p>Model 2 detections: Not Detected</p>"}<h4>B. Body Width and Geometric Analysis</h4>${table(["Measurement", "Value"], bodyWidthRows(event))}<h4>C. Image Features and Measurements</h4>${measurements}${table(["Texture evidence", "Value"], [["Status", texture.status || "unavailable"], ["Unavailable reason", texture.missing_value_reason || (texture.status === "measured" ? "" : "Texture analysis was not recorded")], ["Recorded texture evidence", JSON.stringify(texture)]])}<h4>D. Final Grading Explanation</h4>${table(["Decision stage", "Result"], finalExplanationRows(event))}<h4>E. Structural Damage Evidence</h4>${table(["Damage evidence", "Value"], damageRows)}<h4>F. Processing and Hardware</h4><p>Fish-observation timings and shared frame costs have separate scopes. Grading can enclose color and texture work; do not sum nested stages or repeated frame totals. GPU memory is a recorded process observation, not this fish's allocation. CUDA model inference does not imply GPU GrabCut.</p>${jsonTable({fish_observation_performance: analysis.performance || {}, shared_frame_performance: analysis.frame_performance || {}, fish_mask: analysis.fish_mask || {}, mask_context_snapshot: analysis.mask_context || {}})}<h4>Model, source and threshold configuration</h4>${jsonTable({session_id: event.session_id || null, timestamp: recordedResultTimestamp(event, resultDatasets[resultsSource].metadata) || null, inspection_source: analysis.inspection_source || {}, traceability: analysis.traceability || {}, grading_config: gradingConfig, width_threshold_configuration: analysis.body_width?.threshold_configuration || {}})}</article>`;
    const segmentation = analysis.segmentation || {};
    const segmentationHtml = segmentation.backend === "mobilesam_experimental" || segmentation.experimental === true
      ? `<h4>G. Experimental Fish Mask</h4><p>Candidate masks and shadow ownership do not change the active verdict. A high model score is not proof of fish identity.</p>${jsonTable({backend: segmentation.backend || null, state: segmentation.status || null, ownership_checks: segmentation.ownership_status || null, validation: "Not independently validated (experimental)", reliability_reasons: segmentation.reasons || [], checkpoint_sha256: segmentation.checkpoint_sha256 || null, frame_id: segmentation.mask_overlay?.frame_id ?? segmentation.frame_id ?? null, timings: segmentation.timings || {}, shadow_association_not_applied: segmentation.shadow_association || {}})}` : "";
    return article.replace("</article>", `${featureHtml}${segmentationHtml}</article>`);
  }).join("")}</section>`).join("");
  const metadata = resultDatasets[resultsSource].metadata;
  const dates = rows.map((event) => recordedResultTimestamp(event, metadata)).filter(Boolean).sort();
  const dateRange = dates.length ? dates[0] === dates.at(-1) ? dates[0] : `${dates[0]} to ${dates.at(-1)}` : metadata.analyzed_at || "Not recorded";
  return `<!doctype html><html><head><meta charset="UTF-8"><title>Tamban Fish Inspection Report</title><style>@page{size:A4;margin:16mm 14mm;@bottom-right{content:"Page " counter(page) " of " counter(pages);font:9px Arial}}body{font:10px/1.45 Arial,sans-serif;color:#172b29;margin:0}h1{font-size:22px;color:#0e5a78;margin:0 0 8px}h2{font-size:16px;border-bottom:2px solid #137c9e;padding-bottom:5px;break-after:avoid}h3{font-size:13px;background:#edf8f4;padding:8px;break-after:avoid}h4{font-size:11px;margin:12px 0 5px;break-after:avoid}p{margin:5px 0}article+article{break-before:page}table{border-collapse:collapse;width:100%;table-layout:fixed;margin:5px 0 12px}thead{display:table-header-group}tr{break-inside:avoid}th,td{border:1px solid #d4dcd5;padding:5px;text-align:left;vertical-align:top;overflow-wrap:anywhere;white-space:pre-wrap}th{background:#f1f7f5}header{border-bottom:1px solid #d4dcd5;padding-bottom:12px}footer{font-size:9px;color:#68756d;margin-top:12px}@media screen{body{max-width:900px;padding:24px;margin:auto}}</style></head><body><header><h1>Tamban Fish Inspection Report</h1><p>Inspection source: ${htmlEscape(metadata.source_name || resultsSource)}</p><p>Inspection dates: ${htmlEscape(dateRange)}</p><p>Export filter: ${htmlEscape(resultsFilter)} · Unique fish: ${rows.length} · Generated: ${htmlEscape(new Date().toLocaleString())}</p></header><h2>Original AI Grade distribution</h2>${table(["Original AI Grade", "Unique fish"], distribution)}<h2>Separate grade sources</h2>${table(["Fish", "Original AI Grade", "Human-Verified Grade", "Learning-Assisted Grade"], rows.map(event=>{const s=globalThis.TambanFeatureMonitor?.gradeSources?.(event)||{original_ai_grade:aiFinalGrade(event)};return [event.track_id??event.id,s.original_ai_grade,s.human_verified_grade||"Not reviewed",s.learning_assisted_grade||"Unavailable"];}))}<p>Manual corrections are separate reviewed labels, not successful automatic classifications. Accuracy requires independent evaluation.</p><h2>Grading methodology</h2><p>Model 1 locates each fish. Model 2 provides Body / Head / Tail classification evidence with original weights 50% / 30% / 20%. The recorded policy determines effective weights and acceptance safeguards. Validated Class C geometric support is bounded and applied once after weighted classification. Silhouette measurements report rotation-aware pixel length and associated Body width when geometry passes reliability checks. Bounding-box width remains a separate diagnostic proxy. Supporting size, surface-pattern, HSV and texture evidence can contribute only when the recorded source, measurement and calibration gates pass. The configured weights are Model 2 70%, size 15%, surface pattern 5%, HSV 5%, texture 5%; unavailable evidence is excluded and remaining weights are normalized. Suspected surface patterns are not confirmed cracks. Detection confidence, part confidence, weighted support and 0–10 geometric points are separate quantities.</p>${cards}<footer>Rectangular ROI colour measurements are diagnostics and may include background. Physical dimensions require an applied, validated calibration matching the source and frame. Anatomical measurement validation is separate from pixel geometry reliability. Original AI verdicts remain separate from operator reviews.</footer></body></html>`;
}
async function exportResultsPdf() {
  const report = window.open("", "_blank"); if (!report) return;
  if (!selectedResultEvents().every(hasCompleteInspectionAnalysis) && !await ensureNormalizedResultsForExport()) { report.close(); return; }
  report.document.write(resultReportHtml()); report.document.close(); report.focus(); setTimeout(() => report.print(), 250);
}

function manualChoiceForDisplay(value) { return String(value || "").replace(/^Class\s+/i, ""); }
function appendManualReviewPanel(container, event) {
  const currentManual = manualGrade(event); if (!needsReview(event) && !currentManual) return;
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
  if (currentManual) { const clear = document.createElement("button"); clear.type = "button"; clear.className = "button quiet"; clear.textContent = "Clear manual grade"; clear.addEventListener("click", () => submitManualReview(event, null, clear, message, reviewer.value)); controls.append(clear); }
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
    if (updated) openHistoryAnalysis(updated); await getStatus();
    if (selectedView === "history") await loadHistory();
    else if (selectedView === "review") await loadReviewQueue();
  } catch (error) { message.classList.add("error"); message.textContent = error instanceof Error ? error.message : "Manual review could not be saved."; button.disabled = false; }
}
function openHistoryAnalysis(event) {
  let dialog = $("history-analysis-dialog");
  if (!dialog) { dialog = document.createElement("dialog"); dialog.id = "history-analysis-dialog"; dialog.className = "history-analysis-dialog"; document.body.append(dialog); }
  dialog.replaceChildren(); const close = document.createElement("button"); close.className = "icon-button"; close.type = "button"; close.textContent = "x"; close.setAttribute("aria-label", "Close analysis"); close.addEventListener("click", () => dialog.close());
  const title = document.createElement("h2"); title.textContent = `${event.fish_label || `Fish #${event.track_id}`} full analysis`; const content = document.createElement("div"); appendResultCard(content, {...event, _inspection_source: "history"}); content.querySelector("details")?.setAttribute("open", ""); appendManualReviewPanel(content, event); dialog.append(close, title, content);
  title.id = "history-analysis-title";
  dialog.setAttribute("aria-labelledby", title.id);
  if (typeof dialog.showModal === "function") dialog.showModal(); else dialog.setAttribute("open", "");
}

function activeModel2Id(data = latestStatus) {
  return data?.active_model2_id || data?.model_info?.quality?.model_id || "";
}
function modelCanGrade(model) {
  return Boolean(model?.is_compatible_grading) && model?.availability === "available";
}
function setModelSelectorStatus(message, isError = false) {
  if (elements.model2SelectorStatus.textContent !== message) elements.model2SelectorStatus.textContent = message;
  if (elements.model2SelectorStatus.classList.contains("error") !== isError) elements.model2SelectorStatus.classList.toggle("error", isError);
}
function modelOptionLabel(model) {
  const suffix = [model.is_default_model2 ? "default" : "", model.is_loaded ? "loaded" : "", modelCanGrade(model) ? "" : "unavailable"].filter(Boolean).join(", ");
  return `${model.name || model.display_name || model.id}${suffix ? ` (${suffix})` : ""}`;
}
function renderModelSelectorOptions(activeId = activeModel2Id()) {
  const selects = [elements.model2Selector, elements.liveModelSelector].filter(Boolean);
  selects.forEach((select) => select.replaceChildren());
  if (!modelSelectorModels.length) {
    const option = document.createElement("option"); option.textContent = "No requested Model 2 checkpoints found"; option.disabled = true; option.selected = true;
    selects.forEach((select) => { select.append(option.cloneNode(true)); select.disabled = true; });
    return;
  }
  const selectedId = modelSelectorModels.some((model) => model.id === activeId)
    ? activeId
    : modelSelectorModels[0].id;
  selects.forEach((select) => {
    const groups = [document.createElement("optgroup"), document.createElement("optgroup")];
    groups[0].label = "Other Model 2 models";
    groups[1].label = "V3 segmentation models";
    modelSelectorModels.forEach((model) => {
      const option = document.createElement("option");
      option.value = model.id;
      option.textContent = modelOptionLabel(model);
      option.disabled = !modelCanGrade(model);
      option.selected = model.id === selectedId;
      groups[MODEL2_V3_IDS.has(model.id) ? 1 : 0].append(option);
    });
    groups.filter((group) => group.children.length).forEach((group) => select.append(group));
    select.value = selectedId;
  });
}
function syncModelSelector(data = latestStatus) {
  const selects = [elements.model2Selector, elements.liveModelSelector].filter(Boolean);
  if (modelSelectorChanging) {
    selects.forEach((select) => { select.disabled = true; select.title = "The selected model is loading."; });
    return;
  }
  if (!modelSelectorModels.length) {
    selects.forEach((select) => { select.disabled = true; select.title = "The requested Model 2 checkpoints are unavailable."; });
    return;
  }
  const activeId = activeModel2Id(data);
  selects.forEach((select) => {
    if (activeId && [...select.options].some((option) => option.value === activeId)) select.value = activeId;
  });
  const inspectionActive = Boolean(data?.policy_settings_locked) || ["starting", "running", "stopping"].includes(data?.inspection_status);
  selects.forEach((select) => {
    select.disabled = modelSelectorLoading || inspectionActive;
    select.title = inspectionActive ? "Stop inspection before changing Model 2." : "";
  });
  const activeModel = modelSelectorModels.find((model) => model.id === activeId);
  const quality = data?.model_info?.quality || {};
  const readiness = quality.is_loaded === true ? "Loaded and ready." : quality.is_loaded === false ? "Not loaded." : "";
  const blocked = modelSelectorModels.filter((model) => !modelCanGrade(model));
  const blockedNote = blocked.length
    ? ` ${blocked.map((model) => `${model.display_name || model.id} is unavailable: ${model.incompatibility_reason || "not compatible with the grading workflow"}.`).join(" ")}`
    : "";
  const lockNote = inspectionActive ? " Stop inspection before changing models." : "";
  setModelSelectorStatus(`${activeModel?.display_name || data?.active_model2_name || "Active Model 2"} is selected. ${readiness}${lockNote}${blockedNote}`.trim());
}
async function loadModelSelector() {
  if (modelSelectorLoading || modelSelectorModels.length) return;
  let selectorStatus = null;
  modelSelectorLoading = true;
  elements.model2Selector.disabled = true;
  if (elements.liveModelSelector) elements.liveModelSelector.disabled = true;
  setModelSelectorStatus("Loading the requested Model 2 checkpoints.");
  try {
    const response = await fetch("/api/models", { cache: "no-store" });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
    const registryModels = Array.isArray(payload.models) ? payload.models : [];
    modelSelectorModels = MODEL2_SELECTOR_IDS
      .map((modelId) => registryModels.find((model) => model?.id === modelId))
      .filter(Boolean);
    if (!modelSelectorModels.length) throw new Error("None of the requested Model 2 checkpoints are registered.");
    const activeId = payload.active_model2_id || activeModel2Id();
    renderModelSelectorOptions(activeId);
    selectorStatus = { ...(latestStatus || {}), active_model2_id: activeId };
    syncModelSelector(selectorStatus);
  } catch (error) {
    modelSelectorModels = [];
    renderModelSelectorOptions();
    setModelSelectorStatus(error instanceof Error ? `Model list unavailable: ${error.message}` : "Model list unavailable.", true);
  } finally {
    modelSelectorLoading = false;
    if (modelSelectorModels.length) syncModelSelector(selectorStatus || latestStatus);
  }
}
async function selectModel2() {
  if (modelSelectorChanging) return;
  const selectedId = elements.model2Selector.value;
  const activeId = activeModel2Id();
  const selectedModel = modelSelectorModels.find((model) => model.id === selectedId);
  if (!selectedModel || !modelCanGrade(selectedModel) || selectedId === activeId) {
    syncModelSelector(latestStatus);
    return;
  }
  modelSelectorChanging = true;
  elements.model2Selector.disabled = true;
  setModelSelectorStatus(`Loading ${selectedModel.display_name || selectedId}.`);
  try {
    const response = await fetch("/api/models/select", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model_id: selectedId }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
    modelSelectorChanging = false;
    modelSelectorModels = modelSelectorModels.map((model) => ({ ...model, is_loaded: model.id === payload.active_model2_id }));
    renderModelSelectorOptions(payload.active_model2_id);
    render(payload);
    setModelSelectorStatus(`${payload.active_model2_name || selectedModel.display_name || selectedId} is now active. Loaded weights will be used for live inspection and media analysis.`);
  } catch (error) {
    modelSelectorChanging = false;
    syncModelSelector(latestStatus);
    setModelSelectorStatus(error instanceof Error ? `Model was not changed: ${error.message}` : "Model was not changed.", true);
  } finally {
    modelSelectorChanging = false;
  }
}

function renderModel(data) {
  const preview = data.runtime_mode === "part_preview";
  const intro = $("view-model").querySelector(".view-intro");
  intro.querySelector("h2").textContent = preview ? "Research part-model status" : "Local two-model status";
  intro.querySelector("p:last-child").textContent = preview
    ? "The preview model shows raw part evidence. Whole-fish tracking, counting, and final grading are disabled."
    : "Model 1 locates and tracks fish and can assign Rejected. Model 2 grades the remaining fish using head, body, and tail evidence.";
  elements.detectorModelName.closest(".model-card").querySelector(".eyebrow").textContent = preview ? "RESEARCH · PART MODEL" : "MODEL 1 · FISH DETECTION";
  const detector = data.model_info?.detector || {}; const segmenter = data.model_info?.quality || {}; const diagnostic = segmenter.diagnostics || {};
  elements.detectorModelName.textContent = detector.name || "Model 1 V3 — YOLO26s Fish Detector"; elements.detectorModelStatus.textContent = titleCase(detector.status); elements.detectorCheckpoint.textContent = detector.checkpoint || (detector.checkpoint_resolved ? "Resolved" : "Unresolved"); elements.detectorDevice.textContent = detector.device || "—"; elements.detectorThreshold.textContent = formatPercent(Number(detector.confidence_threshold) * 100);
  syncModelSelector(data);
  elements.segmenterModelName.textContent = segmenter.name || "Quality Model"; elements.segmenterModelStatus.textContent = titleCase(segmenter.status); elements.segmenterCheckpoint.textContent = segmenter.checkpoint_resolved ? "Resolved" : "Unresolved"; elements.segmenterDevice.textContent = segmenter.device || "—"; elements.segmenterInference.textContent = diagnostic.last_inference_ms == null ? "No measurement" : `${diagnostic.last_inference_ms} ms`;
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
    diagnosticsRow("Candidates awaiting confirmation", measured(diagnostics.fish_verification?.current_candidates)),
    diagnosticsRow("Suppressed transient detections", measured(diagnostics.fish_verification?.suppressed_transient_detections)),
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
    const text = document.createElement("span"); text.textContent = `Frame ${record.frame_number} · Fish #${record.track_id} · detector ${formatPercent(Number(record.confidence) * 100)} · Model 2 compatible: ${record.model2_compatible_part_evidence ? "yes" : "no"}`;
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
    const cameraSection = [...elements.settingsDrawer.querySelectorAll(".settings-section")]
      .find((candidate) => candidate.querySelector("h3")?.textContent?.trim() === "Camera");
    if (cameraSection) cameraSection.before(section); else elements.settingsDrawer.append(section);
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
  const support = data.supporting_features || data.grading_rules?.supporting_features;
  const modeControl = $("feature-fusion-mode"), profileControl = $("feature-measurement-profile");
  if (support && modeControl && profileControl) {
    modeControl.value = support.mode;
    profileControl.value = support.measurement_profile;
    const locked = Boolean(data.policy_settings_locked) || ["starting", "running", "stopping"].includes(data.inspection_status);
    modeControl.disabled = profileControl.disabled = locked;
    $("feature-mode-status").textContent = support.mode === "experimental"
      ? "Active: experimental, unvalidated scoring. Check per-fish applied weights and exclusions."
      : `Active: ${support.mode}. Validated feature families: ${Object.entries(support.calibration_approved || {}).filter(([, ok]) => ok).map(([name]) => name).join(", ") || "none"}.`;
  }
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
}

function render(data) {
  const renderStarted = performance.now(); latestStatus = data; defaultConfidence = Number(data.default_confidence_threshold ?? defaultConfidence); defaultQualityConfidence = Number(data.default_quality_confidence_threshold ?? defaultQualityConfidence);
  window.TambanAnalytics?.onStatus?.(data);
  const alertKey = JSON.stringify([data.model_status, data.segmenter_status, data.inspection_status, data.runtime_mode, data.message, data.segmenter_message, data.upload_analysis_available]);
  if (alertKey !== alertRenderKey) { renderAlert(data); alertRenderKey = alertKey; }
  const previewImageLoadFps = browserPreviewImageLoadFps();
  const cameraKey = JSON.stringify([data.inspection_status, data.camera_status, data.live_frame_status, data.model_status, data.segmenter_status, data.runtime_mode, data.model_info?.quality?.status, data.model_info?.detector?.device, data.fps, data.frame_size, data.message, data.raw_preview_available, data.upload_analysis_available, Boolean(selectedUpload), uploadInFlight, streamReady, streamAttached, previewImageLoadFps == null ? null : previewImageLoadFps.toFixed(1), controlRequestInFlight]);
  if (cameraKey !== cameraRenderKey) { renderCamera(data); cameraRenderKey = cameraKey; }
  if (selectedView === "live") {
    renderLatest(data); renderKpis(data); renderFeatureCounters(data); renderResultsDashboard([...(data.active_tracks || []).filter((track) => track.finalized_state !== "counted"), ...(data.recent_history || [])], {metadata: {source_name: "Live inspection session", model_info: data.model_info, session_id: data.durable_session?.session_id}});
    globalThis.TambanViewerFeatures?.update("live", data.active_tracks || [], {cracks: data.display_settings?.damage_overlays === true,
      measurements: data.display_settings?.fish_measurements === true, brightness: data.display_settings?.fish_brightness === true,
      texture: data.display_settings?.fish_texture === true});
    Object.entries(overlayControls).forEach(([name, controls]) => controls.forEach((control) => { if (control) control.checked = Boolean(data.display_settings?.[name]); }));
    if (elements.liveDisplayMasks) elements.liveDisplayMasks.checked = data.display_settings?.fish_masks === true;
    if (elements.liveDisplayBoxes) elements.liveDisplayBoxes.checked = data.display_settings?.fish_masks !== true;
    if ($("advanced-diagnostics").open) renderRuntimeDiagnostics(data);
  }
  if (selectedView === "model") renderModel(data);
  if (activePanel === elements.settingsDrawer) syncSettings(data);
  if (activePanel === elements.cameraCalibrationDrawer && performance.now() - exposureLastRefresh > 2000) void refreshCameraExposure();
  if (data.runtime_diagnostics?.enabled) fetch("/api/debug/frontend-metrics", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ render_ms: performance.now() - renderStarted }) }).catch(() => {});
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
  if (selectedView === "history" && historyLoadedRevision !== dataRevision) loadHistory();
  else if (selectedView === "review" && reviewLoadedRevision !== dataRevision) loadReviewQueue();
}

function renderBackendUnavailable() {
  elements.alert.classList.remove("hidden"); elements.alertTitle.textContent = "Connection lost"; elements.alertCopy.textContent = "Cannot reach the local backend. Displayed results may be out of date."; elements.alertDetails.textContent = "Check that the local server is running. The dashboard will reconnect automatically.";
  setCompactStatus($("connection-pill"), "Server", "Offline", "error");
  setCompactStatus(elements.cameraPill, "Camera", "Unknown", "neutral");
  setCompactStatus(elements.modelPill, "Models", "Unknown", "neutral");
  elements.liveBadge.textContent = "CONNECTION LOST";
  elements.liveBadge.className = "live-badge error";
  elements.feedFps.textContent = "Camera: — FPS · AI: — FPS";
  elements.inspectionState.textContent = "Inspection status unavailable";
  elements.webcam.disabled = true;
  detachStream();
  elements.placeholder.classList.remove("hidden");
  elements.placeholderTitle.textContent = "Waiting for the local server";
  elements.placeholderCopy.textContent = "The feed will reconnect when the backend is available.";
  [elements.start, elements.emptyStart, elements.reset, elements.analyze].forEach((button) => { button.disabled = true; });
}
async function getStatus() {
  // A slow response must never overtake the next poll and redraw stale UI.
  if (!lanReady || (lanEnabled && !lanCsrf) || document.hidden || statusRequestInFlight || controlRequestInFlight) return;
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
      const key = analyticsVersion(data);
      if (key === analyticsSnapshotKey) {
        data.analytics = analyticsSnapshot;
        data.feature_counters = analyticsSnapshot?.feature_counts || {};
      }
      render(data);
      if (key !== analyticsSnapshotKey) refreshAnalytics(key);
    }
  } catch (error) {
    if (!document.hidden && revision === controlRevision && !controlRequestInFlight) { cameraRenderKey = null; alertRenderKey = null; renderBackendUnavailable(); }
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
    render({ ...latestStatus, analytics: data, feature_counters: data.feature_counts || {} });
  } catch (_) {
    // Retry on the next status poll without replacing current live data.
  } finally {
    clearTimeout(timeout);
    if (analyticsController === controller) analyticsController = null;
    analyticsRequestInFlight = false;
  }
}
async function postControl(path) {
  if (modelSelectorChanging) {
    const feedback = $("control-feedback");
    feedback.textContent = "Wait for the selected Model 2 checkpoint to finish loading.";
    feedback.classList.remove("hidden");
    feedback.classList.remove("error");
    return;
  }
  if (controlRequestInFlight) return;
  statusController?.abort();
  controlRequestInFlight = true;
  controlRevision += 1;
  const feedback = $("control-feedback");
  const activity = path.endsWith("/start") ? "Starting inspection…" : path.endsWith("/stop") ? "Stopping inspection…" : "Resetting session…";
  feedback.textContent = activity;
  feedback.classList.remove("hidden");
  feedback.classList.remove("error");
  elements.inspectionState.setAttribute("aria-busy", "true");
  [elements.start, elements.emptyStart, elements.reset].forEach((button) => { button.disabled = true; });
  try {
    const response = await fetch(path, { method: "POST" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
    controlRequestInFlight = false;
    render(data);
    feedback.textContent = data.inspection_status === "errored" ? (data.message || "Inspection needs attention.") : path.endsWith("/reset") ? "New session ready. Previous records remain in local history." : path.endsWith("/stop") ? "" : "Inspection requested. Waiting for the camera.";
    feedback.classList.toggle("hidden", !feedback.textContent);
    feedback.classList.toggle("error", data.inspection_status === "errored");
  } catch (error) {
    feedback.textContent = error instanceof Error ? error.message : "Inspection request failed.";
    feedback.classList.remove("hidden");
    feedback.classList.add("error");
    controlRequestInFlight = false;
    await getStatus();
  } finally {
    controlRequestInFlight = false;
    elements.inspectionState.removeAttribute("aria-busy");
  }
}
async function postSettings(payload) {
  try { const response = await fetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }); const data = await response.json(); if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`); render(data); }
  catch (error) { elements.alert.classList.remove("hidden"); elements.alertTitle.textContent = "Settings not applied"; elements.alertCopy.textContent = "The active configuration could not be updated."; elements.alertDetails.textContent = error instanceof Error ? error.message : "Unknown settings error."; }
}

$("feature-fusion-mode")?.addEventListener("change", (event) => postSettings({feature_fusion_mode: event.target.value}));
$("feature-measurement-profile")?.addEventListener("change", (event) => postSettings({feature_measurement_profile: event.target.value}));

function showView(view) {
  if (window.TambanAnnotation?.canNavigate(view) === false) return;
  if (window.TambanCapture?.canNavigate(view) === false) return;
  if (!viewMeta[view]) return;
  if (selectedView !== view) {
    historyController?.abort(); reviewController?.abort();
    historyRequestVersion++; reviewRequestVersion++; historyRequestKey = null; reviewRequestKey = null;
  }
  selectedView = view;
  elements.shell.dataset.view = view;
  Object.keys(viewMeta).forEach((name) => $("view-" + name).classList.toggle("hidden", name !== view));
  const [title, subtitle] = viewMeta[view]; elements.pageTitle.textContent = title; elements.pageSubtitle.textContent = subtitle;
  document.querySelectorAll(".nav-item[data-view]").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === view);
    if (button.dataset.view === view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  if (view === "history") { loadHistorySessions(); loadHistory(true); }
  if (view === "review") loadReviewQueue(true);
  if (view === "model") void loadModelSelector();
  window.TambanSessions?.onView(view);
  window.TambanCapture?.onView(view);
  window.TambanAnnotation?.onView(view);
  if (latestStatus) render(latestStatus);
  window.scrollTo({ top: 0, behavior: motionPreference() });
}
function motionPreference() { return window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"; }
function updateScrim() {
  const uploadOpen = !elements.uploadWorkspace.classList.contains("hidden");
  const anyOpen = elements.settingsDrawer.classList.contains("open") || elements.cameraCalibrationDrawer.classList.contains("open") || !elements.exportModal.classList.contains("hidden") || uploadOpen;
  elements.scrim.classList.toggle("hidden", !anyOpen);
  elements.shell.inert = anyOpen && !uploadOpen;
  document.body.classList.toggle("panel-open", anyOpen);
  document.documentElement.classList.toggle("panel-open", anyOpen);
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
    // Completed files and evidence stay cached until Replace or Remove.
    if (resultsSource === "upload") { resultsSource = "live"; resultsFilter = "All"; recentHistoryKey = null; renderResultsDashboard(null, {renderOnly: true}); }
    if (document.fullscreenElement && panel.contains(document.fullscreenElement)) void document.exitFullscreen();
    elements.uploadMediaStage.classList.remove("viewer-fullscreen-fallback");
    document.body.classList.remove("viewer-fullscreen-open");
    elements.uploadMode.setAttribute("aria-expanded", "false");
    elements.uploadMode.textContent = "Analyze Media";
  }
  panelTrigger?.focus();
}
function openSettings() { if (latestStatus) syncSettings(latestStatus); openPanel(elements.settingsDrawer); }
function closeSettings() { closePanel(elements.settingsDrawer); }
function openExport() { syncExportRangeControls(); if (!exportSessionsLoading) void loadExportSessions(); openPanel(elements.exportModal); }
function closeExport() { closePanel(elements.exportModal); }
async function openCameraCalibration() {
  if (document.fullscreenElement) await document.exitFullscreen();
  document.querySelector(".viewer-fullscreen-fallback")?.classList.remove("viewer-fullscreen-fallback");
  syncViewerFullscreen();
  openPanel(elements.cameraCalibrationDrawer); loadCameraCalibration();
}
function closeCameraCalibration() { closePanel(elements.cameraCalibrationDrawer); }
document.addEventListener("keydown", (event) => {
  const fullscreen = document.fullscreenElement || document.querySelector(".viewer-fullscreen-fallback, .ax-chart-fullscreen-fallback");
  const focusPanel = fullscreen || activePanel;
  if (!focusPanel) return;
  if (event.key === "Escape") {
    // Exit the viewer before closing its media analysis dialog.
    if (fullscreen) return;
    event.preventDefault(); closePanel(activePanel); return;
  }
  if (event.key !== "Tab") return;
  const focusable = [...focusPanel.querySelectorAll('button, input, select, summary, a[href], [tabindex="0"]')]
    .filter((control) => !control.disabled && control.getClientRects().length && !control.closest("[inert]"));
  const first = focusable[0], last = focusable.at(-1);
  if (!first) { event.preventDefault(); focusPanel.focus(); }
  else if (event.shiftKey && (document.activeElement === first || !focusPanel.contains(document.activeElement))) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && (document.activeElement === last || !focusPanel.contains(document.activeElement))) { event.preventDefault(); first.focus(); }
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
  const available = Boolean(status?.available && exposure.available !== false);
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
  exposureLastRefresh = performance.now();
  renderCameraExposure(status);
  const camera = status?.camera || {};
  const available = Boolean(status?.available);
  const locked = Boolean(status?.locked);
  const calibration = Boolean(status?.calibration_mode);
  const configuredIndex = finiteNumber(status?.configured_camera_index);
  const cameraName = camera.device_name || "Camera unavailable";
  elements.cameraDeviceName.textContent = configuredIndex == null ? cameraName : `Camera #${configuredIndex} — ${cameraName}`;
  elements.cameraConnection.textContent = available ? "Connected to the shared inspection capture" : (status?.capabilities?.reason || "Start inspection to connect");
  elements.cameraLockBadge.textContent = locked ? "LOCKED" : "UNLOCKED"; elements.cameraLockBadge.classList.toggle("locked", locked);
  elements.cameraCaptureResolution.textContent = Array.isArray(camera.capture_resolution) ? `${camera.capture_resolution[0]} x ${camera.capture_resolution[1]}` : "-";
  elements.cameraProcessingResolution.textContent = Array.isArray(latestStatus?.frame_size) ? `${latestStatus.frame_size[0]} x ${latestStatus.frame_size[1]}` : "-";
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
    : [status?.configured_camera_note || "Camera is not running", attemptSummary ? `Open attempts: ${attemptSummary}.` : ""].filter(Boolean).join(" ");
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
  const devices = Array.isArray(data?.devices) ? data.devices : [];
  const configured = finiteNumber(data?.configured_camera_index);
  const targets = [elements.cameraDeviceSelect, elements.liveCameraSelect].filter(Boolean);
  const usable = devices.filter((device) => device?.active || device?.available).length;
  targets.forEach((select) => {
    select.replaceChildren();
    if (!devices.length) {
      const option = document.createElement("option"); option.value = ""; option.textContent = "No camera indexes responded"; select.append(option);
      select.disabled = true; return;
    }
    devices.forEach((device) => {
      const index = finiteNumber(device?.index);
      if (index == null) return;
      const option = document.createElement("option"); option.value = String(index);
      const state = device?.active ? "active" : device?.available ? "available" : "unavailable";
      option.textContent = `Camera #${index} (${state})`;
      option.disabled = !device?.active && device?.available === false;
      select.append(option);
    });
    select.disabled = false;
    if (configured != null) {
      if (![...select.options].some((option) => option.value === String(configured))) {
        const option = document.createElement("option"); option.value = String(configured); option.textContent = `Camera #${configured} (active)`; select.prepend(option);
      }
      select.value = String(configured);
    }
  });
  elements.cameraDeviceNote.textContent = devices.length ? `${usable} of ${devices.length} indexes responded` : "No cameras found";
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
    elements.cameraDeviceNote.textContent = message;
    if (elements.liveCameraSelect) {
      elements.liveCameraSelect.replaceChildren(new Option("Camera switching unavailable — restart the dashboard", ""));
      elements.liveCameraSelect.disabled = true;
    }
  }
}

async function selectCameraDevice(index) {
  const previous = finiteNumber(cameraCalibrationStatus?.configured_camera_index);
  const result = await cameraRequest("/api/camera/select", { device_index: index });
  if (!result) { if (previous != null) [elements.cameraDeviceSelect, elements.liveCameraSelect].filter(Boolean).forEach((select) => { select.value = String(previous); }); return; }
  if (!result.changed) setCameraCalibrationMessage(`Camera #${index} is already active.`, false);
  else if (result.restarted) setCameraCalibrationMessage(`Switched to camera #${index}. Inspection restarted.`, false);
  else setCameraCalibrationMessage(`Selected camera #${index}. Start inspection to connect it.`, false);
  await loadCameraDevices();
}
async function cameraRequest(path, payload = undefined, successMessage = null) {
  try {
    const options = payload === undefined ? { method: "POST" } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) };
    const response = await fetch(path, options); const data = await response.json(); if (!response.ok) throw new Error(data.detail || "Camera request was not accepted.");
    renderCameraCalibration(data.camera || data); setCameraCalibrationMessage(data.success === false ? "The camera returned a different value; review the readback." : successMessage || (data.policy_session_id ? "Camera setting applied. Active evidence was reset and a new policy session started." : "Camera setting applied."), data.success === false); return data;
  } catch (error) { setCameraCalibrationMessage(error instanceof Error ? error.message : "Camera request failed.", true); await loadCameraCalibration(); return null; }
}
function postCameraSettings(values) { return cameraRequest("/api/camera/settings", values); }


function ensureHistoryVerdictFilter() {
  const filters = elements.historyFilter?.parentElement; if (!filters) return;
  if (!$("history-verdict-status")) {
    const label = document.createElement("label"); label.textContent = "Verdict status"; const select = document.createElement("select"); select.id = "history-verdict-status";
    [["", "All verdicts"], ["NEEDS_REVIEW", "Needs review"]].forEach(([value, text]) => { const option = document.createElement("option"); option.value = value; option.textContent = text; select.append(option); });
    label.append(select); filters.insertBefore(label, elements.historyFilter);
  }
  elements.historyVerdict = $("history-verdict-status");
  const header = elements.historyBody?.closest("table")?.querySelector("thead tr");
  if (header && !header.dataset.verdictColumns) {
    header.dataset.verdictColumns = "true"; header.replaceChildren(); ["Fish ID", "Timestamp", "Original AI verdict", "Weighted support", "Model 1 detection", "Model 2 best evidence", "Coverage", "Verdict status", "Reason", "Manual final", "Processing"].forEach((name) => { const cell = document.createElement("th"); cell.scope = "col"; cell.textContent = name; header.append(cell); });
  }
}
function renderHistoryRows(rows) {
  const key = JSON.stringify(rows); if (historyRowsKey === key) return; historyRowsKey = key;
  elements.historyBody.replaceChildren();
  rows.forEach((event) => {
    const evidence = model2BestEvidence(event); const reason = verdictReason(event); const row = document.createElement("tr"); const fish = fishHistoryCell(event);
    row.append(fish, historyCell(formatTime(event.timestamp)), historyCell(aiFinalGrade(event), "grade-cell"), historyCell(scoreText(weightedFinalSupport(event))), historyCell(scoreText(model1Confidence(event))), historyCell(`${evidence.grade || "-"} ${scoreText(evidence.score)}`, "status-note"), historyCell(coverageText(event)), historyCell(readableVerdictStatus(verdictStatus(event)), needsReview(event) ? "review-status" : "status-note"), historyCell(reason.text || reason.label || "-", "status-note"), historyCell(manualGrade(event) || "-", manualGrade(event) ? "manual-grade" : "status-note"), historyCell(formatMs(event.processing_time_ms)));
    elements.historyBody.append(row);
  });
  labelHistoryRows(elements.historyBody);
}
function reviewFilterMatches(event) {
  const search = elements.historySearch?.value.trim().replace(/fish|#/gi, "").trim(); if (search && !String(event.track_id ?? "").includes(search)) return false;
  const grade = elements.historyGrade?.value; if (grade && aiFinalGrade(event).toLowerCase() !== grade.toLowerCase()) return false;
  const feature = elements.historyFeature?.value; if (feature && !observedRegions(event).some((region) => region.toLowerCase() === feature.toLowerCase())) return false;
  const minimum = finiteNumber(elements.historyConfidence?.value); return minimum == null || (asFraction(weightedFinalSupport(event)) || 0) * 100 >= minimum;
}
function setHistoryPageState(state, total, itemCount) {
  state.totalPages = Math.max(1, Math.ceil(total / 25)); state.page = Math.min(Math.max(1, state.page), state.totalPages); elements.historyPage.textContent = `Page ${state.page} of ${state.totalPages}`; elements.historyPrev.disabled = state.page <= 1; elements.historyNext.disabled = state.page >= state.totalPages; return itemCount;
}
async function loadHistorySessions() {
  try {
    const response = await fetch("/api/sessions?limit=1000"); const data = await response.json(); if (!response.ok) throw new Error(data.detail || "Sessions unavailable");
    const selected = elements.historySession.value; elements.historySession.replaceChildren();
    const current = document.createElement("option"); current.value = ""; current.textContent = "Latest run"; elements.historySession.append(current);
    (data.items || []).forEach((session) => { const option = document.createElement("option"); option.value = session.session_id; option.textContent = `${session.started_at || "Unknown date"} · ${session.session_id}`; elements.historySession.append(option); });
    elements.historySession.value = selected;
  } catch (error) { elements.historyEmpty.textContent = error instanceof Error ? error.message : "Sessions unavailable."; }
}
function exportSessionLabel(session, currentSessionId) {
  const started = typeof session?.started_at === "string" && session.started_at ? session.started_at : "Unknown start";
  const state = session?.session_id === currentSessionId ? "current" : session?.ended_at ? "completed" : "open";
  return `${started} · ${state} · ${session.session_id}`;
}
async function loadExportSessions() {
  const version = ++exportSessionsRequestVersion;
  const selected = elements.exportSession.value;
  exportSessionsLoading = true; exportSessionsError = "";
  elements.exportSession.disabled = true;
  elements.exportSession.replaceChildren(Object.assign(document.createElement("option"), { value: "", textContent: "Loading inspection runs…" }));
  elements.exportSessionStatus.textContent = "Loading durable inspection runs…";
  updateExportSelection({ preserveFeedback: exportInFlight });
  try {
    const response = await fetch("/api/sessions?limit=1000"); const data = await response.json(); if (!response.ok) throw new Error(data.detail || "Inspection runs unavailable");
    if (version !== exportSessionsRequestVersion) return;
    const sessions = Array.isArray(data.items) ? data.items.filter((session) => session && typeof session.session_id === "string" && session.session_id) : [];
    elements.exportSession.replaceChildren();
    if (!sessions.length) {
      elements.exportSession.append(Object.assign(document.createElement("option"), { value: "", textContent: "No durable inspection runs available" }));
      elements.exportSession.disabled = true;
      exportSessionsError = "No durable inspection runs are available yet.";
      elements.exportSessionStatus.textContent = exportSessionsError;
      return;
    }
    sessions.forEach((session) => elements.exportSession.append(Object.assign(document.createElement("option"), {
      value: session.session_id, textContent: exportSessionLabel(session, data.current_session_id),
    })));
    const current = typeof data.current_session_id === "string" ? data.current_session_id : "";
    elements.exportSession.value = sessions.some((session) => session.session_id === selected) ? selected
      : sessions.some((session) => session.session_id === current) ? current : sessions[0].session_id;
    elements.exportSession.disabled = false;
    elements.exportSessionStatus.textContent = "Choose a durable inspection run to export its records and recorded configuration.";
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
async function loadHistory(resetPage = false) {
  ensureHistoryVerdictFilter(); if (resetPage) historyState.page = 1;
  if (document.hidden || selectedView !== "history") return;
  const dataRevision = analyticsVersion(latestStatus);
  const requestKey = JSON.stringify([historyState.page, elements.historySession.value, elements.historySearch.value, elements.historyGrade.value, elements.historyFeature.value, elements.historyConfidence.value, elements.historyVerdict?.value, dataRevision]);
  if (historyRequestKey === requestKey) return;
  historyController?.abort();
  const controller = new AbortController(); historyController = controller;
  historyRequestKey = requestKey;
  const version = ++historyRequestVersion;
  elements.historyEmpty.textContent = "No inspection records match these filters.";
  try {
    if (elements.historyVerdict?.value === "NEEDS_REVIEW") {
      const reviewQuery = new URLSearchParams({ include_reviewed: "true" }); if (elements.historySession.value) reviewQuery.set("session_id", elements.historySession.value);
      const response = await fetch(`/api/reviews?${reviewQuery}`, { signal: controller.signal }); const data = await response.json(); if (version !== historyRequestVersion || selectedView !== "history") return; if (!response.ok) throw new Error(data.detail || "Review filter unavailable");
      const filtered = (data.items || []).filter(reviewFilterMatches); const total = filtered.length; setHistoryPageState(historyState, total, total); const pageItems = filtered.slice((historyState.page - 1) * 25, historyState.page * 25);
      elements.historyEmpty.classList.toggle("hidden", pageItems.length > 0); elements.historyWrap.classList.toggle("hidden", pageItems.length === 0); renderHistoryRows(pageItems); historyLoadedRevision = dataRevision; return;
    }
    const query = new URLSearchParams({ page: String(historyState.page), page_size: "25" }); if (elements.historySession.value) query.set("session_id", elements.historySession.value); if (elements.historySearch.value.trim()) query.set("search", elements.historySearch.value.trim()); if (elements.historyGrade.value) query.set("grade", elements.historyGrade.value); if (elements.historyFeature.value) query.set("feature", elements.historyFeature.value); if (elements.historyConfidence.value) query.set("min_confidence", elements.historyConfidence.value);
    const response = await fetch(`/api/history?${query}`, { signal: controller.signal }); const data = await response.json(); if (version !== historyRequestVersion || selectedView !== "history") return; if (!response.ok) throw new Error(data.detail || "History unavailable"); historyState.totalPages = data.total_pages || 1; historyState.page = data.page || 1; elements.historyPage.textContent = `Page ${historyState.page} of ${historyState.totalPages}`; elements.historyPrev.disabled = historyState.page <= 1; elements.historyNext.disabled = historyState.page >= historyState.totalPages;
    const rows = data.items || []; elements.historyEmpty.classList.toggle("hidden", rows.length > 0); elements.historyWrap.classList.toggle("hidden", rows.length === 0); renderHistoryRows(rows); historyLoadedRevision = dataRevision;
  } catch (error) { if (error.name !== "AbortError" && version === historyRequestVersion) { elements.historyEmpty.textContent = error instanceof Error ? error.message : "History unavailable."; elements.historyEmpty.classList.remove("hidden"); elements.historyWrap.classList.add("hidden"); } }
  finally { if (version === historyRequestVersion) { historyRequestKey = null; historyController = null; } }
}
function renderReviewRows(rows) {
  const key = JSON.stringify(rows); if (reviewRowsKey === key) return; reviewRowsKey = key;
  elements.reviewBody.replaceChildren();
  rows.forEach((event) => {
    const reason = verdictReason(event); const row = document.createElement("tr"); const fish = fishHistoryCell(event);
    const action = document.createElement("button"); action.type = "button"; action.className = "button quiet review-action"; action.textContent = "Review"; action.addEventListener("click", () => openHistoryAnalysis(event)); const actionCell = document.createElement("td"); actionCell.append(action);
    row.append(fish, historyCell(formatTime(event.timestamp)), historyCell(aiFinalGrade(event), "grade-cell"), historyCell(scoreText(weightedFinalSupport(event))), historyCell(coverageText(event)), historyCell(reason.text || reason.label || "-", "status-note"), historyCell(manualGrade(event) || "-", manualGrade(event) ? "manual-grade" : "status-note"), actionCell); elements.reviewBody.append(row);
  });
  labelHistoryRows(elements.reviewBody);
}
async function loadReviewQueue(resetPage = false) {
  if (!elements.reviewBody) return; if (resetPage) reviewState.page = 1;
  if (document.hidden || selectedView !== "review") return;
  const dataRevision = analyticsVersion(latestStatus);
  const requestKey = JSON.stringify([reviewState.page, dataRevision]);
  if (reviewRequestKey === requestKey) return;
  reviewController?.abort();
  const controller = new AbortController(); reviewController = controller;
  reviewRequestKey = requestKey;
  const version = ++reviewRequestVersion;
  elements.reviewEmpty.textContent = "No fish currently need review.";
  try {
    const response = await fetch("/api/reviews", { signal: controller.signal }); const data = await response.json(); if (version !== reviewRequestVersion || selectedView !== "review") return; if (!response.ok) throw new Error(data.detail || "Review queue unavailable"); const allItems = Array.isArray(data.items) ? data.items : []; const total = finiteNumber(data.total) ?? allItems.length;
    reviewState.totalPages = Math.max(1, Math.ceil(total / 25)); reviewState.page = Math.min(Math.max(1, reviewState.page), reviewState.totalPages); elements.reviewPage.textContent = `Page ${reviewState.page} of ${reviewState.totalPages}`; elements.reviewPrev.disabled = reviewState.page <= 1; elements.reviewNext.disabled = reviewState.page >= reviewState.totalPages;
    const rows = allItems.slice((reviewState.page - 1) * 25, reviewState.page * 25); elements.reviewEmpty.classList.toggle("hidden", rows.length > 0); elements.reviewWrap.classList.toggle("hidden", rows.length === 0); renderReviewRows(rows); reviewLoadedRevision = dataRevision;
  } catch (error) { if (error.name !== "AbortError" && version === reviewRequestVersion) { elements.reviewEmpty.textContent = error instanceof Error ? error.message : "Review queue unavailable."; elements.reviewEmpty.classList.remove("hidden"); elements.reviewWrap.classList.add("hidden"); } }
  finally { if (version === reviewRequestVersion) { reviewRequestKey = null; reviewController = null; } }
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
  const base = gradeColors[grade] || gradeColors.Ungraded;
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
  const seen = new Set();
  const identityMap = data.source?.fish_id_mapping;
  const mappingComplete = identityMap && typeof identityMap === "object" && !Array.isArray(identityMap)
    && (Array.isArray(data.fish) ? data.fish : []).every(fish => String(identityMap[fish.source_parent_id ?? fish.id]) === String(fish.id))
    && new Set(Object.values(identityMap).map(String)).size === Object.keys(identityMap).length;
  const validBox = box => Array.isArray(box) && box.length === 4 && box.every(value => typeof value === "number" && Number.isFinite(value)) && box[0] >= 0 && box[1] >= 0 && box[2] > box[0] && box[3] > box[1] && box[2] <= source.width && box[3] <= source.height;
  return (Array.isArray(data.fish) ? data.fish : []).slice(0, 64).flatMap((fish, index) => {
    const id = fish?.id;
    if (!Number.isInteger(id) || seen.has(id) || !validBox(fish.bbox)) return [];
    seen.add(id);
    const segmentation = fish.segmentation || fish.analysis?.segmentation || {};
    const overlay = segmentationOverlayEvidence({id, analysis: {segmentation}}, source.frameId, source.width, source.height);
    if (segmentation.preview_usable === false) overlay.contours = [];
    const sourceParentId = fish.source_parent_id ?? fish.analysis?.quality_inference?.association?.source_parent_id ?? id;
    const sourceNamespace = fish.source_parent_id != null || fish.analysis?.quality_inference?.association?.source_parent_id != null || segmentation.source_detection_id != null;
    const sourceIdentityVerified = fish.source_parent_id != null || fish.analysis?.quality_inference?.association?.source_parent_id != null
      || segmentation.source_detection_id == null || String(segmentation.source_detection_id) === String(id);
    const ownsPart = part => !sourceIdentityVerified ? false : sourceNamespace ? part.source_parent_id != null
      ? String(part.source_parent_id) === String(sourceParentId)
      : part.parent_id_space === "display" ? String(part.parent_track_id) === String(id)
      : part.parent_track_id != null && String(part.parent_track_id) === String(sourceParentId)
      : part.parent_track_id == null || String(part.parent_track_id) === String(id);
    const parts = overlay.frame_matches && Array.isArray(fish.parts) ? fish.parts.filter(part => validBox(part?.bbox)
      && (!part.coordinate_space || part.coordinate_space === "original_frame")
      && ownsPart(part)
      && (!part.association?.status || part.association.status === "ASSIGNED")
      && (!part.association_status || part.association_status === "ASSIGNED")) : [];
    const review = segmentation.ownership_status !== "checks_passed_unvalidated" || segmentation.engineering_checks_passed !== true;
    const reasons = Array.isArray(segmentation.reasons) ? segmentation.reasons.filter(value => typeof value === "string" && value).join("; ") : "";
    const recorded = typeof resultDatasets !== "undefined" && typeof uploadMaskPreview !== "undefined"
      && uploadMaskPreview.data === data && uploadMaskPreview.file === selectedUpload
      ? resultDatasets.upload?.rows?.find(row => String(row.track_id ?? row.id ?? row.fish_id) === String(id)) : null;
    const graded = recorded || fish, gradeAnalysis = graded.analysis || graded.quality_analysis || {}, fusion = gradeAnalysis.feature_fusion;
    const lock = gradeAnalysis.grade_lock;
    const gradeValue = lock?.locked === true && ["Class A", "Class B", "Class C", "Rejected"].includes(lock.grade) ? lock.grade
      : fusion?.schema_version === "feature_fusion_v1" ? fusion.final_grade
      : [graded.ai_final_grade, gradeAnalysis.ai_final_grade, graded.final_grade, gradeAnalysis.final_grade, graded.quality, gradeAnalysis.quality, graded.final_class, graded.grade].find(value => value != null && value !== "");
    const humanGrade = globalThis.TambanLearning?.verified(graded);
    const grade = ["Class A", "Class B", "Class C", "Rejected", "Ungraded"].includes(gradeValue) ? gradeValue : "Ungraded";
    const colors = typeof gradeColors !== "undefined" ? gradeColors : {"Class A": "#087664", "Class B": "#175cba", "Class C": "#b54d0a", "Rejected": "#b52e40", "Ungraded": "#546c7a"};
    return [{id, sourceParentId, sourceIdNamespace: sourceNamespace,
      associationIdMap: mappingComplete ? identityMap : null,
      sourceIdentityVerified,
      bbox: fish.bbox, parts, analysis: {...recorded?.analysis, ...fish.analysis}, segmentation, contours: overlay.contours, conflictContours: overlay.conflict_contours || [],
      learning: graded.learning, humanVerified: Boolean(humanGrade), grade, gradeColor: colors[grade], review, reason: reasons || overlay.reason, color: maskPreviewColor(id, grade), frameMatches: overlay.frame_matches}];
  });
}
function inspectionFishEvidenceEntry(fish, frameMatches = true) {
  const analysis = fish?.analysis || fish?.quality_analysis || {}, id = fishZoomId(fish);
  const segmentation = fish?.segmentation || analysis.segmentation || {};
  const sourceParentId = fish.source_parent_id ?? analysis.quality_inference?.association?.source_parent_id ?? id;
  return {id, bbox: fish.bbox, analysis, segmentation, frameMatches, sourceParentId,
    sourceIdNamespace: fish.source_parent_id != null || analysis.quality_inference?.association?.source_parent_id != null || segmentation.source_detection_id != null,
    sourceIdentityVerified: fish.source_parent_id != null || analysis.quality_inference?.association?.source_parent_id != null || segmentation.source_detection_id == null || String(segmentation.source_detection_id) === String(id)};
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
  const whole = entry.analysis?.whole_fish_feature_measurements;
  if (whole) {
    const size = whole.features?.size || {}, geometry = entry.analysis?.whole_fish_geometry_overlay;
    const unavailable = reason => ({status:'Unavailable', lines:[], values:size.raw_measurements||{}, geometry:geometry||{}, reason});
    const availability=globalThis.TambanViewerFeatures?.measurementAvailability({id:entry.id,analysis:entry.analysis});
    if(availability&&!availability.available){const result=unavailable(availability.message);
      if(globalThis.TambanViewerFeatures?.sizeIssues(size.raw_measurements,size.measurement_method,geometry).length)result.values={};
      return result;}
    if (!geometry || !globalThis.TambanViewerFeatures?.evidence(geometry,entry,source)) return unavailable(String(size.measurement_reason||'Source-matched whole-fish endpoints unavailable').replaceAll('_',' '));
    const supported = points => Array.isArray(points)&&points.length>=2&&points.length<=4096&&points.every(p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)&&p[0]>=0&&p[1]>=0&&p[0]<source.width&&p[1]<source.height);
    if (!size.measurement_reliable || !supported(geometry.centerline) || !supported(geometry.width_axis)) return unavailable(String(size.measurement_reason||'Whole-fish anatomical dimensions unavailable').replaceAll('_',' '));
    return {status:'Estimated', reason:'Complete native silhouette: endpoint-to-endpoint centerline and maximum perpendicular width.',
      geometry, values:size.raw_measurements, lines:[
        {key:'length',points:geometry.centerline,value:geometry.length_px,label:'Whole fish length',status:'Estimated'},
        {key:'maximum',points:geometry.width_axis,value:geometry.width_px,label:'Maximum fish width',status:'Estimated'}]};
  }
  const body = entry.analysis?.body_geometry_overlay;
  const bodySize = entry.analysis?.body_feature_measurements?.features?.size;
  if (body && globalThis.TambanViewerFeatures?.evidence(body, entry, source)) {
    const raw = entry.analysis?.body_feature_measurements?.features?.size || {};
    const supported = p => Array.isArray(p)&&p.length>=2&&p.length<=4096&&p.every(v=>Array.isArray(v)&&v.length===2&&v.every(Number.isFinite)&&v[0]>=0&&v[1]>=0&&v[0]<source.width&&v[1]<source.height);
    if (raw.measurement_reliable === true && supported(body.centerline) && supported(body.width_axis) && [body.length_px, body.width_px].every(v => Number.isFinite(v) && v > 0)) {
      return {status: "Estimated", reason: "Smooth anatomical axis and perpendicular native Body boundaries; assigned Body observation window, not complete fish length.",
        geometry: body, values: {...raw.raw_measurements, fish_length_px: body.length_px, max_body_width_px: body.width_px, relative_width_ratio: body.width_to_length_ratio},
        lines: [{key:"length", points:body.centerline, value:body.length_px, label:"Body window length", status:"Estimated"},
          {key:"maximum", points:body.width_axis, value:body.width_px, label:"Body width", status:"Estimated"}]};
    }
  }
  if (String(bodySize?.measurement_method || '').startsWith('owned_body_')) return {status:"Unavailable", lines:[], values:bodySize.raw_measurements||{}, geometry:body||{}, reason:bodySize.measurement_reliable ? "Source-matched Body measurement endpoints were not recorded." : String(bodySize.measurement_reason||"Body profile cannot be resolved").replaceAll('_',' ')};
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
function crackOverlayEvidence(entry, source) {
  const whole = entry.analysis?.whole_fish_feature_measurements;
  const damage = whole ? entry.analysis?.whole_fish_surface_damage || {} : entry.analysis?.body_surface_damage || entry.analysis?.surface_damage || {};
  const unavailable = reason => ({candidates: [], calculated: false, reason, damage});
  if(whole&&!entry.analysis?.whole_fish_surface_damage) return unavailable(String(whole.features?.crack?.measurement_reason||'Whole-fish surface evidence is unavailable').replaceAll('_',' '));
  const bodyCrack=entry.analysis?.body_feature_measurements?.features?.crack;
  if(!whole&&bodyCrack&&!entry.analysis?.body_surface_damage) return unavailable(String(bodyCrack.measurement_reason||'Body-owned surface evidence is unavailable').replaceAll('_',' '));
  const scope = inspectionEvidenceScope(damage, entry, source);
  if (scope) return unavailable(scope);
  if (damage.status === "not_detected" && damage.feature_pixels_reliable === true && damage.coordinate_space === "original_frame")
    return {candidates: [], calculated: true, reason: "No retained surface candidates in the recorded fish-owned surface.", damage};
  if (!["suspected", "validated"].includes(damage.status)) return unavailable(damage.reason || (Array.isArray(damage.reasons) ? damage.reasons.join("; ") : "") || "No reliable crack evidence was recorded.");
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
  const candidates = (Array.isArray(damage.locations) ? damage.locations : []).slice(0, 64).flatMap((location, index) => {
    if (!location || ![location.x, location.y, location.width, location.height].every(finite) || location.x < 0 || location.y < 0 || location.width <= 0 || location.height <= 0) return [];
    const bbox = [location.x + offset[0], location.y + offset[1], location.x + offset[0] + location.width, location.y + offset[1] + location.height];
    if (bbox[2] > source.width || bbox[3] > source.height || (cropValid && (bbox[0] < bounds[0] || bbox[1] < bounds[1] || bbox[2] > bounds[2] || bbox[3] > bounds[3]))) return [];
    const point = p => Array.isArray(p) && p.length === 2 && p.every(finite) && p[0] + offset[0] >= bbox[0] && p[1] + offset[1] >= bbox[1] && p[0] + offset[0] <= bbox[2] && p[1] + offset[1] <= bbox[3];
    const contours = (Array.isArray(location.contours) ? location.contours : []).slice(0, 64).filter(polygon => Array.isArray(polygon) && polygon.length >= 3 && polygon.length <= 4096 && polygon.every(point)).map(polygon => polygon.map(p => [p[0] + offset[0], p[1] + offset[1]]));
    const candidateValidated = validated && !['unvalidated','suspected','rejected'].includes(location.validation_status);
    const severity = candidateValidated && location.severity_validated === true && ["minor", "moderate", "major"].includes(location.severity) ? location.severity : "Unassessed";
    const runs = Array.isArray(location.support_runs) ? location.support_runs.map(([y,left,right]) => [y+offset[1],left+offset[0],right+offset[0]]) : null;
    const reviewedRejection = location.validation_status === "rejected" && location.validation_provenance;
    return [{id: `${entry.id}:${index}`, index, bbox, contours, support_runs:runs, location, status: reviewedRejection ? "Rejected" : candidateValidated ? "Validated" : "Suspected", severity,
      outline: contours.length ? "Detected support outline" : "Recorded candidate bounds", reason: damage.reason || damage.severity_reason || "Surface discontinuity candidate; cause requires review."}];
  });
  return {candidates, calculated: candidates.length > 0, reason: candidates.length ? "Recorded surface-discontinuity candidates; review does not establish a biological fracture." : "No source-matched native crack locations were recorded.", damage, entry, source};
}
function drawInspectionMeasurements(context, evidence, source, line, font, entry = null) {
  if (!evidence.lines.length) return;
  context.save();
  if(entry?.segmentation?.mask_overlay?.support_runs!=null&&!globalThis.TambanViewerFeatures?.clipFish(context,entry,source)){context.restore();return;}
  if(entry?.analysis?.whole_fish_feature_measurements&&!globalThis.TambanViewerFeatures?.clipFeature(context,entry,source)){context.restore();return;}
  for (const [index, measurement] of evidence.lines.entries()) {
    const colors = {length: "#39e8ff", maximum: "#ffe06c", representative: "#c4a0ff"};
    context.save(); context.globalAlpha = 1; context.lineWidth = line*1.7; context.strokeStyle = colors[measurement.key];
    context.setLineDash(evidence.status === "Validated" ? [] : [line * 4, line * 2]);
    context.beginPath(); measurement.points.forEach((point, index) => index ? context.lineTo(...point) : context.moveTo(...point));
    context.strokeStyle='#07131c';context.lineWidth=line*3;context.stroke();context.strokeStyle=colors[measurement.key];context.lineWidth=line*1.7;context.stroke();context.setLineDash([]);
    context.fillStyle = colors[measurement.key];
    for (const p of [measurement.points[0], measurement.points.at(-1)]) {context.beginPath();context.arc(...p,line*2,0,2*Math.PI);context.fill();}
    context.restore();
  }
  context.restore();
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
function drawInspectionCracks(context, evidence, line, font, selectedId = null, display = null) {
  display = display || globalThis.TambanViewerFeatures?.get("upload") || {};
  for (const candidate of evidence.candidates) {
    const masked = display.style === "mask" && candidate.contours.length;
    const color = candidate.status === "Validated" ? "#ff2038" : candidate.status === "Rejected" ? "#94a3b8" : "#ff3048";
    if(['mask','candidates','compare'].includes(display.crackMode)&&!candidate.contours.length)continue;
    context.save(); context.globalAlpha = 1; context.strokeStyle = color; context.lineWidth = line*1.7;
    if (evidence.entry?.segmentation?.mask_overlay?.support_runs != null && !globalThis.TambanViewerFeatures?.clipFish(context,evidence.entry,evidence.source)) {context.restore();continue;}
    if ((evidence.entry?.analysis?.whole_fish_feature_measurements || evidence.entry?.analysis?.body_window_overlay) && !globalThis.TambanViewerFeatures?.clipFeature(context,evidence.entry,evidence.source)) {context.restore();continue;}
    if (candidate.support_runs && globalThis.TambanViewerFeatures?.validRuns(candidate.support_runs,evidence.source)) {
      globalThis.TambanViewerFeatures.supportPath(context,candidate,evidence.source);context.clip('evenodd');
    }
    if (masked) {
      maskPreviewPolygons(context, candidate.contours); context.fillStyle = color;
      context.globalAlpha = Math.max(.05, Math.min(.25, display.opacity ?? .12)); context.fill("evenodd"); context.globalAlpha = .9;
    }
    const outline = () => { if (candidate.contours.length) { maskPreviewPolygons(context, candidate.contours); context.stroke(); } else { const [left, top, right, bottom] = candidate.bbox; context.strokeRect(left, top, right - left, bottom - top); } };
    context.strokeStyle = color;
    context.lineWidth = candidate.id === selectedId ? line * 2.1 : line*1.7;
    context.setLineDash(candidate.status === "Validated" ? [] : [line * 2, line * 2]); outline(); context.setLineDash([]);
    context.restore();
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
  panel.replaceChildren(); panel.classList.remove("hidden");
  const heading = document.createElement("h4"); heading.textContent = `Fish #${entry.id} · Crack candidate ${candidate.index + 1}`;
  const location = candidate.location, [left, top, right, bottom] = candidate.bbox;
  const rows = [
    ["Location", `Original image (${Number(left.toFixed(2))}, ${Number(top.toFixed(2))}) to (${Number(right.toFixed(2))}, ${Number(bottom.toFixed(2))}) px; frame ${source.frameId}`],
    ["Estimated size", `${Number((right - left).toFixed(2))} × ${Number((bottom - top).toFixed(2))} px candidate bounds`],
    ["Straight-line support extent", inspectionEvidenceNumber(location.estimated_length_px, "Estimated")],
    ["Skeleton support extent", inspectionEvidenceNumber(location.skeleton_length_px, "Estimated")],
    ["Evidence strength", typeof location.confidence === "number" ? `${Number((location.confidence*100).toFixed(1))}% heuristic; not a damage probability` : "Unavailable"],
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
    messages.push(count ? `Measurements: showing ${count} supported line${count === 1 ? "" : "s"} on ${shown} fish. Dashed lines are Estimated; solid lines are Validated.` : "Measurements unavailable: no supported measurement lines can be drawn for this selection.");
    if (missing.length) messages.push(summarize(missing));
    if (evidence.some(({result}) => Object.keys(result.geometry).length && !result.geometry.centerline && !result.geometry.candidate_visualization && !result.geometry.visualization)) messages.push("This result has no recorded measurement endpoints. After the updated backend is running, run analysis once to record them; checkbox changes never rerun models.");
  }
  if (cracks) {
    const evidence = entries.map(entry => ({entry, result: crackOverlayEvidence(entry, source)}));
    const count = evidence.reduce((total, item) => total + item.result.candidates.length, 0);
    const missing = evidence.filter(item => !item.result.calculated).map(({entry, result}) => [entry.id, result.reason]);
    messages.push(count ? `Cracks: showing ${count} recorded candidate${count === 1 ? "" : "s"}. Click an outline to inspect its validation and severity.` : evidence.some(item=>item.result.calculated) ? 'No retained crack candidates in the available fish observations.' : "Crack overlay unavailable: no reliable candidate locations were recorded for this selection.");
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
  container.replaceChildren();
  container.classList.add("hidden");
  // Geometry and crack evidence are rendered once inside each result card.
  if (typeof resultsSource !== "undefined" && resultsSource === "upload" && uploadMaskPreview.resultEvidenceData !== uploadMaskPreview.data) {
    uploadMaskPreview.resultEvidenceData = uploadMaskPreview.data;
    recentHistoryKey = null;
    renderResultsDashboard(null, {renderOnly: true});
  }
}
function inspectionGeometryRows(entry, source) {
    const geometry = measurementOverlayEvidence(entry, source), width = entry.analysis.body_width || {};
    const valueStatus = geometry.status === "Validated" ? "Validated" : "Estimated";
    const hasValue = Object.values(geometry.values).some(value => typeof value === "number" && Number.isFinite(value));
    const metric = (key, lineKey, unit = "px") => inspectionEvidenceNumber(geometry.values[key], geometry.lines.some(row => row.key === lineKey) ? valueStatus : "Estimated diagnostic; overlay unavailable", unit);
    const whole=Boolean(entry.analysis?.whole_fish_feature_measurements);
    return [
      ["Length", metric("fish_length_px", "length")],
      [whole?"Maximum silhouette width":"Maximum Body width", metric(whole?"max_perpendicular_width_px":"max_body_width_px", "maximum")],
      [whole?"Median silhouette width":"Representative Body width (central median)", metric(whole?"median_perpendicular_width_px":"representative_body_width_px", "representative")],
      ["Width / length", metric(whole?"anatomical_width_to_length_ratio":"relative_width_ratio", "maximum", "")],
      ["Abnormal width", width.abnormality_status || width.width_abnormality || "Unavailable: normal reference not calibrated"],
      ["Overlay reliability", `${geometry.status}: ${geometry.reason}`],
      ["Value reliability", hasValue && geometry.status === "Unavailable" ? "Estimated numeric diagnostics only; placement or ownership is unreliable. No measurement lines are drawn." : geometry.status],
      ["Representative line", geometry.lines.some(row => row.key === "representative") ? "Closest measured central section; its width may differ from the central median." : "Unavailable: no supported section endpoints"],
      ["Contributed to grading", entry.analysis.feature_fusion?.development_support?.features?.width?.applied_shift > 0 ? "Yes; provisional development width support, calibration pending" : geometry.geometry.used_for_grading === true || width.score_contributed === true ? "Yes; recorded geometry/width contribution" : "No recorded geometry/width contribution"],
    ];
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
function renderAnatomicalAssociationDebug(context, entries, source, selection, line, font) {
  const status = elements.maskPreviewAssociationStatus, legend = elements.maskPreviewAssociationLegend;
  const enabled = elements.maskPreviewAssociation?.checked === true;
  status?.classList[enabled ? "remove" : "add"]("hidden"); legend?.classList[enabled ? "remove" : "add"]("hidden");
  if (!enabled) return;
  if (selection === "all") { if (status) status.textContent = "Highlight one Fish ID to inspect its raw detections and candidate ownership. The debug toggle reuses this analysis."; return; }
  const entry = entries.find(item => String(item.id) === selection);
  const records = entry ? anatomicalAssociationOverlay(entry, source) : [];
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
}
function renderMaskPreview() {
  const data = uploadMaskPreview.data, image = uploadMaskPreview.image;
  if (!elements.maskPreviewAssociation?.checked) {
    elements.maskPreviewAssociationStatus?.classList.add("hidden"); elements.maskPreviewAssociationLegend?.classList.add("hidden");
  }
  const source = maskPreviewSource(data);
  if (!source || !image || uploadMaskPreview.file !== selectedUpload || !elements.maskPreviewCanvas) {
    if (typeof renderMaskOverlayFeedback === "function") renderMaskOverlayFeedback([], null);
    elements.maskPreviewEvidence?.replaceChildren(); elements.maskPreviewCrackDetails?.classList.add("hidden");
    elements.maskPreviewViewport?.classList.add("hidden");
    if (elements.maskPreviewMasks?.checked && elements.maskPreviewStatus) elements.maskPreviewStatus.textContent = "Fish masks are unavailable for this analysis. The original image and bounding-box results remain available.";
    if (elements.maskPreviewAssociation?.checked && elements.maskPreviewAssociationStatus) {
      elements.maskPreviewAssociationStatus.classList.remove("hidden");
      elements.maskPreviewAssociationStatus.textContent = "Anatomical debug overlays are unavailable until the current analysis source image is ready. Recorded diagnostics remain in each fish's evidence panel. No additional inference was requested.";
    }
    return;
  }
  const canvas = elements.maskPreviewCanvas;
  const zoom = Math.max(1, Math.min(16, Number(elements.maskPreviewZoom?.value) || 1));
  const pixelScale = Math.min(1, (zoom > 1 ? 4096 : 2048) / Math.max(source.width, source.height));
  canvas.width = Math.max(1, Math.round(source.width * pixelScale)); canvas.height = Math.max(1, Math.round(source.height * pixelScale));
  const viewport = elements.maskPreviewViewport;
  const context = canvas.getContext("2d");
  context.setTransform(canvas.width / source.width, 0, 0, canvas.height / source.height, 0, 0);
  context.drawImage(image, 0, 0, source.width, source.height);
  const opacity = Math.max(0, Math.min(.18, Number(elements.maskPreviewOpacity?.value ?? 18) / 100));
  if (elements.maskPreviewOpacityValue) elements.maskPreviewOpacityValue.textContent = `${Math.round(opacity * 100)}%`;
  const display = globalThis.TambanViewerFeatures?.get("upload");
  let selection = elements.maskPreviewFish?.value || "all";
  const allEntries=maskPreviewEntries(data);
  if(elements.maskPreviewCracks?.checked&&selection==='all'&&!display?.allChosen&&allEntries.length){selection=String(allEntries[0].id);if(elements.maskPreviewFish)elements.maskPreviewFish.value=selection;}
  const entries = allEntries.filter(item => selection === "all" || String(item.id) === selection);
  const maskMode = elements.maskPreviewMasks ? elements.maskPreviewMasks.checked : true;
  const showMasks = maskMode && elements.maskPreviewShow?.checked !== false;
  const showBoxes = elements.maskPreviewBoxes?.checked === true || elements.maskPreviewModel1?.checked === true;
  if (elements.maskPreviewViewport && elements.uploadImage && elements.uploadVideo) {
    elements.uploadMediaStage?.classList.remove("hidden");
    if (maskMode || elements.maskPreviewAssociation?.checked === true || elements.maskPreviewMeasurements?.checked === true || elements.maskPreviewCracks?.checked === true || elements.maskPreviewBrightness?.checked === true || globalThis.TambanViewerFeatures?.get("upload").texture || globalThis.TambanViewerFeatures?.get("upload").original) {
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
  // Measure after showing the viewport; hidden elements report zero size on
  // the first switch to masks, particularly for tall source images.
  if (viewport?.clientWidth > 0 && viewport?.clientHeight > 0) {
    const fill = typeof viewerFitMode === "function" && viewerFitMode("upload") === "cover";
    const scale = (fill ? Math.max : Math.min)(viewport.clientWidth / source.width, viewport.clientHeight / source.height) * zoom;
    const width = source.width * scale, height = source.height * scale;
    const pan = typeof viewerTransforms !== "undefined" ? viewerTransforms.upload : {x: 0, y: 0};
    const maxX = Math.max(0, (width - viewport.clientWidth) / 2), maxY = Math.max(0, (height - viewport.clientHeight) / 2);
    pan.x = Math.max(-maxX, Math.min(maxX, pan.x)); pan.y = Math.max(-maxY, Math.min(maxY, pan.y));
    // Pixels and every annotation are rendered on one surface and transformed
    // together. No independent overlay stretch or nested scrolling is needed.
    canvas.style.width = `${width}px`; canvas.style.height = `${height}px`;
    canvas.style.left = `${(viewport.clientWidth - width) / 2 + pan.x}px`;
    canvas.style.top = `${(viewport.clientHeight - height) / 2 + pan.y}px`;
    viewport.classList.toggle("is-zoomed", maxX > 0 || maxY > 0);
  } else {
    canvas.style.width = `${zoom * 100}%`; canvas.style.height = "auto";
  }
  if (display?.original) {globalThis.TambanViewerFeatures.report("upload","Original source pixels; zoom and pan retained.");return;}
  const inspection=elements.maskPreviewCracks?.checked?globalThis.TambanViewerFeatures?.crackInspection(context,image,entries,source,display)||{active:false}:{active:false};
  const originalCrackView=elements.maskPreviewCracks?.checked&&display?.crackMode==='original';
  const otherLayers=!originalCrackView&&!(inspection.active&&display?.crackMode==='candidates');
  context.save();if(inspection.active)globalThis.TambanViewerFeatures?.clipCrackComparison(context,source,display);
  const line = Math.max(1, source.width / 1200), font = Math.max(12, source.width / 75);
  const featureLayers = elements.maskPreviewCracks?.checked || elements.maskPreviewMeasurements?.checked || elements.maskPreviewBrightness?.checked || display?.texture;
  let crackCount = 0, measurementCount = 0, brightnessCount = 0, crackCalculated = 0;
  const crackUnavailable = [];
  const labels=[],labelBoxes=[],measuredEntries=[];
  for (const entry of entries) {
    context.save(); context.strokeStyle = entry.gradeColor; context.fillStyle = entry.color; context.lineWidth = line;
    if (otherLayers&&!inspection.active&&showMasks && entry.contours.length) {
      const drawn=globalThis.TambanViewerFeatures?.wholeMask(context,entry,source,line,featureLayers ? .06 : opacity,
        !elements.maskPreviewCracks?.checked&&!elements.maskPreviewBrightness?.checked);
      if(!drawn) { // Older evidence can show its silhouette, but cannot invent exclusive pixels.
        maskPreviewPolygons(context,entry.contours);context.globalAlpha=.65;context.stroke();
      }
    }
    if (otherLayers&&!inspection.active&&showBoxes) {
      const [left, top, right, bottom] = entry.bbox;
      context.globalAlpha = .9; context.strokeRect(left, top, right - left, bottom - top);
    }
    if (otherLayers&&!inspection.active&&elements.maskPreviewModel2?.checked) for (const part of entry.parts) {
      const [left, top, right, bottom] = part.bbox;
      context.globalAlpha = 1; context.strokeStyle = "#fff"; context.lineWidth = Math.max(1, line * .65);
      context.strokeRect(left, top, right - left, bottom - top);
    }
    if (otherLayers&&elements.maskPreviewBrightness?.checked && globalThis.TambanViewerFeatures?.brightness(context, image, entry, source, display)) brightnessCount++;
    if (otherLayers&&display?.texture) globalThis.TambanViewerFeatures?.texture(context, entry, source, line);
    if (otherLayers&&elements.maskPreviewMeasurements?.checked) {
      const measured = measurementOverlayEvidence(entry, source); drawInspectionMeasurements(context, measured, source, line, font, entry);
      measuredEntries.push({entry,evidence:measured});
      if (measured.lines.length || globalThis.TambanViewerFeatures?.bodyMeasurements(context, entry, source, line, font)) measurementCount++;
    }
    if (elements.maskPreviewCracks?.checked) {
      const cracks = crackOverlayEvidence(entry, source); crackCount += cracks.candidates.length;
      if (cracks.calculated) crackCalculated++;
      else crackUnavailable.push(`Fish #${entry.id}: ${cracks.reason}`);
      if(!originalCrackView)drawInspectionCracks(context, cracks, line, font, uploadMaskPreview.selectedCrack);
    }
    // IDs, grade sources and part names live in the adjacent legend and cards.
    // The native anatomy stays visible even when several fish share a boundary.
    context.restore();
  }
  if(otherLayers)for(const item of measuredEntries)labels.push(...(globalThis.TambanViewerFeatures?.measurementLabels(context,item.evidence,source,line,font,allEntries,labelBoxes)||[]));
  uploadMaskPreview.measurementLabels=labels;
  if (otherLayers&&!inspection.active&&typeof renderAnatomicalAssociationDebug === "function") renderAnatomicalAssociationDebug(context, entries, source, selection, line, font);
  context.restore();
  if(inspection.active&&display?.crackMode==='compare'){context.save();context.fillStyle='rgba(240,248,255,.9)';context.fillRect(inspection.split-line/2,0,line,source.height);context.restore();}
  if (typeof renderMaskInspectionEvidence === "function") renderMaskInspectionEvidence(entries, source);
  if (typeof renderMaskOverlayFeedback === "function") renderMaskOverlayFeedback(entries, source);
  if (globalThis.TambanViewerFeatures) {
    globalThis.TambanViewerFeatures.update("upload", resultDatasets.upload.rows, {selected: selection,
      cracks: elements.maskPreviewCracks?.checked === true, measurements: elements.maskPreviewMeasurements?.checked === true, brightness: elements.maskPreviewBrightness?.checked === true});
    const candidates = entries.flatMap(entry => crackOverlayEvidence(entry,source).candidates.map(candidate=>({entry,candidate})));
    globalThis.TambanViewerFeatures.candidates("upload",candidates,({entry,candidate})=>showCrackCandidate(entry,candidate,source),uploadMaskPreview.selectedCrack);
    const notes = [];
    if(elements.maskPreviewCracks?.checked){notes.push(`View: ${display?.crackMode==='compare'?'Original left · crack overlay right; adjust Comparison split':display?.crackMode==='original'?'Original':display?.crackMode==='candidates'?'Crack candidates only':'Crack mask · selected fish in grayscale'}`);
      if(inspection.reason)notes.push(inspection.reason);
      if(inspection.active&&!inspection.supported)notes.push('Selected fish mask unavailable; background remains dimmed. Reanalyze for a source-matched individual mask.');}
    if (elements.maskPreviewCracks?.checked) {
      notes.push(`Cracks: ${crackCount} localized candidates${crackCount ? " (suspected)" : ""}; ${crackCalculated}/${entries.length} fish with source-matched evidence`);
      if (crackCalculated && !crackCount) notes.push("No retained candidates in the available observations");
      if (crackUnavailable.length) notes.push(`Unavailable — ${crackUnavailable.slice(0, 2).join("; ")}${crackUnavailable.length > 2 ? `; ${crackUnavailable.length - 2} more (select a fish for details)` : ""}`);
    }
    if (elements.maskPreviewMeasurements?.checked) notes.push(otherLayers?`Measurements: ${measurementCount} fish overlays`:'Measurement values remain in the side panel; lines are hidden in this crack view.');
    if (elements.maskPreviewBrightness?.checked) notes.push(`Brightness: ${brightnessCount} fish-owned sample regions (HSV V)`);
    globalThis.TambanViewerFeatures.report("upload", notes.join(" · "));
  }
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
  if (typeof syncUploadOverlayStatus === "function") syncUploadOverlayStatus();
}
function syncUploadOverlayStatus() {
  const output = $("upload-overlay-summary-status");
  if (!output) return;
  const message = elements.maskPreviewStatus?.textContent?.trim() || "";
  const busy = elements.maskPreview?.getAttribute("aria-busy") === "true";
  output.textContent = busy ? "Preparing masks…" : /fail|error|timed out/i.test(message) ? "Check masks"
    : /unavailable|no usable/i.test(message) ? "Masks unavailable" : /review|unvalidated/i.test(message) ? "Mask review" : "";
  output.title = message;
  output.classList.toggle("hidden", !output.textContent);
  output.classList.toggle("is-busy", busy);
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
      const matching = recorded.filter(fish => {
        const candidate = fish.analysis.segmentation.mask_overlay;
        return String(candidate.frame_id) === String(overlay.frame_id)
          && candidate.frame_width_px === overlay.frame_width_px && candidate.frame_height_px === overlay.frame_height_px;
      });
      const originalSource = typeof uploadPreviewUrl === "string" && uploadPreviewUrl ? uploadPreviewUrl : (temporarySource = URL.createObjectURL(file));
      data = {status: "generated", preview_image: originalSource,
        source: {frame_id: overlay.frame_id, frame_width_px: overlay.frame_width_px, frame_height_px: overlay.frame_height_px},
        fish: matching.map(fish => ({id: fish.track_id ?? fish.id, bbox: fish.bbox, parts: fish.parts || [],
          analysis: fish.analysis, segmentation: fish.analysis.segmentation})),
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
function selectInspectionFish(id, {revealCard = false, source = "upload"} = {}) {
  const value = id == null ? "all" : String(id);
  if (source === "upload") {
    if (elements.maskPreviewFish?.value !== value) { uploadMaskPreview.selectedCrack = null; elements.maskPreviewCrackDetails?.classList.add("hidden"); }
    if (elements.maskPreviewFish) elements.maskPreviewFish.value = value;
    // Keep box hit-target nodes stable between the two clicks of a double-click.
    if (!elements.maskPreviewViewport || !elements.maskPreviewViewport.classList.contains("hidden")) renderMaskPreview();
  }
  const targets = source === "upload" ? elements.uploadFishTargets : elements.liveFishTargets;
  if (targets) {
    targets.dataset.selection = value;
    for (const target of targets.querySelectorAll?.("button[data-fish-id]") || []) {
      const selected = value !== "all" && target.dataset.fishId === value;
      target.classList.toggle("is-selected", selected); target.setAttribute("aria-pressed", String(selected));
    }
  }
  if (typeof resultsSource !== "undefined" && resultsSource !== source && typeof selectResultsSource === "function") selectResultsSource(source);
  let cards = elements.resultsGroups?.querySelectorAll?.("details[data-inspection-fish-id]") || [];
  if (revealCard && value !== "all" && ![...cards].some(card => card.dataset.inspectionFishId === value)
      && typeof resultsFilter !== "undefined" && resultsFilter !== "All") {
    resultsFilter = "All";
    renderResultsDashboard([], {source, renderOnly: true});
    cards = elements.resultsGroups?.querySelectorAll?.("details[data-inspection-fish-id]") || [];
  }
  if (revealCard && value !== "all" && ![...cards].some(card => card.dataset.inspectionFishId === value)
      && typeof resultDatasets !== "undefined") {
    const event = (resultDatasets[source]?.rows || []).find(row => String(row.track_id ?? row.id ?? row.fish_id ?? "") === value);
    if (event) {
      const grade = resultGrade(event);
      for (const group of elements.resultsGroups?.querySelectorAll?.("details.result-grade-group") || []) {
        if (group.dataset.grade === grade) group.ensureFishCard?.(value);
      }
      cards = elements.resultsGroups?.querySelectorAll?.("details[data-inspection-fish-id]") || [];
    }
  }
  for (const card of cards) {
    const selected = value !== "all" && card.dataset.inspectionFishId === value;
    card.classList.toggle("is-mask-selected", selected);
    card.setAttribute("aria-current", selected ? "true" : "false");
    if (selected && revealCard) {
      card.open = true;
      const stackedViewer = source === "upload" && typeof window !== "undefined" && window.matchMedia?.("(max-width: 900px)").matches;
      if (!stackedViewer && !document.fullscreenElement) card.scrollIntoView?.({block: "nearest", behavior: "smooth"});
    }
  }
  if (typeof syncFishZoomActions === "function") syncFishZoomActions();
}
async function openMaskPreviewFishZoom(entry) {
  const source = maskPreviewSource(uploadMaskPreview.data), image = uploadMaskPreview.image;
  if (!source || !image || uploadMaskPreview.file !== selectedUpload) return;
  const snapshots = maskPreviewEntries(uploadMaskPreview.data).map(item => {
    const original = (uploadMaskPreview.data.fish || []).find(fish => fish.id === item.id) || {};
    const recorded = typeof resultDatasets !== "undefined" ? resultDatasets.upload.rows.find(fish => String(fishZoomId(fish)) === String(item.id)) : null;
    return {...recorded, ...original, id: item.id, track_id: item.id, bbox: item.bbox, parts: item.parts, _maskColor: item.color,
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
      if(entry.segmentation?.mask_overlay?.support_runs!=null&&!globalThis.TambanViewerFeatures?.containsFish(entry,source,x,y))continue;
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
  const masks = elements.maskPreviewMasks?.checked === true;
  // Highlighting one fish changes its overlays, but every visible fish in the
  // source image remains selectable without first clearing that highlight.
  const entries = maskPreviewEntries(uploadMaskPreview.data);
  let hits = masks ? entries.filter(entry => entry.segmentation?.mask_overlay?.support_runs!=null
    ? globalThis.TambanViewerFeatures?.containsFish(entry,source,x,y)
    : entry.contours.reduce((inside, polygon) => inside !== polygonContains(polygon), false)) : [];
  if (!hits.length && (!masks || elements.maskPreviewBoxes?.checked || elements.maskPreviewModel1?.checked)) hits = entries.filter(entry => x >= entry.bbox[0] && x <= entry.bbox[2] && y >= entry.bbox[1] && y <= entry.bbox[3]);
  const selected = elements.maskPreviewFish?.value || "all";
  hits.sort((a, b) => Number(String(b.id) === selected) - Number(String(a.id) === selected)
    || Math.hypot(x - (a.bbox[0] + a.bbox[2]) / 2, y - (a.bbox[1] + a.bbox[3]) / 2)
      - Math.hypot(x - (b.bbox[0] + b.bbox[2]) / 2, y - (b.bbox[1] + b.bbox[3]) / 2));
  if (hits.length) selectInspectionFish(hits[0].id, {revealCard: true, source: "upload"});
  return hits[0] || null;
}
function stopMaskPreviewTimer() {
  if (uploadMaskPreview.timer) clearInterval(uploadMaskPreview.timer);
  uploadMaskPreview.timer = null;
}
function clearMaskPreview() {
  globalThis.TambanViewerFeatures?.update("upload", [], {selected: "all"});
  globalThis.TambanViewerFeatures?.report("upload", "Analyze the current image to view source-matched feature evidence.");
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
    const option = Object.assign(document.createElement("option"), {value: String(entry.id), textContent: `Fish #${entry.id} · ${entry.grade}`}); elements.maskPreviewFish?.append(option);
    const item = document.createElement("li"); item.dataset.review = String(entry.review);
    const swatch = document.createElement("span"); swatch.className = "mask-preview-swatch"; swatch.style.color = entry.color;
    const label = document.createElement("span");
    const reliability = !entry.contours.length || entry.review ? "Requires Review" : "Estimated";
    label.textContent = `Fish #${entry.id} · ${entry.grade} · Mask: ${reliability}`;
    label.title = `${reliability}: ${entry.reason.replaceAll("_", " ")}`;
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
function uploadWorkspaceState() {
  return {hasMedia: Boolean(selectedUpload), hasResults: Boolean(selectedUpload && resultDatasets.upload.scope), processing: Boolean(uploadInFlight)};
}
function syncUploadWorkspaceLayout() {
  const state = uploadWorkspaceState();
  for (const [name, active] of [["has-media", state.hasMedia], ["has-results", state.hasResults], ["is-processing", state.processing]]) {
    elements.uploadWorkspace?.classList.toggle(name, active);
  }
  const layout = elements.uploadWorkspace?.querySelector?.(".upload-inspection-layout");
  layout?.classList.toggle("has-upload-results", state.hasResults);
  const results = $("upload-workspace-results"), splitter = $("upload-workspace-splitter");
  for (const item of [results, splitter]) {
    if (!item) continue;
    item.inert = !state.hasResults;
    item.setAttribute("aria-hidden", String(!state.hasResults));
  }
  if (splitter) splitter.tabIndex = state.hasResults ? 0 : -1;
}
function uploadFileSize(bytes) {
  const size = Math.max(0, Number(bytes) || 0);
  if (!Number.isFinite(size)) return "Size unavailable";
  if (size < 1024) return `${Math.round(size)} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}
function updateUploadControls() {
  const canAnalyze = Boolean(selectedUpload && uploadAnalysisAvailable() && !uploadInFlight);
  elements.analyze.disabled = !canAnalyze;
  elements.selectUpload.disabled = uploadInFlight;
  elements.uploadInput.disabled = uploadInFlight;
  elements.closeUpload.disabled = false;
  elements.uploadMode.disabled = uploadInFlight;
  elements.uploadWorkspace.setAttribute("aria-busy", String(uploadInFlight));
  elements.uploadProgress.classList.toggle("hidden", !uploadInFlight);
  elements.uploadProgress.setAttribute("aria-hidden", String(!uploadInFlight));
  if (elements.uploadDropZone) elements.uploadDropZone.classList.toggle("is-selected", Boolean(selectedUpload));
  if (elements.removeUpload) { elements.removeUpload.disabled = uploadInFlight; elements.removeUpload.classList.toggle("hidden", !selectedUpload); }
  if (elements.uploadFileName) {
    elements.uploadFileName.textContent = selectedUpload?.name || "";
    elements.uploadFileName.title = selectedUpload?.name || "";
  }
  if (elements.uploadFileDetails) {
    elements.uploadFileDetails.textContent = selectedUpload ? uploadFileSize(selectedUpload.size) : "";
    elements.uploadFileDetails.title = selectedUpload ? `${selectedUpload.type || (isVideoUpload(selectedUpload) ? "Video" : "Image")} · ${selectedUpload.size} bytes` : "";
  }
  if (elements.uploadViewerEmpty) elements.uploadViewerEmpty.classList.toggle("hidden", Boolean(selectedUpload));
  const thumbnail = $("upload-thumbnail");
  if (thumbnail) {
    const preview = uploadPreviewUrl || uploadAnnotatedSource;
    const imagePreview = Boolean(selectedUpload && preview && (!isVideoUpload(selectedUpload) || (!uploadPreviewUrl && uploadAnnotatedSource)));
    thumbnail.classList.toggle("hidden", !imagePreview && !(selectedUpload && isVideoUpload(selectedUpload) && thumbnail.dataset.file === selectedUpload.name));
    if (imagePreview) { thumbnail.src = preview; thumbnail.alt = `Preview of ${selectedUpload.name}`; }
    else if (!selectedUpload) { thumbnail.removeAttribute("src"); delete thumbnail.dataset.file; }
  }
  elements.selectUpload.textContent = selectedUpload ? "Replace media" : "Browse Files";
    if (elements.segmentationExperiment) elements.segmentationExperiment.disabled = uploadInFlight;
    if (elements.inspectMasks) elements.inspectMasks.disabled = uploadInFlight || !selectedUpload || isVideoUpload(selectedUpload) || (typeof uploadMaskPreview !== "undefined" && uploadMaskPreview.inFlight);
  syncUploadWorkspaceLayout();
}
function stopUploadTimer() {
  if (uploadTimer) { clearInterval(uploadTimer); uploadTimer = null; }
  uploadStartedAt = 0;
}
function uploadElapsedSeconds() {
  return uploadStartedAt ? (performance.now() - uploadStartedAt) / 1000 : 0;
}
function updateUploadTimer(prefix = "Analyzing") {
  if (!uploadStartedAt) return;
  elements.uploadStatus.textContent = `${prefix}... ${uploadElapsedSeconds().toFixed(1)}s`;
}
function startUploadTimer() {
  stopUploadTimer();
  uploadStartedAt = performance.now();
  updateUploadTimer();
  uploadTimer = setInterval(() => {
    if (uploadInFlight) updateUploadTimer();
  }, 100);
}
function clearUploadAnalysisState() {
    if (typeof clearMaskPreview === "function") clearMaskPreview();
    if (typeof fishZoomRequestVersion === "number") fishZoomRequestVersion += 1;
    if (typeof fishZoom !== "undefined" && fishZoom.source === "upload" && elements.fishZoomModal) closeFishZoom();
    if (elements.segmentationExperiment) elements.segmentationExperiment.checked = false;
    if (elements.inspectMasks) elements.inspectMasks.disabled = true;
  uploadRequestVersion += 1;
  uploadController?.abort();
  uploadController = null;
  uploadInFlight = false;
  stopUploadTimer();
  resultDatasets.upload = {scope: "", rows: [], metadata: {}};
  if (resultsSource === "upload") {
    resultsSource = "live";
    resultsFilter = "All";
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
  const thumbnail = $("upload-thumbnail");
  if (thumbnail) { thumbnail.removeAttribute("src"); thumbnail.classList.add("hidden"); delete thumbnail.dataset.file; }
  if (uploadPreviewUrl) URL.revokeObjectURL(uploadPreviewUrl);
  uploadPreviewUrl = null;
  elements.uploadImage.onerror = null;
  if (uploadFrameTimer) { clearInterval(uploadFrameTimer); uploadFrameTimer = null; }
  elements.uploadVideo.pause();
  elements.uploadVideo.removeAttribute("src");
  elements.uploadVideo.load();
}
function resetUploadWorkspace() {
  uploadSelectionVersion += 1;
  clearUploadAnalysisState();
  selectedUpload = null;
  elements.uploadInput.value = "";
  elements.uploadStatus.textContent = "";
  elements.uploadResults.classList.add("hidden");
  elements.uploadProgress.classList.add("hidden");
  elements.uploadProgress.setAttribute("aria-hidden", "true");
  mountResultsDashboard(false);
  revokeUploadPreview();
  uploadAnnotatedSource = null;
  if (typeof resetViewerTransform === "function") resetViewerTransform("upload");
  elements.uploadFishTargets.replaceChildren();
  elements.uploadImage.removeAttribute("src");
  elements.uploadImage.alt = "Selected or annotated fish photo";
  elements.uploadImage.classList.add("hidden");
  elements.uploadVideo.classList.add("hidden");
  updateUploadControls();
}
function setUploadSelection(file) {
  if (file && !/\.(jpe?g|png|webp|mp4|mov|webm)$/i.test(file.name || "")) {
    elements.uploadStatus.textContent = "Unsupported media. Choose JPG, PNG, WebP, MP4, MOV or WebM.";
    return;
  }
  const selectionVersion = ++uploadSelectionVersion;
  clearUploadAnalysisState();
  selectedUpload = file || null;
  if (typeof resetViewerTransform === "function") resetViewerTransform("upload");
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
    if (resultDatasets.upload.scope) { selectResultsSource("upload"); mountResultsDashboard(true); elements.uploadResults.classList.remove("hidden"); }
    requestAnimationFrame(refreshFishInspectionLayout);
    requestAnimationFrame(() => elements.selectUpload.focus({ preventScroll: true }));
  } else {
    closePanel(elements.uploadWorkspace);
    elements.uploadMode.focus({ preventScroll: true });
  }
}

document.querySelectorAll(".nav-item[data-view]").forEach((button) => button.addEventListener("click", () => showView(button.dataset.view)));
elements.model2Selector.addEventListener("change", () => { void selectModel2(); });
elements.liveModelSelector?.addEventListener("change", () => { elements.model2Selector.value = elements.liveModelSelector.value; void selectModel2(); });
document.querySelectorAll(".nav-item[data-anchor]").forEach(button => button.addEventListener("click", () => showView("analytics")));
$("advanced-diagnostics").addEventListener("toggle", () => { if (selectedView === "live" && $("advanced-diagnostics").open && latestStatus) render(latestStatus); });
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    statusController?.abort(); analyticsController?.abort(); historyController?.abort(); reviewController?.abort();
    historyRequestVersion++; reviewRequestVersion++; historyRequestKey = null; reviewRequestKey = null;
  } else {
    historyLoadedRevision = null; reviewLoadedRevision = null; getStatus();
  }
});
elements.sidebarToggle.addEventListener("click", () => {
  const collapsed = elements.shell.classList.toggle("sidebar-collapsed");
  elements.sidebarToggle.setAttribute("aria-expanded", String(!collapsed));
  elements.sidebarToggle.setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
});
elements.start.addEventListener("click", () => postControl(latestStatus && ["starting", "running"].includes(latestStatus.inspection_status) ? "/api/inspection/stop" : "/api/inspection/start")); elements.emptyStart.addEventListener("click", () => postControl(latestStatus && ["starting", "running"].includes(latestStatus.inspection_status) ? "/api/inspection/stop" : "/api/inspection/start"));
elements.webcam.addEventListener("click", () => {
  if (!latestStatus || ["starting", "running"].includes(latestStatus.inspection_status)) return;
  postControl("/api/inspection/start");
});
elements.previewMode.addEventListener("click", () => { rawPreview = !rawPreview; detachStream(); if (latestStatus) renderCamera(latestStatus); });
elements.reset.addEventListener("click", () => { if (!hasEvents(latestStatus) || window.confirm("Reset this session? Live counters will reset. Saved inspection records will remain in the local database.")) postControl("/api/session/reset"); });
elements.uploadMode.addEventListener("click", () => toggleUpload(elements.uploadWorkspace.classList.contains("hidden")));
elements.inspectMasks?.addEventListener("click", () => {
  void inspectUploadMasks();
});
for (const control of [elements.maskPreviewShow, elements.maskPreviewModel1, elements.maskPreviewModel2, elements.maskPreviewMeasurements, elements.maskPreviewCracks, elements.maskPreviewBrightness, elements.maskPreviewAssociation, elements.maskPreviewOpacity, elements.maskPreviewZoom]) control?.addEventListener("input", renderMaskPreview);
elements.maskPreviewBoxes?.addEventListener("change", () => { if (elements.maskPreviewBoxes.checked) void setMainViewerMode("boxes"); });
elements.maskPreviewMasks?.addEventListener("change", () => { if (elements.maskPreviewMasks.checked) void setMainViewerMode("masks"); });
elements.maskPreviewFish?.addEventListener("input", () => {const display=globalThis.TambanViewerFeatures?.get("upload");if(display)display.allChosen=elements.maskPreviewFish.value==='all';selectInspectionFish(elements.maskPreviewFish.value, {revealCard: true});});
elements.maskPreviewCanvas?.addEventListener("click", selectMaskPreviewPoint);
elements.maskPreviewCanvas?.addEventListener("dblclick", event => {
  event.preventDefault(); event.stopPropagation();
  if (performance.now() - lastTouchFishZoom <= 500) return;
  const entry = selectMaskPreviewPoint(event, {ignoreCracks: true});
  if (entry) focusInspectionFish("upload", entry);
});
elements.maskPreviewCancel?.addEventListener("click", cancelMaskPreview);
elements.liveDisplayBoxes?.addEventListener("input", () => setLiveVisualizationMode("boxes"));
elements.liveDisplayMasks?.addEventListener("input", () => setLiveVisualizationMode("masks"));
elements.segmentationOptions?.addEventListener("toggle", async () => {
  if (!elements.segmentationOptions.open || elements.segmentationOptions.dataset.statusLoaded) return;
  elements.segmentationOptions.dataset.statusLoaded = "true";
  try {
    const response = await fetch("/api/segmentation/status");
    if (!response.ok) throw new Error("Setup status is unavailable");
    const payload = await response.json(); const capability = payload.backends?.mobilesam_experimental || payload.mobilesam_experimental || payload.mobilesam || payload;
    const configured = capability.available === true || (capability.checkpoint_available === true && capability.dependencies_available === true);
    elements.segmentationNote.textContent = `${capability.reason || capability.message || (configured ? "MobileSAM is configured and loads only when requested." : "MobileSAM requires its optional dependency and checkpoint setup.")} Candidates remain unvalidated and do not change grades.`;
  } catch {
    elements.segmentationNote.textContent = "Setup status is unavailable. Experimental requests require the updated backend, optional MobileSAM dependencies, and a configured checkpoint. Candidate masks do not change grades.";
  }
});
elements.closeUpload.addEventListener("click", () => toggleUpload(false));
elements.selectUpload.addEventListener("click", () => { if (!uploadInFlight) elements.uploadInput.click(); });
elements.uploadInput.addEventListener("change", () => setUploadSelection(elements.uploadInput.files?.[0] || null));
elements.removeUpload?.addEventListener("click", () => { if (!uploadInFlight) resetUploadWorkspace(); });
if (elements.uploadDropZone) {
  elements.uploadDropZone.addEventListener("keydown", event => {
    if (event.target === elements.uploadDropZone && ["Enter", " "].includes(event.key)) { event.preventDefault(); if (!uploadInFlight) elements.uploadInput.click(); }
  });
  for (const name of ["dragenter", "dragover"]) elements.uploadDropZone.addEventListener(name, event => {
    event.preventDefault(); if (!uploadInFlight) elements.uploadDropZone.classList.add("is-dragging");
  });
  for (const name of ["dragleave", "drop"]) elements.uploadDropZone.addEventListener(name, event => {
    event.preventDefault(); elements.uploadDropZone.classList.remove("is-dragging");
    if (name === "drop" && !uploadInFlight) {
      const files = event.dataTransfer?.files;
      if (files?.length > 1) { elements.uploadStatus.textContent = "Select one image or video at a time."; return; }
      if (files?.[0]) setUploadSelection(files[0]);
    }
  });
}
elements.uploadImage.addEventListener("load", () => applyViewerTransform("upload"));
elements.uploadVideo.addEventListener("loadeddata", () => {
  if (!selectedUpload || !isVideoUpload(selectedUpload) || elements.uploadVideo.getAttribute("src") !== uploadPreviewUrl) return;
  const thumbnail = $("upload-thumbnail"), frame = captureFishZoomFrame(elements.uploadVideo);
  if (thumbnail && frame) {
    thumbnail.src = frame; thumbnail.alt = `First frame of ${selectedUpload.name}`;
    thumbnail.dataset.file = selectedUpload.name; thumbnail.classList.remove("hidden");
  }
  applyViewerTransform("upload");
});
elements.video.addEventListener("load", () => applyViewerTransform("live"));
function refreshFishInspectionLayout() {
  reframeFocusedFish("upload"); reframeFocusedFish("live");
  applyViewerTransform("upload");
  applyViewerTransform("live");
  if (!elements.fishZoomModal.classList.contains("hidden")) renderFishZoom();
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
function viewerNativeSource(kind) {
  if (kind === "upload" && uploadMaskPreview.file === selectedUpload) {
    const source = maskPreviewSource(uploadMaskPreview.data);
    if (source) return source;
  }
  const media = fishZoomMedia(kind);
  const width = media.naturalWidth || media.videoWidth, height = media.naturalHeight || media.videoHeight;
  return width && height ? {width, height} : null;
}
function viewerZoomControl(kind) { return kind === "live" ? $("live-viewer-zoom") : elements.maskPreviewZoom; }
function setFishFocusZoom(kind, zoom, identity) {
  const control = viewerZoomControl(kind);
  if (!control) return;
  let option = control.querySelector("option[data-fish-focus]");
  if (!option) { option = document.createElement("option"); control.append(option); }
  option.value = String(zoom); option.dataset.fishFocus = identity;
  option.textContent = `${Math.round(zoom * 100)}% · Fish #${identity}`; control.value = option.value;
}
function reframeFocusedFish(kind) {
  const context = viewerFocusContexts[kind], identity = viewerFishFocus[kind];
  if (!context || !identity) return;
  const stage = kind === "live" ? elements.liveMediaStage : elements.uploadMediaStage;
  const inset = parseFloat(getComputedStyle(stage).getPropertyValue("--viewer-toolbar-inset")) || 0;
  const viewport = {width: stage.clientWidth, height: stage.clientHeight - inset};
  if (viewport.width <= 0 || viewport.height <= 0 || viewport.width === context.width && viewport.height === context.height) return;
  const plan = fishFocusPlan(context.source, context.bbox, viewport);
  if (!plan) return;
  setFishFocusZoom(kind, plan.zoom, identity);
  viewerTransforms[kind] = {x: plan.x, y: plan.y};
  context.width = viewport.width; context.height = viewport.height;
}
function focusInspectionFish(kind, fish, {toggle = true} = {}) {
  const identity = String(fishZoomId(fish)), source = viewerNativeSource(kind);
  const stage = kind === "live" ? elements.liveMediaStage : elements.uploadMediaStage;
  if (!source || !stage || !fishZoomBox(fish?.bbox)) return false;
  if (toggle && viewerFishFocus[kind] === identity) { resetViewerTransform(kind); return true; }
  let bbox = fish.bbox;
  const entry = kind === "upload" ? maskPreviewEntries(uploadMaskPreview.data).find(item => String(item.id) === identity) : null;
  // Native, source-matched contours may extend beyond the detector rectangle.
  if (entry?.frameMatches && entry.sourceIdentityVerified !== false && entry.contours.length) {
    bbox = [...bbox];
    for (const polygon of entry.contours) for (const point of polygon) {
      bbox[0] = Math.min(bbox[0], point[0]); bbox[1] = Math.min(bbox[1], point[1]);
      bbox[2] = Math.max(bbox[2], point[0]); bbox[3] = Math.max(bbox[3], point[1]);
    }
  }
  const inset = parseFloat(getComputedStyle(stage).getPropertyValue("--viewer-toolbar-inset")) || 0;
  const plan = fishFocusPlan(source, bbox, {width: stage.clientWidth, height: stage.clientHeight - inset});
  if (!plan) return false;
  selectInspectionFish(identity, {revealCard: true, source: kind});
  const fit = $(kind === "live" ? "live-viewer-fit-mode" : "upload-viewer-fit-mode");
  if (fit) fit.value = "contain";
  setFishFocusZoom(kind, plan.zoom, identity);
  viewerFocusContexts[kind] = {source: {...source}, bbox: [...bbox], width: stage.clientWidth, height: stage.clientHeight - inset};
  viewerTransforms[kind] = {x: plan.x, y: plan.y}; viewerFishFocus[kind] = identity;
  applyViewerTransform(kind); syncFishZoomActions();
  return true;
}
function syncFishZoomActions() {
  for (const kind of ["live", "upload"]) {
    const button = $(kind === "live" ? "live-zoom-fish-button" : "upload-zoom-fish-button");
    const identity = kind === "live" ? elements.liveFishTargets?.dataset.selection : elements.maskPreviewFish?.value;
    if (button) {
      button.disabled = !identity || identity === "all";
      button.setAttribute("aria-pressed", String(Boolean(identity && viewerFishFocus[kind] === String(identity))));
      button.title = button.disabled ? "Select a fish to zoom" : viewerFishFocus[kind] === String(identity) ? "Return to Fit Image" : `Zoom Fish #${identity} (also double-click a fish)`;
    }
  }
}
function zoomSelectedInspectionFish(kind) {
  const identity = kind === "live" ? elements.liveFishTargets.dataset.selection : elements.maskPreviewFish?.value;
  const fish = kind === "live" ? (latestStatus?.active_tracks || []).find(row => String(fishZoomId(row)) === String(identity))
    : maskPreviewEntries(uploadMaskPreview.data).find(row => String(row.id) === String(identity))
      || resultDatasets.upload.rows.find(row => String(fishZoomId(row)) === String(identity));
  if (fish) focusInspectionFish(kind, fish);
}
function viewerZoom(kind) {
  return Math.max(1, Math.min(16, Number(kind === "live" ? $("live-viewer-zoom")?.value : elements.maskPreviewZoom?.value) || 1));
}
function viewerFitMode(kind) {
  return $(kind === "live" ? "live-viewer-fit-mode" : "upload-viewer-fit-mode")?.value === "cover" ? "cover" : "contain";
}
function applyViewerTransform(kind) {
  const stage = kind === "live" ? elements.liveMediaStage : elements.uploadMediaStage;
  const media = kind === "live" ? elements.video : fishZoomMedia("upload");
  if (!stage || !media || stage.clientWidth <= 0 || stage.clientHeight <= 0) return;
  const zoom = viewerZoom(kind), pan = viewerTransforms[kind];
  const source = kind === "upload" && uploadMaskPreview.file === selectedUpload ? maskPreviewSource(uploadMaskPreview.data) : null;
  const width = source?.width || media.naturalWidth || media.videoWidth || stage.clientWidth;
  const height = source?.height || media.naturalHeight || media.videoHeight || stage.clientHeight;
  if (width > 0 && height > 0) stage.style.setProperty("--media-aspect", `${width} / ${height}`);
  const mode = viewerFitMode(kind);
  const toolbarInset = parseFloat(getComputedStyle(stage).getPropertyValue("--viewer-toolbar-inset")) || 0;
  const viewHeight = Math.max(1, stage.clientHeight - toolbarInset);
  const scale = (mode === "cover" ? Math.max : Math.min)(stage.clientWidth / width, viewHeight / height) * zoom;
  const maxX = Math.max(0, (width * scale - stage.clientWidth) / 2), maxY = Math.max(0, (height * scale - viewHeight) / 2);
  pan.x = Math.max(-maxX, Math.min(maxX, pan.x)); pan.y = Math.max(-maxY, Math.min(maxY, pan.y));
  // Apply identical object fitting to original images, videos and annotated
  // snapshots. The native-coordinate canvas uses these same dimensions.
  for (const item of kind === "live" ? [media] : [elements.uploadImage, elements.uploadVideo]) {
    item.style.objectFit = mode;
    item.style.transformOrigin = "center";
    item.style.transform = zoom > 1 || pan.x || pan.y ? `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` : "";
  }
  stage.dataset.fit = mode;
  stage.classList.toggle("is-zoomed", maxX > 0 || maxY > 0);
  renderFishClickTargets(kind, kind === "live" ? (latestStatus?.active_tracks || []) : resultDatasets.upload.rows);
  if (kind === "upload" && uploadMaskPreview.data) renderMaskPreview();
}
function resetViewerTransform(kind) {
  viewerTransforms[kind] = {x: 0, y: 0};
  viewerFishFocus[kind] = null;
  viewerFocusContexts[kind] = null;
  const control = kind === "live" ? $("live-viewer-zoom") : elements.maskPreviewZoom;
  if (control) control.value = "1";
  for (const option of control?.querySelectorAll?.("option[data-fish-focus]") || []) option.remove();
  const fit = $(kind === "live" ? "live-viewer-fit-mode" : "upload-viewer-fit-mode");
  if (fit) fit.value = "contain";
  const media = kind === "live" ? elements.video : fishZoomMedia("upload");
  if (media) media.style.transform = "";
  if (kind === "upload" && elements.maskPreviewViewport) { elements.maskPreviewViewport.scrollLeft = 0; elements.maskPreviewViewport.scrollTop = 0; }
  applyViewerTransform(kind);
  syncFishZoomActions();
}
function syncViewerFullscreen() {
  const uploadFull = document.fullscreenElement === elements.uploadMediaStage || elements.uploadMediaStage.classList.contains("viewer-fullscreen-fallback");
  const liveFull = document.fullscreenElement === elements.liveMediaStage || elements.liveMediaStage.classList.contains("viewer-fullscreen-fallback");
  for (const [id, active] of [["upload-fullscreen-button", uploadFull], ["live-fullscreen-button", liveFull]]) {
    const button = $(id);
    if (button) {
      button.setAttribute("aria-pressed", String(active));
      button.setAttribute("aria-label", active ? "Exit fullscreen" : "Enter fullscreen");
      button.title = active ? "Exit fullscreen (Esc)" : "Enter fullscreen";
      const path = active ? "M8 3v5H3m13-5v5h5M8 21v-5H3m13 5v-5h5" : "M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5";
      button.innerHTML = `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"></path></svg>`;
    }
  }
  document.body.classList.toggle("viewer-fullscreen-open", uploadFull || liveFull);
  requestAnimationFrame(refreshFishInspectionLayout);
}
async function toggleViewerFullscreen(panel) {
  // Keep callers that previously passed a card/dialog compatible while always
  // requesting browser fullscreen on the actual media surface.
  if (panel === elements.uploadWorkspace || panel === $("upload-viewer-panel")) panel = elements.uploadMediaStage;
  if (panel === $("live-viewer-panel")) panel = elements.liveMediaStage;
  if (document.fullscreenElement === panel) await document.exitFullscreen();
  else if (panel.classList.contains("viewer-fullscreen-fallback")) panel.classList.remove("viewer-fullscreen-fallback");
  else {
    try { if (!panel.requestFullscreen) throw new Error("Fullscreen unavailable"); await panel.requestFullscreen(); }
    catch (_) { panel.classList.add("viewer-fullscreen-fallback"); panel.dataset.fullscreenMode = "expanded"; }
  }
  syncViewerFullscreen();
}
$("upload-fullscreen-button")?.addEventListener("click", () => void toggleViewerFullscreen(elements.uploadMediaStage));
$("live-fullscreen-button")?.addEventListener("click", () => void toggleViewerFullscreen(elements.liveMediaStage));
$("upload-fit-button")?.addEventListener("click", () => resetViewerTransform("upload"));
$("live-fit-button")?.addEventListener("click", () => resetViewerTransform("live"));
$("live-viewer-zoom")?.addEventListener("change", () => { viewerFishFocus.live = null; applyViewerTransform("live"); syncFishZoomActions(); });
for (const kind of ["live", "upload"]) $(kind === "live" ? "live-zoom-fish-button" : "upload-zoom-fish-button")?.addEventListener("click", () => zoomSelectedInspectionFish(kind));
for (const kind of ["live", "upload"]) $(kind === "live" ? "live-viewer-fit-mode" : "upload-viewer-fit-mode")?.addEventListener("change", () => {
  viewerTransforms[kind] = {x: 0, y: 0}; applyViewerTransform(kind);
});
elements.maskPreviewZoom?.addEventListener("input", () => { viewerFishFocus.upload = null; applyViewerTransform("upload"); syncFishZoomActions(); });
elements.maskPreviewZoom?.addEventListener("change", () => applyViewerTransform("upload"));
function setInspectionSplit(percent) {
  const separator = $("upload-workspace-splitter"), layout = separator?.parentElement;
  if (!layout) return;
  const width = layout.clientWidth;
  const min = Math.max(40, width > 0 ? 320 / width * 100 : 40);
  const max = Math.min(80, width > 0 ? (width - 240) / width * 100 : 80);
  const value = Math.max(Math.min(min, max), Math.min(max, percent));
  layout.style.setProperty("--viewer-share", `${value}%`);
  separator.setAttribute("aria-valuemin", String(Math.round(Math.min(min, max))));
  separator.setAttribute("aria-valuemax", String(Math.round(max)));
  separator.setAttribute("aria-valuenow", String(Math.round(value)));
  separator.setAttribute("aria-valuetext", `Viewer ${Math.round(value)} percent, results ${Math.round(100 - value)} percent`);
  refreshFishInspectionLayout();
}
const workspaceSplitter = $("upload-workspace-splitter");
workspaceSplitter?.addEventListener("pointerdown", event => {
  if (event.button !== 0) return;
  event.preventDefault(); workspaceSplitter.focus(); workspaceSplitter.setPointerCapture(event.pointerId);
});
workspaceSplitter?.addEventListener("pointermove", event => {
  if (!workspaceSplitter.hasPointerCapture(event.pointerId)) return;
  const bounds = workspaceSplitter.parentElement.getBoundingClientRect();
  setInspectionSplit((event.clientX - bounds.left) / bounds.width * 100);
});
for (const name of ["pointerup", "pointercancel"]) workspaceSplitter?.addEventListener(name, event => {
  if (workspaceSplitter.hasPointerCapture(event.pointerId)) workspaceSplitter.releasePointerCapture(event.pointerId);
});
workspaceSplitter?.addEventListener("dblclick", () => setInspectionSplit(70));
workspaceSplitter?.addEventListener("keydown", event => {
  const value = Number(workspaceSplitter.getAttribute("aria-valuenow")) || 70;
  const requested = {ArrowLeft: value - (event.shiftKey ? 10 : 2), ArrowRight: value + (event.shiftKey ? 10 : 2), Home: 40, End: 80}[event.key];
  if (requested != null) { event.preventDefault(); setInspectionSplit(requested); }
});

document.addEventListener("fullscreenchange", syncViewerFullscreen);
document.addEventListener("keydown", event => {
  if (event.key !== "Escape") return;
  if (document.querySelector(".ax-chart-fullscreen-fallback")) return;
  const viewer = document.fullscreenElement;
  const fallback = document.querySelector(".viewer-fullscreen-fallback");
  if (viewer || fallback) {
    event.preventDefault(); event.stopImmediatePropagation();
    if (viewer) void document.exitFullscreen();
    if (fallback) { fallback.classList.remove("viewer-fullscreen-fallback"); syncViewerFullscreen(); }
  } else {
    const advanced = elements.maskPreview?.querySelector(".viewer-secondary-controls[open]");
    if (advanced) { event.preventDefault(); event.stopImmediatePropagation(); advanced.open = false; advanced.querySelector("summary")?.focus(); }
  }
}, true);
document.addEventListener("pointerdown", event => {
  const advanced = elements.maskPreview?.querySelector(".viewer-secondary-controls[open]");
  if (advanced && !advanced.contains(event.target)) advanced.open = false;
});
if (typeof MutationObserver === "function") {
  const overlayStatusObserver = new MutationObserver(syncUploadOverlayStatus);
  if (elements.maskPreviewStatus) overlayStatusObserver.observe(elements.maskPreviewStatus, {childList: true, subtree: true, characterData: true});
  if (elements.maskPreview) overlayStatusObserver.observe(elements.maskPreview, {attributes: true, attributeFilter: ["aria-busy"]});
  const uploadStatusObserver = new MutationObserver(() => { elements.uploadStatus.title = elements.uploadStatus.textContent; });
  uploadStatusObserver.observe(elements.uploadStatus, {childList: true, subtree: true, characterData: true});
}
for (const kind of ["live", "upload"]) {
  const stage = kind === "live" ? elements.liveMediaStage : elements.uploadMediaStage;
  let drag = null, suppressClick = false, lastTap = null;
  stage.addEventListener("pointerdown", event => {
    if (!stage.classList.contains("is-zoomed") || event.button !== 0 || event.target.closest(".viewer-floating-tools, select, input, video, summary")) return;
    drag = {x: event.clientX, y: event.clientY, lastX: event.clientX, lastY: event.clientY};
    suppressClick = false;
  });
  stage.addEventListener("pointermove", event => {
    if (!drag || !(event.buttons & 1)) return;
    if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 4 && !suppressClick) return;
    suppressClick = true; event.preventDefault();
    viewerFocusContexts[kind] = null;
    if (!stage.hasPointerCapture(event.pointerId)) stage.setPointerCapture(event.pointerId);
    stage.classList.add("is-panning");
    const dx = event.clientX - drag.lastX, dy = event.clientY - drag.lastY;
    viewerTransforms[kind].x += dx; viewerTransforms[kind].y += dy; applyViewerTransform(kind);
    drag.lastX = event.clientX; drag.lastY = event.clientY;
  });
  for (const name of ["pointerup", "pointercancel"]) stage.addEventListener(name, event => {
    drag = null; stage.classList.remove("is-panning");
    if (stage.hasPointerCapture(event.pointerId)) stage.releasePointerCapture(event.pointerId);
    if (name !== "pointerup" || event.pointerType !== "touch" || suppressClick || event.target.closest(".viewer-floating-tools, select, input, video, summary")) return;
    const fish = kind === "upload" && !elements.maskPreviewViewport.classList.contains("hidden")
      ? selectMaskPreviewPoint(event, {ignoreCracks: true}) : event.target.closest(".fish-click-target")?.inspectionFish;
    if (!fish) { lastTap = null; return; }
    const now = performance.now(), identity = String(fishZoomId(fish));
    if (lastTap && lastTap.id === identity && now - lastTap.when < 340 && Math.hypot(event.clientX - lastTap.x, event.clientY - lastTap.y) < 28) {
      event.preventDefault(); lastTouchFishZoom = now; lastTap = null; focusInspectionFish(kind, fish);
    } else lastTap = {id: identity, when: now, x: event.clientX, y: event.clientY};
  });
  stage.addEventListener("click", event => { if (suppressClick) { event.preventDefault(); event.stopImmediatePropagation(); suppressClick = false; } }, true);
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
[elements.fishZoomOriginal, elements.fishZoomAnnotations, elements.fishZoomModel1, elements.fishZoomModel2, elements.fishZoomMask, elements.fishZoomMeasurements, elements.fishZoomCracks, elements.fishZoomBrightness].filter(Boolean).forEach((toggle) => toggle.addEventListener("change", renderFishZoom));
elements.fishZoomViewport.addEventListener("click", selectFishZoomCrackPoint);
elements.fishZoomViewport.addEventListener("wheel", (event) => { event.preventDefault(); fishZoom.scale = Math.max(.5, Math.min(6, fishZoom.scale * (event.deltaY < 0 ? 1.1 : .9))); renderFishZoom(); }, {passive: false});
elements.fishZoomViewport.addEventListener("pointerdown", (event) => { fishZoom.dragging = true; fishZoom.suppressCrackClick = false; fishZoom.pointerStartX = event.clientX; fishZoom.pointerStartY = event.clientY; fishZoom.lastX = event.clientX; fishZoom.lastY = event.clientY; elements.fishZoomViewport.classList.add("is-dragging"); elements.fishZoomViewport.setPointerCapture(event.pointerId); });
elements.fishZoomViewport.addEventListener("pointermove", (event) => { if (!fishZoom.dragging) return; if (Math.hypot(event.clientX - fishZoom.pointerStartX, event.clientY - fishZoom.pointerStartY) > 4) fishZoom.suppressCrackClick = true; fishZoom.panX += event.clientX - fishZoom.lastX; fishZoom.panY += event.clientY - fishZoom.lastY; fishZoom.lastX = event.clientX; fishZoom.lastY = event.clientY; renderFishZoom(); });
elements.fishZoomViewport.addEventListener("pointerup", (event) => { fishZoom.dragging = false; elements.fishZoomViewport.classList.remove("is-dragging"); elements.fishZoomViewport.releasePointerCapture(event.pointerId); });
elements.fishZoomViewport.addEventListener("pointercancel", () => { fishZoom.dragging = false; elements.fishZoomViewport.classList.remove("is-dragging"); });
elements.fishZoomModal.addEventListener("keydown", handleFishZoomKeydown);
function playAnnotatedVideoFrames(frames, filename) {
  let frameIndex = 0;
  elements.uploadImage.src = frames[0];
  uploadAnnotatedSource = frames[0];
  elements.uploadImage.alt = `Annotated video analysis result: ${filename}`;
  elements.uploadImage.classList.remove("hidden");
  uploadFrameTimer = setInterval(() => {
    if (document.hidden || elements.uploadWorkspace.classList.contains("hidden")) return;
    frameIndex = (frameIndex + 1) % frames.length;
    elements.uploadImage.src = frames[frameIndex];
    uploadAnnotatedSource = frames[frameIndex];
    renderFishClickTargets("upload", resultDatasets.upload.rows);
  }, 120);
}
async function waitForVideoAnalysis(jobId, requestVersion, upload) {
  while (requestVersion === uploadRequestVersion && upload === selectedUpload) {
    const response = await fetch(`/api/analyze-video/${encodeURIComponent(jobId)}`, {signal: uploadController?.signal});
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
    if (payload.status !== "complete") {
      updateUploadTimer(`Processing video: ${payload.progress || 0}% (${payload.processed_frames || 0} frames)`);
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
  const requestedSegmentationBackend = "mobilesam_experimental";
  setUploadSelection(upload);
  if (elements.segmentationExperiment) elements.segmentationExperiment.checked = Boolean(requestedSegmentationBackend);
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
      headers: { "Content-Type": upload.type || "application/octet-stream", "X-Filename": upload.name,
        "X-Dataset-Split": $("learning-dataset-split")?.value || "learning_train",
        "X-Capture-Group": $("learning-capture-group")?.value?.trim() || "",
        ...(requestedSegmentationBackend ? {"X-Segmentation-Backend": requestedSegmentationBackend} : {}) },
      body: upload,
      signal: uploadController.signal,
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
    if (requestVersion !== uploadRequestVersion || upload !== selectedUpload) return;
    const analysis = videoUpload ? await waitForVideoAnalysis(payload.job_id, requestVersion, upload) : payload;
    if (!analysis) return;
    if (!videoUpload && typeof rememberMaskPreviewAnalysis === "function") rememberMaskPreviewAnalysis(analysis, upload);
    const maskBackendWarning = requestedSegmentationBackend && Array.isArray(analysis.fish) && analysis.fish.length && !analysis.fish.some(fish => fish.analysis?.segmentation?.backend === requestedSegmentationBackend) ? " Mask generation is unavailable; anatomical grading evidence is retained." : "";
    const isVideo = videoUpload;
    const isPartPreview = analysis.analysis_mode === "part_preview";
    revokeUploadPreview();
    if (isVideo && Array.isArray(analysis.annotated_frames) && analysis.annotated_frames.length) {
      playAnnotatedVideoFrames(analysis.annotated_frames, upload.name);
    } else {
      elements.uploadImage.src = analysis.annotated_image;
      uploadAnnotatedSource = analysis.annotated_image;
      elements.uploadImage.alt = `Annotated analysis result: ${upload.name}`;
      elements.uploadImage.classList.remove("hidden");
    }
    const resultMetadata = {source_name: upload.name, analyzed_at: analysis.analyzed_at || analysis.source_metadata?.analyzed_at || "", analysis_mode: analysis.analysis_mode || "whole_fish", model_info: latestStatus?.model_info, performance: analysis.performance || analysis.source_metadata?.performance || {}, segmentation_backend_requested: requestedSegmentationBackend, video_job_id: isVideo ? payload.job_id : null};
    let fish = isPartPreview ? [] : analysis.fish;
    let normalizationError = null;
    if (!isPartPreview) {
      try { fish = await normalizeInspectionFish(fish, resultMetadata); }
      catch (error) { normalizationError = error instanceof Error ? error.message : "Body width analysis is incomplete; restart the backend and analyze again."; }
    }
    if (requestVersion !== uploadRequestVersion || upload !== selectedUpload) return;
    renderResultsDashboard(fish, {source: "upload", complete: true, scope: `upload:${requestVersion}`, metadata: {...resultMetadata, normalization_error: normalizationError}});
    renderFishClickTargets("upload", fish);
    elements.resultsSource.querySelector('option[value="upload"]').disabled = false;
    resultsFilter = "All"; selectResultsSource("upload"); mountResultsDashboard(true);
    elements.uploadResults.classList.remove("hidden");
    if (!isPartPreview && typeof acceptAutomaticMaskPreview === "function") {
      try { await acceptAutomaticMaskPreview(analysis, upload); }
      catch (error) { if (requestVersion === uploadRequestVersion) { elements.maskPreview?.classList.remove("hidden"); elements.maskPreviewStatus.textContent = `Mask display unavailable: ${error instanceof Error ? error.message : "source image mismatch"}. Grading evidence remains recorded.`; } }
    }
    if (requestVersion !== uploadRequestVersion || upload !== selectedUpload) return;
    const elapsed = uploadElapsedSeconds();
    const verifiedCount = Array.isArray(fish) ? fish.filter(row => globalThis.TambanLearning?.verified(row)).length : 0;
    const learningNote = verifiedCount ? ` · ${verifiedCount} saved grade${verifiedCount === 1 ? "" : "s"} restored` : "";
    const learningWarning = analysis.case_learning_status?.reason ? ` · Review & Teach unavailable: ${analysis.case_learning_status.reason}` : "";
    elements.uploadStatus.textContent = normalizationError || (isPartPreview ? `Part preview: ${analysis.parts_detected || 0} parts; individual fish grading is unavailable.` : `Analysis completed in ${elapsed.toFixed(1)}s${learningNote}${learningWarning}${requestedSegmentationBackend ? segmentationCompletionNote(fish) : ""}${maskBackendWarning}`);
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
    if (globalThis.TambanFeatureMonitor && resultsSource === "upload") globalThis.TambanFeatureMonitor.renderOverview(document.getElementById("feature-monitor"), resultDatasets.upload.rows,
      {source: resultDatasets.upload.metadata.source_name || "Uploaded media", processing: false});
  }
});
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

ensureHistoryVerdictFilter();
if (elements.viewAll) elements.viewAll.addEventListener("click", () => showView("history")); elements.historyFilter.addEventListener("click", () => loadHistory(true)); elements.historySession.addEventListener("change", () => loadHistory(true)); elements.historyPrev.addEventListener("click", () => { if (historyState.page > 1) { historyState.page -= 1; loadHistory(); } }); elements.historyNext.addEventListener("click", () => { if (historyState.page < historyState.totalPages) { historyState.page += 1; loadHistory(); } });
elements.resultsSource.addEventListener("change", () => selectResultsSource(elements.resultsSource.value));
elements.resultsExportCsv.addEventListener("click", exportResultsCsv); elements.resultsExportPdf.addEventListener("click", exportResultsPdf);
$("results-export-research")?.addEventListener("click", () => exportResearchDataset());
$("export-research-button")?.addEventListener("click", () => exportResearchDataset(true));
elements.reviewPrev.addEventListener("click", () => { if (reviewState.page > 1) { reviewState.page -= 1; loadReviewQueue(); } }); elements.reviewNext.addEventListener("click", () => { if (reviewState.page < reviewState.totalPages) { reviewState.page += 1; loadReviewQueue(); } });
elements.settingsButton.addEventListener("click", openSettings); elements.sidebarSettings.addEventListener("click", openSettings); elements.closeSettings.addEventListener("click", closeSettings); elements.openConfidence.addEventListener("click", openSettings); elements.closeCameraCalibration.addEventListener("click", closeCameraCalibration); elements.scrim.addEventListener("click", () => { closeSettings(); closeCameraCalibration(); closeExport(); closePanel(elements.uploadWorkspace); });
elements.exportButton.addEventListener("click", openExport); elements.sidebarExport.addEventListener("click", openExport); elements.closeExport.addEventListener("click", closeExport); elements.cancelExport.addEventListener("click", closeExport);
elements.calibrationMode.addEventListener("change", () => postCameraSettings({ calibration_mode: elements.calibrationMode.checked }));
elements.openCameraControls.addEventListener("click", openCameraCalibration);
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
  const index = Number(elements.cameraDeviceSelect.value);
  if (Number.isInteger(index)) void selectCameraDevice(index);
});
if (elements.liveCameraSelect) elements.liveCameraSelect.addEventListener("change", () => {
  const index = Number(elements.liveCameraSelect.value);
  if (Number.isInteger(index)) void selectCameraDevice(index);
});
elements.slider.addEventListener("input", () => setConfidence(elements.slider.value)); elements.slider.addEventListener("change", () => setConfidence(elements.slider.value, true)); elements.confidenceMinus.addEventListener("click", () => setConfidence(Number(elements.slider.value) - 1, true)); elements.confidencePlus.addEventListener("click", () => setConfidence(Number(elements.slider.value) + 1, true)); elements.resetConfidence.addEventListener("click", () => setConfidence(defaultConfidence * 100, true));
elements.qualitySlider.addEventListener("input", () => setQualityConfidence(elements.qualitySlider.value)); elements.qualitySlider.addEventListener("change", () => setQualityConfidence(elements.qualitySlider.value, true)); elements.qualityConfidenceMinus.addEventListener("click", () => setQualityConfidence(Number(elements.qualitySlider.value) - 1, true)); elements.qualityConfidencePlus.addEventListener("click", () => setQualityConfidence(Number(elements.qualitySlider.value) + 1, true)); elements.resetQualityConfidence.addEventListener("click", () => setQualityConfidence(defaultQualityConfidence * 100, true));
elements.debugRuntimeEnabled.addEventListener("change", () => postRuntimeDiagnostics({ enabled: elements.debugRuntimeEnabled.checked }));
elements.debugPause.addEventListener("click", () => postRuntimeDiagnostics({ paused: !Boolean(latestStatus?.runtime_diagnostics?.paused) }));
Object.entries(overlayControls).forEach(([name, controls]) => controls.filter(Boolean).forEach((control) => control.addEventListener("change", () => setOverlay(name, control.checked))));
function selectedExportRange() { return document.querySelector("input[name=export-range]:checked").value; }
function syncExportRangeControls() {
  const range = selectedExportRange();
  elements.dateRange.classList.toggle("hidden", range !== "custom");
  elements.exportSessionRange.classList.toggle("hidden", range !== "specific_session");
  if (range === "specific_session" && !exportSessionsLoading && (elements.exportSession.disabled || !elements.exportSession.options.length)) void loadExportSessions();
  updateExportSelection();
}
document.querySelectorAll("input[name=export-range]").forEach((input) => input.addEventListener("change", syncExportRangeControls));
function updateExportSelection({ preserveFeedback = false } = {}) {
  const hasFields = $("export-all-evidence").checked || $("export-include-features")?.checked || Boolean(document.querySelector(".export-fields input:checked"));
  const range = selectedExportRange(); const custom = range === "custom"; const specificSession = range === "specific_session";
  const start = elements.exportStartDate.value, end = elements.exportEndDate.value;
  const datesValid = !custom || !start || !end || start <= end;
  const sessionValid = !specificSession || (!exportSessionsLoading && !exportSessionsError && !elements.exportSession.disabled && Boolean(elements.exportSession.value));
  $("confirm-export-button").disabled = exportInFlight || !hasFields || !datesValid || !sessionValid;
  $("export-fields-error").classList.toggle("hidden", hasFields);
  if (!preserveFeedback) $("export-feedback").textContent = !datesValid ? "Start date must be on or before end date."
    : !sessionValid ? (exportSessionsLoading ? "Loading inspection runs…" : exportSessionsError || "Choose an inspection run.") : "";
}
elements.exportForm.addEventListener("change", updateExportSelection);
elements.exportForm.addEventListener("input", updateExportSelection);
elements.exportForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (exportInFlight) return;
  const button = $("confirm-export-button");
  const fields = [...document.querySelectorAll(".export-fields input:checked")].map((input) => input.value);
  if($("export-include-features")?.checked) fields.push(...(globalThis.TambanFeatureMonitor?.exportFieldKeys?.()||[]));
  const completeAnalysis = $("export-all-evidence").checked;
  const invalidSelection = !completeAnalysis && !fields.length;
  $("export-fields-error").classList.toggle("hidden", !invalidSelection);
  if (invalidSelection) return;
  const exportRange = selectedExportRange(); const isCustom = exportRange === "custom"; const specificSession = exportRange === "specific_session";
  if (specificSession && (exportSessionsLoading || exportSessionsError || elements.exportSession.disabled || !elements.exportSession.value)) { updateExportSelection(); return; }
  if (isCustom && elements.exportStartDate.value && elements.exportEndDate.value && elements.exportStartDate.value > elements.exportEndDate.value) { updateExportSelection(); return; }
  const payload = {
    format: document.querySelector("input[name=export-format]:checked").value,
    range: specificSession ? "current_session" : exportRange,
    fields,
    complete_analysis: completeAnalysis,
    start_date: elements.exportStartDate.value || null,
    end_date: elements.exportEndDate.value || null,
  };
  if (specificSession) payload.session_id = elements.exportSession.value;
  button.disabled = true;
  exportInFlight = true;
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
    $("lan-logout").textContent = `Sign out (${data.role})`; $("lan-logout").classList.remove("hidden"); getStatus();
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
    void loadModelSelector();
    getStatus();
  } catch (_) { lanReady = false; setTimeout(initializeLanSecurity, 3000); }
}
window.TambanInspection = {openHistoricalAnalysis: openHistoryAnalysis, showView};
window.TambanSessions?.mount();
globalThis.TambanViewerFeatures?.mount({
  onToggle: async (kind, layer, enabled) => {
    if (kind === "live") {
      if (layer === "texture") {await postSettings({display_settings:{fish_texture:enabled}});return;}
      const toggle = $({cracks: "toggle-damage-overlays", measurements: "toggle-measurement-overlays", brightness: "toggle-fish-brightness"}[layer]);
      if (toggle && toggle.checked !== enabled) toggle.click();
      globalThis.TambanViewerFeatures.update("live", latestStatus?.active_tracks || []); return;
    }
    const control = {cracks: elements.maskPreviewCracks, measurements: elements.maskPreviewMeasurements, brightness: elements.maskPreviewBrightness}[layer];
    if (control) control.checked = enabled;
    if (enabled && !(uploadMaskPreview.image && uploadMaskPreview.file === selectedUpload)) {
      if (uploadMaskPreview.analysisFile !== selectedUpload || !uploadMaskPreview.analysis) throw new Error("Run analysis first to record feature overlays.");
      await acceptAutomaticMaskPreview(uploadMaskPreview.analysis, selectedUpload);
    }
    renderMaskPreview();
  },
  onSelect: (kind, selected) => {
    if (kind === "upload" && elements.maskPreviewFish) elements.maskPreviewFish.value = selected;
    if (selected !== "all") selectInspectionFish(selected, {source: kind});
    if (kind === "upload") renderMaskPreview();
  },
  onRedraw: kind => { if (kind === "upload") renderMaskPreview(); if (fishZoom.image && fishZoom.source === kind) renderFishZoom(); },
  onInspect: (kind, selected) => {
    const rows = kind === "live" ? latestStatus?.active_tracks || [] : resultDatasets.upload.rows;
    const fish = rows.find(f => String(fishZoomId(f)) === selected) || rows[0];
    if (!fish) { globalThis.TambanViewerFeatures.report(kind, "No analyzed fish snapshot is available."); return; }
    const layers = globalThis.TambanViewerFeatures.get(kind);
    void openFishZoom(kind, rows, fish, {layers: {measurements: layers.measurements, cracks: layers.cracks, brightness: layers.brightness}});
  },
});
initializeLanSecurity(); void loadModelSelector(); void loadResultsDashboard(); void loadCameraDevices(); setInterval(getStatus, 900); setInterval(loadResultsDashboard, 2500);
