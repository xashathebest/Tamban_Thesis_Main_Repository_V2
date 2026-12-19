function setResultsGrade(grade) {
  resultsFilter = grade;
  resultsPageSize = 50;
  $("results-grade-filter").value = grade;
  renderResultsDashboard(null, {renderOnly: true});
}

function renderGradeSummary(rows) {
  const buckets = ["All", ...sessionGradeBuckets];
  const counts = Object.fromEntries(buckets.map(grade => [grade, 0]));
  counts.All = rows.length;
  rows.forEach(event => counts[automaticResultGrade(event)]++);
  const strip = elements.resultsCounts;
  if (!strip.childElementCount) for (const grade of buckets) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "results-count-card";
    button.dataset.resultsFilter = grade;
    button.setAttribute("aria-controls", "results-groups");
    button.style.setProperty("--grade-color", gradeColors[grade] || "var(--accent, #176b58)");
    button.append(Object.assign(document.createElement("small"), {textContent: grade === "All" ? "Total Fish" : grade}), document.createElement("strong"));
    button.addEventListener("click", () => setResultsGrade(grade));
    strip.append(button);
  }
  for (const button of strip.children) {
    const grade = button.dataset.resultsFilter;
    const active = grade === resultsFilter;
    const value = String(counts[grade]);
    if (button.lastElementChild.textContent !== value) button.lastElementChild.textContent = value;
    button.classList.toggle("active", active);
    if (button.getAttribute("aria-pressed") !== String(active)) button.setAttribute("aria-pressed", String(active));
  }
  strip.classList.toggle("hidden", !rows.length);
  return counts;
}

const resultTableEntries = new WeakMap();

function resultTableEntry(event, metadata) {
  const cached = resultTableEntries.get(event);
  if (cached && cached.analyzedAt === metadata.analyzed_at) return cached.entry;
  const tracked = event._active_result === true;
  const provisional = globalThis.TambanProvisional?.read(event);
  const locked = event.grade_locked === true || event.analysis?.grade_lock?.locked === true;
  const grade = tracked && !provisional && !locked ? "" : automaticResultGrade(event);
  const recorded = recordedResultTimestamp(event, metadata);
  const id = String(fishZoomId(event));
  const candidate = event.thumbnail_url ?? event.thumbnail_data_url ?? event.thumbnail;
  const thumbnail = typeof candidate === "string" && /^(?:data:image\/(?:jpeg|png|webp);base64,|\/api\/)/i.test(candidate) ? candidate : "";
  const entry = {event, id, thumbnail, grade, time: recorded ? Date.parse(recorded) : 0,
    name: event.fish_label || `Fish #${id}`,
    anatomy: observedRegions(event).join(", ") || detectedFeatures(event),
    support: weightedFinalSupport(event),
    runtime: formatMs(event.processing_time_ms),
    timestamp: recorded ? formatTime(recorded) : "—",
    status: tracked ? "Tracking" : needsReview(event) ? "Needs review" : grade === "Ungraded" ? "Ungraded" : "Completed"};
  resultTableEntries.set(event, {entry, analyzedAt: metadata.analyzed_at});
  return entry;
}

function syncResultsSelection(source, identity, {reveal = false} = {}) {
  const id = identity == null || identity === "all" ? null : String(identity);
  resultsSelection[source] = id;
  if (source === "live") {
    const picker = $("live-snapshot-fish");
    if (picker && [...picker.options].some(option => option.value === id)) picker.value = id;
    for (const target of elements.liveFishTargets.children) {
      const selected = target.dataset.fishId === id;
      target.classList.toggle("is-result-selected", selected);
      target.setAttribute("aria-pressed", String(selected));
    }
  }
  if (source !== resultsSource) return;
  for (const row of elements.resultsGroups.querySelectorAll("tr[data-inspection-fish-id]")) {
    row.classList.toggle("is-result-selected", row.dataset.inspectionFishId === id);
  }
  if (reveal && id && resultsEvents.some(event => String(fishZoomId(event)) === id) && resultsEvidence?.id !== id) {
    const isVisible = [...elements.resultsGroups.querySelectorAll("tr[data-inspection-fish-id]")].some(row => row.dataset.inspectionFishId === id);
    if (!isVisible) {
      $("results-search").value = "";
      $("results-status-filter").value = "";
      const order = resultTableRows(resultsEvents, resultDatasets[resultsSource].metadata, "All");
      resultsPageSize = Math.max(50, 50 * Math.ceil((1 + order.findIndex(entry => entry.id === id)) / 50));
      resultsFilter = "All";
      $("results-grade-filter").value = "All";
    }
    resultsEvidence = {id};
    renderResultsDashboard(null, {renderOnly: true});
  }
  renderFeatureCounters();
}

function resultTableRows(rows, metadata, grade = resultsFilter) {
  const query = $("results-search").value.trim().toLowerCase();
  const status = $("results-status-filter").value;
  const sort = $("results-sort").value;
  const visible = rows.map(event => resultTableEntry(event, metadata)).filter(entry =>
    (grade === "All" || grade === entry.grade) && (!status || entry.status === status)
    && (!query || `${entry.name} ${entry.id} ${entry.anatomy}`.toLowerCase().includes(query)));
  const gradeOrder = [...sessionGradeBuckets, ""];
  const comparators = {
    latest: (left, right) => right.time - left.time,
    oldest: (left, right) => left.time - right.time,
    id: (left, right) => left.id.localeCompare(right.id, undefined, {numeric: true}),
    grade: (left, right) => gradeOrder.indexOf(left.grade) - gradeOrder.indexOf(right.grade),
    support: (left, right) => (asFraction(right.support) ?? -1) - (asFraction(left.support) ?? -1),
  };
  visible.sort(comparators[sort] || comparators.latest);
  return visible;
}

