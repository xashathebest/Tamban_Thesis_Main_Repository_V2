const sessionDisplayStep = 40;
const savedHistory = {sessions: [], currentId: null, active: false, controller: null, revision: null, limit: sessionDisplayStep};
const savedAnalytics = {controller: null, data: null};
const savedFeatureLabels = {
  model2: "Model 2", size: "Size / H-W ratio", crack: "Crack detection",
  color: "Color / HSV", texture: "Texture", mobilesam: "MobileSAM mask support",
};

function reportElement(tag, text, className) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function reportDate(value) {
  if (value == null || value === "") return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function reportDateLabel(date) {
  return date?.toLocaleDateString([], {month: "short", day: "numeric", year: "numeric"}) || "Date unavailable";
}

function sessionDateValue(date) {
  if (!date) return "";
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].map((value) => String(value).padStart(2, "0")).join("-");
}

function sessionDuration(start, end) {
  if (!start || !end || end < start) return "";
  const seconds = Math.floor((end - start) / 1000);
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);
  if (hours) return `${hours}h ${minutes % 60}m`;
  return minutes ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
}

function selectHistorySession(id) {
  window.Station?.selectRun(id);
  elements.historySession.value = id || "";
  renderHistorySessions();
  void loadHistory(true);
}

function showFilterCount(element, values) {
  const count = values.filter(Boolean).length;
  element.textContent = count ? `(${count} set)` : "";
}

function updateHistoryFilterCount() {
  showFilterCount($("history-record-filter-count"), [
    elements.historyFeature.value, elements.historyConfidence.value, elements.historyVerdict.value,
  ]);
}

function renderHistorySessions() {
  const list = $("history-session-list");
  const selected = elements.historySession.value;
  const query = $("history-session-search").value.trim().toLocaleLowerCase();
  const date = $("history-session-date").value;
  const includeEmpty = $("history-session-empty-toggle").checked;
  showFilterCount($("history-session-filter-count"), [date, includeEmpty]);
  const visible = savedHistory.sessions.filter((session) => {
    const started = reportDate(session.started_at);
    if (!includeEmpty && session.fish_count === 0) return false;
    if (date && sessionDateValue(started) !== date) return false;
    const day = sessionDateValue(started);
    if ($("history-from").value && day < $("history-from").value || $("history-to").value && day > $("history-to").value) return false;
    return !query || `${session.operator?.name || ""} ${session.operator?.batch || ""} ${session.session_id} ${reportDateLabel(started)} ${sessionDateValue(started)}`.toLocaleLowerCase().includes(query);
  });
  if ($("history-order").value === "oldest") visible.reverse();
  const focusedSession = list.contains(document.activeElement) ? document.activeElement.dataset.sessionId : null;
  let restoreFocus = null;
  const rows = visible.slice(0, savedHistory.limit).map((session) => {
    const start = reportDate(session.started_at);
    const end = reportDate(session.ended_at);
    const active = savedHistory.active && session.session_id === savedHistory.currentId;
    const duration = sessionDuration(start, end || (active ? new Date() : null));
    const state = active ? "Active" : end ? "Completed" : "Open";
    const count = finiteNumber(session.fish_count);
    const button = reportElement("button", null, "history-session-item");
    button.type = "button";
    button.dataset.sessionId = session.session_id;
    button.title = session.session_id;
    if (session.session_id === selected) button.setAttribute("aria-current", "true");
    if (session.session_id === focusedSession) restoreFocus = button;
    const top = reportElement("span", null, "history-session-top");
    top.append(reportElement("strong", session.operator?.name || reportDateLabel(start)), reportElement("small", state));
    const meta = reportElement("span", null, "history-session-meta");
    const times = [start && formatTime(session.started_at), end && formatTime(session.ended_at)].filter(Boolean).join(" – ");
    meta.append(reportElement("span", [times, duration].filter(Boolean).join(" · ") || "Timing unavailable"),
      reportElement("span", count == null ? "Fish count unavailable" : `${count.toLocaleString()} fish`));
    button.append(top, meta);
    window.Station?.sessionCard(button,session);
    button.addEventListener("click", () => selectHistorySession(session.session_id));
    const item = reportElement("li");
    item.append(button);
    return item;
  });
  list.replaceChildren(...rows);
  $("history-more-sessions").classList.toggle("hidden", visible.length <= savedHistory.limit);
  restoreFocus?.focus({preventScroll: true});
  $("history-session-status").textContent = rows.length
    ? ""
    : query || date ? "No sessions match these filters."
      : savedHistory.sessions.length ? "No sessions with completed fish." : "No saved sessions yet.";
  const session = savedHistory.sessions.find((item) => item.session_id === selected);
  const fishCount = finiteNumber(session?.fish_count);
  $("history-session-selection").textContent = session
    ? [reportDateLabel(reportDate(session.started_at)), formatTime(session.started_at), fishCount == null ? "" : `${fishCount.toLocaleString()} completed`].filter(Boolean).join(" · ")
    : "Latest run";
  window.Station?.sessionHeader(session);
  $("history-export-pdf").disabled = !session || fishCount === 0;
}

