/* Viewer presentation uses cached inspection evidence and native-frame coordinates. */
(() => {
  "use strict";

  const tabs = ["Overview", "Anatomy", "Geometry", "Surface", "Color", "Texture", "Grading"];
  const features = {model2: "Model 2", size: "Size / H-W", crack: "Cracks", color: "Color", texture: "Texture"};
  const unavailable = "Unavailable";
  const state = new WeakMap();
  const media = elements.uploadWorkspace;
  const viewport = elements.maskPreviewViewport;
  const select = elements.maskPreviewFish;
  const inspector = $("media-evidence-inspector");
  const snapshot = $("media-snapshot");
  const divider = $("media-divider");
  const compare = $("media-compare");
  const texture = $("media-texture");
  const diagnostics = $("media-research");
  const liveFish = $("live-snapshot-fish");
  const liveSnapshot = $("live-inspect-snapshot");
  let mediaEntries = [];
  let mediaSource = null;
  let mediaViewData = null;
  let liveTracks = [];
  let liveTrackKey = "";
  let coverageKey = null;

  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  function number(value, unit = "", digits = 2) {
    return Number.isFinite(value) ? `${Number(value.toFixed(digits))}${unit}` : unavailable;
  }

  function finalSupport(event, grade) {
    if (grade === "Ungraded") return unavailable;
    const value = analysisFor(event).feature_fusion?.final_support ?? eventValue(event, "final_support", "final_score");
    return scoreText(value ?? (grade === "Ungraded" ? null : weightedFinalSupport(event)));
  }

  function facts(parent, rows) {
    const list = node("dl", null, "evidence-facts");
    for (const [label, value] of rows) {
      const row = node("div");
      row.append(node("dt", label), node("dd", value == null || value === "" ? unavailable : value));
      list.append(row);
    }
    parent.append(list);
  }

  function detail(parent, title, build) {
    const container = node("details");
    container.append(node("summary", title));
    container.addEventListener("toggle", () => {
      if (!container.open || container.dataset.loaded) return;
      container.dataset.loaded = "true";
      build(container);
    });
    parent.append(container);
  }

  function connectControl(parent, label, input) {
    if (!input || (viewport.classList.contains("hidden") && parent.closest("#upload-workspace"))) return;
    const button = node("button", label, "button quiet");
    button.type = "button";
    const sync = () => button.setAttribute("aria-pressed", String(input.checked));
    sync();
    button.addEventListener("click", () => {
      input.checked = !input.checked;
      input.dispatchEvent(new Event(input.closest("#fish-zoom-modal") ? "change" : "input", {bubbles: true}));
      sync();
    });
    parent.append(button);
  }

  function overview(parent, event) {
    const analysis = analysisFor(event), usage = analysis.inspection_evidence?.utilization || {};
    const grade = fishZoomGrade(event.decisionRecord || event);
    const heading = node("div", null, "media-evidence-heading");
    heading.append(node("h3", operatorFishLabel(event.decisionRecord || event)));
    const gradeLabel = node("span", grade, "evidence-flag");
    gradeLabel.dataset.grade = grade;
    gradeLabel.style.setProperty("--grade-color", gradeColors[grade] || gradeColors.Ungraded);
    heading.append(gradeLabel);
    parent.append(heading);
    const provisional = globalThis.TambanProvisional?.read(event.decisionRecord || event,grade);
    globalThis.TambanProvisional?.badge(parent,provisional);
    const observed = observedRegions(event);
    const applied = Object.entries(features).filter(([key]) => usage[key]?.applied)
      .map(([key, label]) => `${label} ${scoreText(usage[key].effective_weight)}`);
    const reason = verdictReason(event);
    facts(parent, [
      ...(provisional ? globalThis.TambanProvisional.rows(provisional).slice(1) :
        [["Final support", grade === "Pending" ? unavailable : finalSupport(event, grade)]]),
      ["Inspection status", readableVerdictStatus(verdictStatus(event))],
      ["Required anatomy", analysis.anatomical_verification?.status
        ? titleCase(analysis.anatomical_verification.status.toLowerCase())
        : analysis.required_region_status || unavailable],
      ["Detected anatomy", observed.join(", ") || "No regions recorded"],
      ["Applied evidence", applied.join(" · ") || "See grading evidence"],
    ]);
    const verdict = reason.text || (reason.label && titleCase(reason.label.replaceAll("_", " ").toLowerCase()));
    if (verdict && !provisional) parent.append(node("p", verdict));
    if (manualGrade(event)) detail(parent, "Research provenance", child => {
      facts(child, [["Human-verified grade", manualGrade(event)], ["Original automatic grade", grade]]);
    });
  }

  function geometry(parent, event, entry, source, mode) {
    const analysis = analysisFor(event);
    const recorded = analysis.inspection_evidence?.geometry || {};
    const scope = analysis.scoped_body_geometry || {};
    const old = source ? measurementOverlayEvidence(entry, source) : null;
    const values = recorded.values || {};
    const width = analysis.body_width || {};
    const use = analysis.inspection_evidence?.utilization?.size;
    const scopeName = recorded.measurement_scope || scope.measurement_scope || "";
    const whole = scopeName === "complete_whole_fish";
    const length = values.visible_fish_length_px ?? values.visible_body_length_px
      ?? (recorded.partial ? values.length_px : null)
      ?? scope.raw_measurements?.body_region_length_px ?? scope.raw_measurements?.visible_torso_length_px
      ?? old?.values?.fish_length_px;
    const bodyWidth = values.max_width_px ?? scope.raw_measurements?.body_region_max_width_px
      ?? scope.raw_measurements?.visible_torso_width_p85_px ?? old?.values?.max_body_width_px;
    const partial = recorded.partial ?? (scope.measurement_scope ? scope.complete_anatomical_extent !== true : null);
    const calculated = use?.calculated ?? recorded.calculated ?? (Number.isFinite(length) || Number.isFinite(bodyWidth));
    let status = "Geometry unavailable";
    if (calculated) {
      if (partial === true) status = "Partial geometry available";
      else if (whole) status = "Complete fish geometry";
      else if (scopeName === "complete_anatomical_body") status = "Complete body geometry";
      else status = "Geometry measurements available";
    }
    const applied = use?.applied ?? recorded.applied ?? width.score_contributed;
    const measurementUse = applied === true ? "Measurement applied"
      : calculated ? (use?.excluded || applied === false ? "Measurement excluded" : "Measurement calculated") : "Measurement unavailable";
    const badge = node("span", measurementUse, "evidence-flag");
    badge.dataset.state = applied ? "applied" : "available";
    const heading = node("div", null, "media-evidence-heading");
    heading.append(node("h4", status), badge);
    parent.append(heading);
    facts(parent, [
      ["Visible length", number(length, " px")],
      ["Visible anatomical body length", number(values.visible_body_length_px, " px")],
      ["Complete fish length", number(values.complete_fish_length_px, " px")],
      ["Maximum body width", number(bodyWidth, " px")],
      ["Representative width", number(values.median_width_px ?? old?.values?.representative_body_width_px, " px")],
      ["Height / width", number(values.height_to_width_ratio ?? scope.raw_measurements?.height_to_width_ratio, "", 3)],
      ["Width / height", number(values.width_to_height_ratio ?? old?.values?.relative_width_ratio, "", 3)],
      ["Visible area", number(values.visible_silhouette_area_px ?? values.anatomical_body_area_px ?? scope.raw_measurements?.visible_torso_area_px, " px²", 0)],
      ["Measurement scope", scopeName ? titleCase(scopeName.replaceAll("_", " ")) : recorded.label],
      ["Reliability", Number.isFinite(recorded.measurement_reliability) ? number(recorded.measurement_reliability, "", 3) : old?.status],
      ["Applied weight", applied && Number.isFinite(use?.effective_weight) ? scoreText(use.effective_weight) : unavailable],
    ]);
    const grade = analysis.inspection_evidence?.final_grade || aiFinalGrade(event);
    const contribution = use?.actual_weighted_contribution?.[grade];
    if (applied && Number.isFinite(contribution)) facts(parent, [[`${grade} contribution`, number(contribution * 100, " pts")]]);
    connectControl(parent, "Show measurement lines", mode === "snapshot" ? elements.fishZoomMeasurements : elements.maskPreviewMeasurements);
    const limitations = [...(Array.isArray(recorded.limitations) ? recorded.limitations : []),
      recorded.grading_exclusion_reason || use?.reason, old?.reason].filter(Boolean);
    if (limitations.length || partial) detail(parent, "Measurement limitations", child => {
      for (const note of [...new Set(limitations)]) child.append(node("p", note));
    });
  }

  function surface(parent, event, entry, source, mode) {
    const analysis = analysisFor(event), crack = analysis.inspection_evidence?.crack || {};
    const use = analysis.inspection_evidence?.utilization?.crack || {};
    const saved = analysis.surface_damage || {};
    const local = source ? crackOverlayEvidence(entry, source) : null;
    const openings = crack.body_openings || saved.body_openings;
    const shapes = crack.structure_counts || saved.structure_counts;
    facts(parent, [
      ...(openings ? [["Large dark body patches", openings.status === "unavailable" ? "Unavailable" :
        `${openings.candidates.length} for review · ${openings.candidates.filter(c => c.near_body_margin).length} near a body margin`]] : []),
      ...(shapes ? [["Line shapes", `${shapes.split_like} split-like · ${shapes.line_only} uniform · ${shapes.inconclusive} inconclusive`]] : []),
      ["Suspected crack candidates", crack.accepted_crack_candidate_count ?? saved.suspected_crack_count],
      ["Dark-region candidates", crack.accepted_candidate_count ?? saved.suspected_count],
      ["Uncertain candidates", crack.uncertain_count ?? saved.uncertain_count],
      ["Candidate length", number(crack.total_crack_length_px ?? saved.total_crack_length_px, " px")],
      ["Affected area", number(crack.total_crack_pixel_area ?? saved.crack_area_px, " px²")],
      ["Coverage", number(crack.crack_coverage_percent, "%")],
      ["Grayscale mean", number(crack.grayscale_statistics?.mean, " / 255")],
      ["Reliability", crack.detection_reliability || saved.detection_reliability],
      ["Grade contribution", use.applied ? "Applied" : use.eligible ? "Eligible, excluded" : use.calculated ? "Calculated, excluded" : "No recorded contribution"],
    ]);
    connectControl(parent, "Show crack candidates", mode === "snapshot" ? elements.fishZoomCracks : elements.maskPreviewCracks);
    if (local?.candidates.length && mode === "media") {
      for (const candidate of local.candidates) {
        const button = node("button", `Candidate ${candidate.index + 1}`, "button quiet crack-candidate-button");
        button.type = "button";
        button.addEventListener("click", () => showCrackCandidate(entry, candidate, source));
        parent.append(button);
      }
    }
    const selected = mode === "snapshot" && local?.candidates.find(candidate => candidate.id === fishZoom.selectedCrackId);
    if (selected) facts(parent, [
      ["Selected candidate", `#${selected.index + 1}`],
      ["Original-image position", `x ${number(selected.bbox[0])}, y ${number(selected.bbox[1])}`],
      ["Skeleton extent", number(selected.location?.skeleton_length_px ?? selected.location?.estimated_length_px, " px")],
      ["Candidate width", number(selected.location?.median_width_px, " px")],
      ["Severity", selected.severity || "Unassessed"],
      ["Validation", selected.status],
    ]);
    detail(parent, "Recorded damage and review details", child => {
      facts(child, surfaceDamageRows(event));
      if (use.reason) child.append(node("p", use.reason));
    });
    if (analysis.inspection_evidence?.preview_token) detail(parent, "Adjust experimental crack preview", child => {
      InspectionUI.append(child, event, {open: true, view: openings?.candidates.length ? "openings" : "combined", includeRecorded: false});
    });
  }

  function color(parent, event, entry, source) {
    const analysis = analysisFor(event), colorRecord = analysis.inspection_evidence?.color;
    const colorValues = colorRecord?.values || {}, brightness = analysis.brightness || {}, shine = analysis.oiliness || {};
    facts(parent, [
      ["Mean HSV value", number(brightness.mean_brightness, "%")],
      ["Median HSV value", number(brightness.median_brightness, "%")],
      ["Yellow coverage", number(colorValues.yellow_coverage_percent, "%")],
      ["Brown coverage", number(colorValues.brown_coverage_percent, "%")],
      ["Specular coverage", number(colorValues.specular_coverage_percent, "%")],
      ["Surface shine", number(shine.highlight_fraction_percent, "%")],
      ["Reliability", brightness.measurement_reliability ?? number(colorRecord?.measurement_reliability, "", 3)],
    ]);
    facts(parent, [["Scope", colorRecord?.scope && titleCase(colorRecord.scope.replaceAll("_", " "))]]);
    if (colorRecord?.reason) parent.append(node("p", colorRecord.reason));
    if (source) detail(parent, "Brightness distribution and surface review", child => {
      const report = node("div");
      child.append(report);
      renderSurfaceFeatureMonitor([entry], source, report);
    });
  }

  function textureFacts(parent, event) {
    const record = analysisFor(event).inspection_evidence?.texture;
    const numbers = Object.entries(record?.values || {}).filter(([, value]) => Number.isFinite(value));
    if (numbers.length) {
      facts(parent, numbers.map(([label, value]) => [titleCase(label.replaceAll("_", " ")), number(value, "", 4)]));
      if (record.reason) parent.append(node("p", record.reason));
    } else facts(parent, textureEvidenceRows(event));
  }

  function grading(parent, snapshot) {
    const event = snapshot.decisionRecord || snapshot;
    const analysis = analysisFor(event), evidence = analysis.inspection_evidence || {};
    const usage = evidence.utilization || {}, grade = aiFinalGrade(event), model = model2BestEvidence(event);
    const provisional = globalThis.TambanProvisional?.read(event,grade);
    facts(parent, [["Final automatic grade", grade], ...(provisional ? globalThis.TambanProvisional.rows(provisional)
      : [["Final support", finalSupport(event, grade)]]),
      ["Model 2 evidence", model.grade ? `${model.grade} · ${scoreText(model.score)}` : unavailable]]);
    globalThis.TambanProvisional?.renderAudit?.(parent,event,grade);
    if (Object.keys(usage).length) {
      parent.append(node("h4", "Applied weights and support"));
      facts(parent, Object.entries(features).map(([key, label]) => {
        const row = usage[key];
        if (!row?.applied) return [label, row?.calculated ? "Excluded" : unavailable];
        const contribution = row.actual_weighted_contribution?.[grade];
        return [label, Number.isFinite(contribution)
          ? `${scoreText(row.effective_weight)} weight · ${number(contribution * 100, " pts")}`
          : `${scoreText(row.effective_weight)} weight`];
      }));
    }
    const support = analysis.supporting_feature_fusion?.combined_scores || analysis.feature_fusion?.final_scores || analysis.weighted_scores;
    if (support && Object.keys(support).length) detail(parent, "Competing grade support", child => {
      facts(child, Object.entries(support).filter(([, value]) => Number.isFinite(value)).map(([name, value]) => [name, scoreText(value)]));
    });
    const reason = verdictReason(event);
    if (!provisional && (reason.text || reason.label)) parent.append(node("p", reason.text || reason.label.replaceAll("_", " ")));
    detail(parent, "Eligibility and decision details", child => {
      appendDecisionFusionPanel(child, event);
      if (!child.querySelector(".decision-fusion-panel")) facts(child,
        Object.entries(usage).map(([name, row]) => [features[name] || "Mask support", row.reason || (row.applied ? "Applied" : unavailable)]));
    });
  }

  function showEvidence(container, event, {entry = inspectionFishEvidenceEntry(event), source = null, mode = "media"} = {}) {
    let current = state.get(container);
    if (!current) {
      const tablist = node("div", null, "evidence-tablist");
      tablist.setAttribute("role", "tablist");
      tablist.setAttribute("aria-label", "Evidence categories");
      const panel = node("div", null, "evidence-tabpanel");
      panel.setAttribute("role", "tabpanel");
      panel.id = `${mode}-evidence-panel`;
      panel.tabIndex = 0;
      const buttons = tabs.map(tab => {
        const button = node("button", tab);
        button.type = "button";
        button.id = `${mode}-evidence-${tab.toLowerCase()}`;
        button.setAttribute("role", "tab");
        button.setAttribute("aria-controls", panel.id);
        button.addEventListener("click", () => activate(container, tab));
        tablist.append(button);
        return button;
      });
      current = {active: "Overview", panel, tablist, buttons};
      state.set(container, current);
      container.classList.add("evidence-tabs");
      tablist.addEventListener("keydown", keyboard => {
        const index = tabs.indexOf(current.active);
        const key = keyboard.key;
        const next = key === "Home" ? 0 : key === "End" ? tabs.length - 1
          : key === "ArrowRight" ? (index + 1) % tabs.length
          : key === "ArrowLeft" ? (index + tabs.length - 1) % tabs.length : null;
        if (next == null) return;
        keyboard.preventDefault();
        activate(container, tabs[next]);
        buttons[next].focus();
      });
    }
    if (!container.contains(current.tablist)) container.replaceChildren(current.tablist, current.panel);
    Object.assign(current, {event, entry, source, mode});
    activate(container, current.active);
  }

  function activate(container, tab) {
    const evidence = state.get(container);
    if (!evidence || !container.contains(evidence.tablist)) return;
    const {event, entry, source, mode, buttons, panel} = evidence;
    evidence.active = tab;
    for (const button of buttons) {
      const selected = button.textContent === tab;
      button.tabIndex = selected ? 0 : -1;
      button.setAttribute("aria-selected", String(selected));
      if (selected) panel.setAttribute("aria-labelledby", button.id);
    }
    if (mode === "media") texture.setAttribute("aria-pressed", String(tab === "Texture"));
    panel.replaceChildren();
    if (tab === "Overview") {
      overview(panel, event);
      if (mode === "media" && mediaSource && !source) panel.append(node("p", "Saved observation from another video frame.", "muted"));
    }
    if (tab === "Anatomy") {
      facts(panel, ["Head", "Body", "Tail"].map(region => {
        const part = partFor(event, region);
        return [region, part.present ? `${part.grade || "Observed"} · ${scoreText(part.grade_confidence)}`
          : event.parts?.length ? partEvidenceText(event.parts, region) : partStatus(part)];
      }));
      detail(panel, "Anatomical verification and ownership", child => appendAnatomicalVerificationPanel(child, event));
    }
    if (tab === "Geometry") geometry(panel, event, entry, source, mode);
    if (tab === "Surface") surface(panel, event, entry, source, mode);
    if (tab === "Color") color(panel, event, entry, source);
    if (tab === "Texture") textureFacts(panel, event);
    if (tab === "Grading") grading(panel, event);
  }

  function updateMediaEvidence(entries = [], source = null) {
    mediaEntries = entries;
    mediaSource = source;
    const ids = new Set([...select.options].map(option => option.value));
    for (const saved of resultDatasets.upload.rows) {
      const id = String(fishZoomId(saved));
      if (!ids.has(id)) select.append(Object.assign(node("option", `Fish #${id}`), {value: id}));
    }
    const selected = select.value || "all";
    const entry = entries.find(item => String(item.id) === selected);
    const saved = entry ? entry.decisionRecord :
      resultDatasets.upload.rows.find(record => String(fishZoomId(record)) === selected);
    snapshot.disabled = !entry && (!saved || Boolean(source));
    texture.disabled = !entries.length && !resultDatasets.upload.rows.length;
    const container = elements.maskPreviewEvidence;
    // The selected video track can be graded from a different sample than
    // the displayed pixels. Keep its recorded decision bound to the track.
    const event = entry ? {...saved, id:entry.id, bbox:entry.bbox, parts:entry.parts,
      analysis:{...saved?.analysis,...entry.analysis}, decisionRecord:saved} : saved;
    if (!event || selected === "all") {
      if (container.childElementCount !== 1 || !container.firstElementChild.classList.contains("media-evidence-empty")) {
        container.replaceChildren(node("p", "", "muted media-evidence-empty"));
      }
      const count = resultDatasets.upload.rows.length || entries.length;
      container.firstElementChild.textContent = count ? "Select a fish in the canvas or use the fish picker."
        : mediaViewData ? "No fish detected in this analysis." : "Selected fish evidence appears after analysis.";
      texture.setAttribute("aria-pressed", "false");
      return;
    }
    const current = state.get(container);
    const rawAnalysis = entry?.analysis?.inspection_evidence || entry?.analysis;
    if (current?.saved === saved && current?.rawAnalysis === rawAnalysis && current?.source?.frameId === source?.frameId && container.contains(current.tablist)) return;
    showEvidence(container, event, {entry: entry || inspectionFishEvidenceEntry(event), source: entry ? source : null});
    Object.assign(state.get(container), {saved, rawAnalysis});
  }

  function syncAnalysis(data) {
    mediaViewData = data;
    coverageKey = null;
    $("upload-results-disclosure").classList.toggle("hidden", !data);
    if (!data) $("upload-results-disclosure").open = false;
    const value = select.value;
    const records = resultDatasets.upload.rows;
    select.replaceChildren(Object.assign(node("option", "All fish"), {value: "all"}));
    for (const record of records) select.append(Object.assign(node("option", `Fish #${fishZoomId(record)}`), {value: String(fishZoomId(record))}));
    if ([...select.options].some(option => option.value === value)) select.value = value;
    if (!data) {
      compare.setAttribute("aria-pressed", "false");
      elements.maskPreviewZoom.value = "1";
    }
    elements.surfaceExport?.classList.toggle("hidden", !records.length);
    updateMediaEvidence([]);
  }

  function updateFile(file, url) {
    const fileIcon = $("media-file-icon"), thumbnail = $("media-file-thumbnail"), movie = $("media-video-thumbnail");
    const video = isVideoUpload(file);
    const name = elements.uploadFileName;
    name.textContent = file?.name || "No media selected";
    name.title = file?.name || "";
    $("media-file-meta").textContent = file ? `${video ? "Video" : "Image"} · ${uploadFileSize(file.size)}` : "JPG, PNG, WebP, MP4, MOV or WebM";
    elements.selectUpload.textContent = file ? "Replace media" : "Choose media";
    $("media-remove").classList.toggle("hidden", !file);
    $("media-empty").classList.toggle("hidden", Boolean(file));
    fileIcon.classList.toggle("hidden", Boolean(url));
    thumbnail.classList.toggle("hidden", !url || video);
    movie.classList.toggle("hidden", !url || !video);
    if (url && video) movie.src = url;
    else movie.removeAttribute("src");
    if (url && !video) thumbnail.src = url;
    else thumbnail.removeAttribute("src");
  }

  function fitCanvas() {
    const canvas = elements.maskPreviewCanvas;
    if (viewport.classList.contains("hidden") || !canvas.width || !canvas.height) return;
    const comparison = elements.surfaceComparison;
    const split = comparison.classList.contains("is-comparing");
    const stacked = split && matchMedia("(max-width: 700px)").matches;
    const figureWidth = viewport.clientWidth / (split && !stacked ? 2 : 1);
    const maxHeight = Math.max(32, viewport.clientHeight / (stacked ? 2 : 1) - 32);
    const zoom = Number(elements.maskPreviewZoom.value) || 1;
    const width = Math.max(1, Math.floor(Math.min(figureWidth, maxHeight * canvas.width / canvas.height) * zoom));
    for (const surface of [canvas, elements.crackOriginalCanvas]) surface.style.width = `${width}px`;
    viewport.classList.toggle("is-zoomed", zoom > 1);
    if (zoom === 1) viewport.scrollTo(0, 0);
  }

  function updateCoverage() {
    const current = uploadMaskPreview.data || mediaViewData;
    if (!diagnostics.open || current === coverageKey) return;
    coverageKey = current;
    renderFeatureCoverage(current, mediaSource);
  }

  function openSnapshot() {
    const selected = select.value;
    const entry = mediaEntries.find(item => String(item.id) === selected);
    if (entry) void openMaskPreviewFishZoom(entry);
    else if (!mediaSource) {
      const rows = resultDatasets.upload.rows;
      const fish = rows.find(item => String(fishZoomId(item)) === selected);
      if (fish) void openFishZoom("upload", rows, fish);
    }
  }

  function syncLiveTracks(detections) {
    liveTracks = detections.filter(item => fishZoomBox(item?.bbox));
    const ids = liveTracks.map(item => String(fishZoomId(item)));
    const labels = liveTracks.map(item => operatorFishLabel(item, "live"));
    const key = JSON.stringify([ids, labels]);
    if (key === liveTrackKey) return;
    liveTrackKey = key;
    const selected = liveFish.value;
    liveFish.replaceChildren(...ids.map((value, index) => Object.assign(node("option", labels[index]), {value})));
    if (ids.includes(selected)) liveFish.value = selected;
    if (!ids.length) liveFish.append(node("option", "No fish detected"));
    liveSnapshot.disabled = liveFish.disabled = !ids.length;
  }

  liveSnapshot.addEventListener("click", () => {
    const fish = liveTracks.find(item => String(fishZoomId(item)) === liveFish.value);
    if (!fish) return;
    if (typeof syncResultsSelection === "function") syncResultsSelection("live", liveFish.value);
    void openFishZoom("live", liveTracks, fish);
  });

  compare.addEventListener("click", () => {
    compare.setAttribute("aria-pressed", String(compare.getAttribute("aria-pressed") !== "true"));
    renderMaskPreview();
  });
  $("media-grade-overlay").addEventListener("input", () => {
    renderMaskPreview();
    renderFishClickTargets("upload",resultDatasets.upload.rows);
  });
  texture.addEventListener("click", () => {
    if (select.value === "all" && select.options.length > 1) selectInspectionFish(select.options[1].value);
    updateInspectorVisibility(true);
    activate(elements.maskPreviewEvidence, "Texture");
  });
  snapshot.addEventListener("click", openSnapshot);
  diagnostics.addEventListener("toggle", updateCoverage);
  $("media-remove").addEventListener("click", () => {
    resetUploadWorkspace();
    elements.selectUpload.focus();
  });
  elements.maskPreviewCanvas.addEventListener("dblclick", openSnapshot);

  function updateInspectorVisibility(visible) {
    const button = $("media-inspector-toggle");
    button.setAttribute("aria-expanded", String(visible));
    button.textContent = visible ? "Hide evidence" : "Show evidence";
    inspector.classList.toggle("hidden", !visible);
    divider.classList.toggle("hidden", !visible);
    $("media-body").classList.toggle("is-inspector-hidden", !visible);
    fitCanvas();
  }
  $("media-inspector-toggle").addEventListener("click", event => updateInspectorVisibility(event.currentTarget.getAttribute("aria-expanded") !== "true"));
  function bindFullscreen(panel, button, onChange) {
    const toggle = () => {
      const active = panel.classList.toggle("is-fullscreen");
      button.setAttribute("aria-pressed", String(active));
      button.textContent = active ? "Exit fullscreen" : "Fullscreen";
      onChange(active);
    };
    button.addEventListener("click", toggle);
    panel.addEventListener("keydown", event => {
      if (event.key !== "Escape" || event.defaultPrevented || !panel.classList.contains("is-fullscreen")) return;
      event.preventDefault();
      event.stopPropagation();
      toggle();
      button.focus({preventScroll: true});
    });
  }
  bindFullscreen(media, $("media-fullscreen"), fitCanvas);
  bindFullscreen($("live-inspection-viewer"), $("live-fullscreen-button"), active => {
    document.documentElement.classList.toggle("live-fullscreen-open", active);
    requestAnimationFrame(refreshFishInspectionLayout);
  });
  const resizePanel = width => {
    media.style.setProperty("--inspector-width", `${Math.max(285, Math.min(620, media.clientWidth * .55, width))}px`);
  };
  divider.addEventListener("pointerdown", event => divider.setPointerCapture(event.pointerId));
  divider.addEventListener("pointermove", event => {
    if (!divider.hasPointerCapture(event.pointerId)) return;
    resizePanel(media.getBoundingClientRect().right - event.clientX - 18);
  });
  divider.addEventListener("keydown", event => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    resizePanel(inspector.clientWidth + (event.key === "ArrowLeft" ? 24 : -24));
  });

  let drag = null, suppressClick = false;
  viewport.addEventListener("pointerdown", event => {
    suppressClick = false;
    if (event.button !== 0 || !viewport.classList.contains("is-zoomed") || event.target.tagName !== "CANVAS") return;
    drag = {id: event.pointerId, x: event.clientX, y: event.clientY, left: viewport.scrollLeft, top: viewport.scrollTop};
  });
  viewport.addEventListener("pointermove", event => {
    if (event.pointerId !== drag?.id) return;
    if (!suppressClick && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 5) return;
    if (!suppressClick) viewport.setPointerCapture(event.pointerId);
    suppressClick = true;
    viewport.classList.add("is-dragging");
    viewport.scrollTo(drag.left + drag.x - event.clientX, drag.top + drag.y - event.clientY);
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) viewport.addEventListener(type, () => {
    drag = null;
    viewport.classList.remove("is-dragging");
  });
  for (const type of ["click", "dblclick"]) viewport.addEventListener(type, event => {
    if (suppressClick) { event.preventDefault(); event.stopPropagation(); }
  }, true);
  viewport.addEventListener("wheel", event => {
    if (!event.ctrlKey) return;
    event.preventDefault();
    const zoom = elements.maskPreviewZoom;
    const index = Math.max(0, Math.min(zoom.length - 1, zoom.selectedIndex + (event.deltaY < 0 ? 1 : -1)));
    zoom.selectedIndex = index;
    fitCanvas();
  }, {passive: false});
  if (typeof ResizeObserver === "function") new ResizeObserver(fitCanvas).observe(viewport);
  updateMediaEvidence();

  globalThis.ViewerUI = {showEvidence, updateMediaEvidence, updateFile, syncAnalysis, fitCanvas, updateCoverage,
    syncLiveTracks, showSnapshotSurface: () => activate(elements.fishZoomDetails, "Surface"),
    showMediaSurface() {
      updateInspectorVisibility(true);
      activate(elements.maskPreviewEvidence, "Surface");
    },
    comparing: () => compare.getAttribute("aria-pressed") === "true"};
})();