function showResultEvidence(identity, {expand = false} = {}) {
  if (resultsSource === "upload") selectInspectionFish(identity);
  else syncResultsSelection("live", identity);
  if (expand) {
    resultsEvidence = resultsEvidence?.id === identity ? null : {id: identity};
    renderResultsDashboard(null, {renderOnly: true});
  } else {
    $("media-evidence-inspector")?.scrollIntoView({block: "nearest"});
  }
}

function renderResultRows(visible, total) {
  const container = elements.resultsGroups;
  const focus = container.contains(document.activeElement) ? document.activeElement.dataset.resultAction : null;
  const evidenceRow = container.querySelector(".result-expanded-row");
  container.replaceChildren();
  if (!visible.length) {
    container.append(Object.assign(document.createElement("p"), {className: "operator-empty",
      textContent: total ? "No fish match these filters." : "Fish evidence will appear here after inspection."}));
    return;
  }
  const table = document.createElement("table");
  table.className = "operator-results-table";
  table.setAttribute("aria-label", "Fish inspection results");
  const headers = ["Fish", "Final grade", "Support", "Anatomy", "Status", "Processing", "Timestamp", "Evidence"];
  const heading = table.createTHead().insertRow();
  headers.forEach(label => heading.append(Object.assign(document.createElement("th"), {scope: "col", textContent: label})));
  const body = table.createTBody();
  for (const entry of visible.slice(0, resultsPageSize)) {
    const {event, id, name, thumbnail, grade, support, anatomy, status, runtime, timestamp} = entry;
    const row = body.insertRow();
    row.dataset.inspectionFishId = id;
    row.classList.toggle("is-result-selected", resultsSelection[resultsSource] === id);
    const identifier = row.insertCell();
    if (thumbnail) {
      const image = Object.assign(document.createElement("img"), {src: thumbnail, alt: "", loading: "lazy", decoding: "async"});
      image.addEventListener("error", () => image.remove(), {once: true});
      identifier.append(image);
    }
    identifier.append(Object.assign(document.createElement("strong"), {textContent: name}));
    const chip = Object.assign(document.createElement("span"), {className: "operator-grade-chip", textContent: grade || "Pending"});
    chip.style.setProperty("--grade-color", gradeColors[grade] || gradeColors.Ungraded);
    const verdictCell = row.insertCell();
    verdictCell.append(chip);
    globalThis.TambanProvisional?.badge(verdictCell, globalThis.TambanProvisional.read(event,grade));
    for (const value of [scoreText(support), anatomy, status, runtime, timestamp]) row.insertCell().textContent = value;
    const actions = row.insertCell();
    const view = Object.assign(document.createElement("button"), {type: "button", className: "text-button", textContent: "View evidence"});
    view.dataset.resultAction = `view:${id}`;
    view.setAttribute("aria-label", `View evidence for ${name}`);
    view.addEventListener("click", () => showResultEvidence(id, {expand: resultsSource === "live"}));
    actions.append(view);
    let disclosure = view;
    if (resultsSource === "upload") {
      disclosure = Object.assign(document.createElement("button"), {type: "button", className: "text-button result-details-link", textContent: "Details"});
      disclosure.dataset.resultAction = `details:${id}`;
      disclosure.setAttribute("aria-label", `Expand recorded details for ${name}`);
      disclosure.addEventListener("click", () => showResultEvidence(id, {expand: true}));
      actions.append(disclosure);
    }
    const expanded = resultsEvidence?.id === id;
    disclosure.setAttribute("aria-expanded", String(expanded));
    if (expanded) {
      const key = resultIdentity(event, resultDatasets[resultsSource].scope);
      if (evidenceRow?.dataset.key === key && evidenceRow.inspectionEvent === event) body.append(evidenceRow);
      else {
        const expandedRow = body.insertRow();
        expandedRow.className = "result-expanded-row";
        expandedRow.dataset.key = key;
        expandedRow.inspectionEvent = event;
        const cell = expandedRow.insertCell();
        cell.colSpan = headers.length;
        appendResultCard(cell, event).open = true;
      }
    }
  }
  const scroll = Object.assign(document.createElement("div"), {className: "operator-table-scroll"});
  scroll.append(table);
  container.append(scroll);
  if (visible.length > resultsPageSize) {
    const next = Math.min(50, visible.length - resultsPageSize);
    const more = Object.assign(document.createElement("button"), {type: "button", className: "button quiet result-load-more",
      textContent: `Show ${next} more fish`});
    more.addEventListener("click", () => { resultsPageSize += next; renderResultsDashboard(null, {renderOnly: true}); });
    container.append(more);
  }
  if (focus) [...container.querySelectorAll("[data-result-action]")].find(button => button.dataset.resultAction === focus)?.focus({preventScroll: true});
}