async function loadHistorySessions(revision = analyticsVersion(latestStatus)) {
  if (savedHistory.controller) return;
  const controller = new AbortController();
  savedHistory.controller = controller;
  try {
    const response = await fetch("/api/sessions?limit=1000&include_fish_counts=true", {signal: controller.signal});
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Sessions unavailable.");
    if (selectedView !== "history") return;
    savedHistory.sessions = Array.isArray(data.items) ? data.items : [];
    savedHistory.currentId = data.current_session_id;
    savedHistory.active = data.active;
    savedHistory.revision = revision;
    const selected = elements.historySession.value;
    if (!window.Station?.allRuns && !savedHistory.sessions.some((session) => session.session_id === selected)) {
      const preferred = savedHistory.sessions.find((session) => session.fish_count !== 0);
      elements.historySession.value = preferred?.session_id || "";
    }
    renderHistorySessions();
    if (selected !== elements.historySession.value) void loadHistory(true);
  } catch (error) {
    if (error.name !== "AbortError" && selectedView === "history") {
      $("history-session-status").textContent = error.message || "Sessions unavailable.";
      savedHistory.revision = revision;
    }
  } finally {
    if (savedHistory.controller === controller) savedHistory.controller = null;
  }
}

function savedFishThumbnail(event) {
  const segmentation = event.analysis?.segmentation;
  const url = event.thumbnail || event.thumbnail_url || event.analysis?.thumbnail || segmentation?.mask_overlay?.source_preview_image || segmentation?.source_preview_image;
  if (typeof url !== "string" || !/^data:image\/(jpeg|png|webp);base64,/.test(url)) return null;
  const image = reportElement("img", null, "history-fish-thumbnail");
  image.alt = "";
  image.loading = "lazy";
  image.decoding = "async";
  image.src = url;
  return image;
}

function renderHistoryRows(rows) {
  const key = JSON.stringify(rows);
  if (historyRowsKey === key) return;
  historyRowsKey = key;
  const records = rows.map((event) => {
    const row = document.createElement("tr");
    const identity = fishHistoryCell(event);
    const evidence = identity.firstElementChild;
    evidence.classList.add("history-evidence-button", "history-fish-id");
    evidence.setAttribute("aria-label", `View evidence for ${evidence.textContent}`);
    window.Station?.selection(identity,event);
    const image = savedFishThumbnail(event);
    if (image) evidence.prepend(image);
    const grade = aiFinalGrade(event);
    const gradeCell = historyCell(null, "grade-cell");
    gradeCell.style.setProperty("--grade-color", gradeColors[grade] || gradeColors.Ungraded);
    gradeCell.replaceChildren(reportElement("span", grade, "history-verdict-chip"));
    globalThis.TambanProvisional?.badge(gradeCell,globalThis.TambanProvisional.read(event,grade));
    const anatomy = observedRegions(event);
    const time = reportDate(event.timestamp);
    const timestamp = historyCell(time ? formatTime(event.timestamp) : null);
    if (time) timestamp.title = time.toLocaleString();
    row.append(identity, gradeCell, historyCell(scoreText(weightedFinalSupport(event))),
      historyCell(anatomy.length ? anatomy.join(" · ") : "Unavailable"), timestamp);
    return row;
  });
  elements.historyBody.replaceChildren(...records);
  labelHistoryRows(elements.historyBody);
}

function renderHistoryPage(rows) {
  updateHistoryFilterCount();
  const filtered = [elements.historySearch, elements.historyGrade, elements.historyFeature, elements.historyConfidence, elements.historyVerdict]
    .some((control) => control.value.trim());
  const empty = rows.length === 0;
  elements.historyEmpty.textContent = filtered
    ? "No inspection records match these filters."
    : "Completed inspections will appear here.";
  elements.historyEmpty.classList.toggle("hidden", !empty);
  elements.historyWrap.classList.toggle("hidden", empty);
  $("history-pagination").classList.toggle("hidden", historyState.totalPages <= 1);
  renderHistoryRows(rows);
}

function openHistoryExport() {
  $("history-export-menu").open = false;
  const id = elements.historySession.value;
  const range = id ? "specific_session" : "current_session";
  document.querySelector(`input[name="export-range"][value="${range}"]`).checked = true;
  void loadExportSessions(id);
  syncExportRangeControls();
  openPanel(elements.exportModal);
}

async function exportHistorySessionPdf() {
  const id = elements.historySession.value;
  if (!id) return;
  const status = $("history-export-status");
  $("history-export-menu").open = false;
  status.classList.remove("hidden");
  const report = window.open("", "_blank");
  if (!report) {
    status.textContent = "Allow pop-ups to print the session PDF.";
    return;
  }
  status.textContent = "Preparing session PDF…";
  try {
    const events = new Map();
    const pageQuery = new URLSearchParams({session_id: id, page: "1", page_size: "100"});
    let pages = 1;
    let total = 0;
    for (let page = 1; page <= pages; page += 1) {
      if (report.closed) break;
      pageQuery.set("page", String(page));
      const response = await fetch(`/api/history?${pageQuery}`);
      const data = await response.json();
      if (!response.ok || data.session_id !== id) throw new Error(data.detail || "Session records unavailable.");
      if (page === 1) {
        pages = Number(data.total_pages) || 1;
        total = Number(data.total) || 0;
      } else if (Number(data.total) !== total) {
        throw new Error("Session changed while preparing the report. Retry the export.");
      }
      for (const event of data.items || []) events.set(event.track_id, event);
    }
    if (!report.closed && !events.size) throw new Error("No completed fish in this session.");
    if (!report.closed) {
      if (events.size !== total) throw new Error("Session changed while preparing the report. Retry the export.");
      report.document.write(resultReportHtml([...events.values()], {
        metadata: {source_name: `Inspection session ${id}`, session_id: id}, filter: "All", gradeFor: automaticResultGrade,
      }));
      report.document.close();
      report.focus();
      setTimeout(() => { if (!report.closed) report.print(); }, 250);
    }
    status.textContent = "";
    status.classList.add("hidden");
  } catch (error) {
    report.close();
    status.textContent = error.message || "Session PDF unavailable.";
  }
}

function appendMetricRow(container, label, fraction, value) {
  const row = reportElement("div", null, "bar-row");
  const track = reportElement("i");
  track.setAttribute("aria-hidden", "true");
  track.style.setProperty("--bar-width", `${Math.max(0, Math.min(100, fraction * 100))}%`);
  row.append(reportElement("span", label), track, reportElement("b", value));
  container.append(row);
}

function savedTrend(analytics) {
  return (analytics.throughput || []).flatMap((sample) => {
    const date = reportDate(sample.timestamp);
    return date ? [{date, grade: sample.grade, latency: finiteNumber(sample.processing_ms)}] : [];
  }).sort((a, b) => a.date - b.date);
}

function trendDateLabel(date, duration) {
  if (duration >= 24 * 60 * 60 * 1000) return reportDateLabel(date);
  return date.toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"});
}

function renderInspectionTrend(points, total) {
  const plot = $("throughput-chart");
  plot.replaceChildren();
  if (!points.length) {
    $("throughput-caption").textContent = "Completion timestamps unavailable.";
    $("analytics-rate").textContent = "Operating throughput unavailable for this period.";
    return;
  }
  const start = points[0].date;
  const end = points.at(-1).date;
  const duration = end - start;
  const canShowGrades = points.every(({grade}) => sessionGradeBuckets.includes(grade));
  const labels = canShowGrades ? sessionGradeBuckets : ["Inspected"];
  const binCount = duration ? Math.min(12, Math.max(2, Math.ceil(Math.sqrt(points.length)))) : 1;
  const bins = Array.from({length: binCount}, () => ({total: 0, grades: {}}));
  for (const point of points) {
    const grade = canShowGrades ? point.grade : labels[0];
    const index = duration ? Math.min(binCount - 1, Math.floor((point.date - start) * binCount / duration)) : 0;
    bins[index].total += 1;
    bins[index].grades[grade] = (bins[index].grades[grade] || 0) + 1;
  }
  const max = Math.max(1, ...bins.map((bin) => bin.total));
  const graphic = reportElement("div", null, "analytics-stack-chart");
  graphic.setAttribute("role", "img");
  const details = reportElement("details", null, "analytics-chart-data");
  details.append(reportElement("summary", "View period counts"));
  const list = reportElement("ul");
  const axis = reportElement("div", null, "analytics-stack-axis");
  axis.append(reportElement("span", max), reportElement("span", "0"));
  const bars = reportElement("div", null, "analytics-stack-plot");
  bins.forEach((bin, index) => {
    const bar = reportElement("div", null, "analytics-stack-bar");
    const binStart = new Date(start.getTime() + duration * index / binCount);
    const count = labels.filter((name) => bin.grades[name]).map((name) => `${name} ${bin.grades[name]}`).join(", ");
    const title = `${trendDateLabel(binStart, duration)} · ${bin.total} fish${count && canShowGrades ? ` · ${count}` : ""}`;
    bar.title = title;
    list.append(reportElement("li", title));
    bar.style.setProperty("--stack-height", `${bin.total / max * 100}%`);
    labels.filter((name) => bin.grades[name]).forEach((name) => {
      const segment = reportElement("span");
      segment.style.setProperty("--stack-count", bin.grades[name]);
      segment.style.setProperty("--stack-color", gradeColors[name] || "var(--success)");
      bar.append(segment);
    });
    bars.append(bar);
  });
  const startLabel = trendDateLabel(start, duration);
  const endLabel = trendDateLabel(end, duration);
  const dates = reportElement("div", null, "analytics-stack-dates");
  dates.append(reportElement("span", startLabel));
  if (endLabel !== startLabel) dates.append(reportElement("span", endLabel));
  graphic.setAttribute("aria-label", `${points.length} recorded fish from ${startLabel} to ${endLabel}`);
  graphic.append(axis, bars, dates);
  details.append(list);
  plot.append(graphic, details);
  $("throughput-caption").textContent = [`${points.length.toLocaleString()} of ${total.toLocaleString()} records`, canShowGrades ? "Stacked by grade" : ""].filter(Boolean).join(" · ");
  $("analytics-rate").textContent = "Operating throughput unavailable for this period.";
}

function renderLatencyTrend(points) {
  const card = $("analytics-latency-chart");
  card.replaceChildren();
  const samples = points.filter(({latency}) => latency != null && latency >= 0);
  if (!samples.length) {
    card.textContent = "No timestamped latency measurements.";
    return;
  }
  const start = samples[0].date;
  const duration = samples.at(-1).date - start;
  const max = Math.max(...samples.map(({latency}) => latency));
  const min = Math.min(...samples.map(({latency}) => latency));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.classList.add("analytics-sparkline");
  svg.setAttribute("viewBox", "0 0 300 100");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Recorded processing latency from ${formatMs(samples[0].latency)} at the first sample to ${formatMs(samples.at(-1).latency)} at the last sample`);
  const element = (tag, attributes) => {
    const node = document.createElementNS(svg.namespaceURI, tag);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
    return node;
  };
  svg.append(element("line", {x1: 1, y1: 96, x2: 299, y2: 96}));
  const coordinates = samples.map(({date, latency}, index) => [
    3 + (duration ? (date - start) / duration : index / Math.max(1, samples.length - 1)) * 294,
    94 - latency / Math.max(1, max) * 88,
  ]);
  svg.append(element("polyline", {points: coordinates.map(([x, y]) => `${x},${y}`).join(" ")}));
  if (samples.length === 1) svg.append(element("circle", {cx: coordinates[0][0], cy: coordinates[0][1], r: 3}));
  const notes = reportElement("div", null, "analytics-latency-dates");
  notes.append(reportElement("span", trendDateLabel(start, duration)));
  if (duration > 0) notes.append(reportElement("span", trendDateLabel(samples.at(-1).date, duration)));
  card.append(reportElement("p", `${samples.length} recorded · ${formatMs(min)}${max !== min ? ` to ${formatMs(max)}` : ""}`, "muted"), svg, notes);
}

function renderAnalyticsResearch() {
  const analytics = savedAnalytics.data;
  const grid = $("analytics-research-grid");
  grid.replaceChildren();
  if (!analytics || !$("analytics-research").open) return;
  const reviewed = finiteNumber(analytics.manual_reviewed);
  $("analytics-provenance").textContent = [
    reviewed == null ? "Review count unavailable." : `${reviewed.toLocaleString()} operator-reviewed records.`,
    "Operator reviews and learning-assisted annotation retain their own provenance. Grading accuracy requires verified reference labels.",
  ].join(" ");
  const card = (title) => {
    const wrapper = reportElement("article", null, "chart-card surface");
    const rows = reportElement("div", null, "bar-chart");
    wrapper.append(reportElement("h3", title), rows);
    grid.append(wrapper);
    return rows;
  };
  const quality = card("Average part support");
  ["Body", "Head", "Tail"].forEach((region) => {
    const score = finiteNumber(analytics.average_part_quality_scores?.[region]);
    appendMetricRow(quality, region, (score || 0) / 100, formatPercent(score));
  });
  const color = card("Color measurements");
  const hues = (analytics.color_trend || []).slice(-6);
  if (!hues.length) color.textContent = "No recorded HSV samples.";
  hues.forEach((sample) => appendMetricRow(color, formatTime(sample.timestamp),
    Number(sample.mean_hue_deg || 0) / 360, `${Number(sample.mean_hue_deg).toFixed(1)}° · ${formatPercent(sample.yellow_ratio_proxy)}`));
  const timings = card("Conveyor decision timing");
  const average = finiteNumber(analytics.average_first_detection_to_decision_ms);
  const counts = analytics.decision_deadline_status_counts || {};
  const deadlineTotal = Number(counts.met || 0) + Number(counts.missed || 0);
  timings.append(reportElement("p", average == null ? "Decision latency unavailable." : `Average decision latency ${formatMs(average)}`));
  if (deadlineTotal) {
    appendMetricRow(timings, "Deadline met", Number(counts.met || 0) / deadlineTotal, String(counts.met || 0));
    appendMetricRow(timings, "Deadline missed", Number(counts.missed || 0) / deadlineTotal, String(counts.missed || 0));
  }
  if (counts.not_configured) timings.append(reportElement("p", `${counts.not_configured} without a configured deadline`));
  if (analytics.decision_timing_scope) timings.append(reportElement("small", analytics.decision_timing_scope));
  const coverage = card("Observed or measured evidence");
  Object.entries(analytics.feature_counts || {}).filter(([, item]) => item.available).forEach(([name, item]) => {
    appendMetricRow(coverage, name, item.count / Math.max(1, item.total), `${item.count} / ${item.total}`);
  });
  const support = card("Average model support");
  for (const [label, value] of [["Detection", analytics.average_detection_confidence], ["Final grade", analytics.average_grade_confidence]]) {
    appendMetricRow(support, label, Number(value || 0) / 100, formatPercent(value));
  }
}

function renderSavedAnalytics(analytics) {
  const hasData = Boolean(analytics.has_data);
  $("analytics-content").classList.toggle("hidden", !hasData);
  $("analytics-empty").classList.toggle("hidden", hasData);
  if (!hasData) {
    $("analytics-empty").textContent = "Completed inspections will appear here.";
    return;
  }
  const counts = analytics.grade_distribution || {};
  const total = sessionGradeBuckets.reduce((sum, grade) => sum + Number(counts[grade] || 0), 0);
  const automatic = finiteNumber(analytics.automatically_graded);
  $("analytics-total").textContent = total.toLocaleString();
  $("analytics-coverage").textContent = automatic == null || !total ? "Unavailable" : formatPercent(automatic * 100 / total);
  $("analytics-coverage-copy").textContent = automatic == null ? "" : `${automatic.toLocaleString()} automatically graded of ${total.toLocaleString()}`;
  const latency = finiteNumber(analytics.average_processing_time_ms);
  $("analytics-latency").textContent = latency == null ? "Unavailable" : formatMs(latency);
  $("grade-total").textContent = total.toLocaleString();
  const segments = [];
  let offset = 0;
  $("grade-legend").replaceChildren(...sessionGradeBuckets.map((name) => {
    const amount = Number(counts[name] || 0);
    const color = gradeColors[name];
    if (amount && total) {
      const end = offset + amount * 100 / total;
      segments.push(`${color} ${offset}% ${end}%`);
      offset = end;
    }
    const row = reportElement("div", null, "legend-row");
    row.style.setProperty("--legend-color", color);
    row.append(reportElement("span", name), reportElement("b", amount.toLocaleString()));
    return row;
  }));
  $("grade-donut").style.background = segments.length ? `conic-gradient(${segments.join(", ")})` : "";
  const utilization = analytics.feature_utilization || {};
  const recorded = finiteNumber(utilization.recorded_fish) || 0;
  const feature = $("feature-chart");
  feature.replaceChildren();
  $("analytics-utilization-copy").textContent = recorded ? `Applied evidence across ${recorded.toLocaleString()} fish with utilization records` : "Feature use was not recorded for this period.";
  if (recorded) Object.entries(savedFeatureLabels).forEach(([key, label]) => {
    const applied = Number(utilization.applied?.[key] || 0);
    appendMetricRow(feature, label, applied / recorded, `${applied} / ${recorded}`);
  });
  const reasons = $("ungraded-reasons");
  reasons.replaceChildren();
  const sortedReasons = Object.entries(analytics.ungraded_reasons || {}).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  if (!sortedReasons.length) reasons.textContent = "No Ungraded reasons recorded.";
  sortedReasons.forEach(([key, count]) => {
    const row = reportElement("div", null, "legend-row");
    const reason = key.replace(/^UG_/, "").replaceAll("_", " ").toLowerCase();
    row.title = key;
    row.append(reportElement("span", reason.charAt(0).toUpperCase() + reason.slice(1)), reportElement("b", count));
    reasons.append(row);
  });
  const points = savedTrend(analytics);
  renderInspectionTrend(points, total);
  renderLatencyTrend(points);
  renderAnalyticsResearch();
}

async function loadSavedAnalytics() {
  const panel = $("analytics-section");
  const feedback = $("analytics-feedback");
  savedAnalytics.controller?.abort();
  const controller = new AbortController();
  savedAnalytics.controller = controller;
  const query = new URLSearchParams({range_name: $("analytics-range").value});
  panel.setAttribute("aria-busy", "true");
  feedback.textContent = "Loading saved inspections…";
  try {
    const response = await fetch(`/api/analytics?${query}`, {cache: "no-store", signal: controller.signal});
    const data = await response.json();
    if (controller !== savedAnalytics.controller || selectedView !== "analytics") return;
    if (!response.ok) throw new Error(data.detail || "Analytics unavailable.");
    savedAnalytics.data = data;
    renderSavedAnalytics(data);
    feedback.textContent = "";
  } catch (error) {
    if (error.name !== "AbortError" && controller === savedAnalytics.controller && selectedView === "analytics") {
      $("analytics-content").classList.add("hidden");
      $("analytics-empty").classList.remove("hidden");
      $("analytics-empty").textContent = error.message || "Analytics unavailable.";
      feedback.textContent = "";
    }
  } finally {
    if (controller === savedAnalytics.controller) {
      savedAnalytics.controller = null;
      panel.removeAttribute("aria-busy");
    }
  }
}

function bindHistoryAnalytics() {
  const form = $("history-filters");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void loadHistory(true);
  });
  form.addEventListener("input", updateHistoryFilterCount);
  form.addEventListener("invalid", (event) => {
    const filters = event.target.closest("details");
    if (filters) filters.open = true;
  }, true);
  const filterSessions = () => {
    savedHistory.limit = sessionDisplayStep;
    renderHistorySessions();
  };
  $("history-session-search").addEventListener("input", filterSessions);
  $("history-session-date").addEventListener("change", filterSessions);
  $("history-more-sessions").addEventListener("click", () => {
    const firstNewRow = $("history-session-list").children.length;
    savedHistory.limit += sessionDisplayStep;
    renderHistorySessions();
    $("history-session-list").children[firstNewRow]?.querySelector("button")?.focus();
  });
  $("history-session-empty-toggle").addEventListener("change", (event) => {
    const selected = savedHistory.sessions.find((session) => session.session_id === elements.historySession.value);
    if (!event.target.checked && selected?.fish_count === 0) {
      selectHistorySession(savedHistory.sessions.find((session) => session.fish_count !== 0)?.session_id);
    } else renderHistorySessions();
  });
  $("history-export-data").addEventListener("click", openHistoryExport);
  $("history-export-pdf").addEventListener("click", exportHistorySessionPdf);
  $("analytics-range").addEventListener("change", loadSavedAnalytics);
  $("analytics-refresh").addEventListener("click", loadSavedAnalytics);
  $("analytics-research").addEventListener("toggle", renderAnalyticsResearch);
  $("analytics-review").addEventListener("click", () => navigateWorkspaceView("review"));
}
