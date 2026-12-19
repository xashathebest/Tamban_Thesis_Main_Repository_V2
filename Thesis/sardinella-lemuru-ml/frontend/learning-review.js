/* Annotator-confirmed corrections for Analyze Media. Original AI fields stay intact. */
(() => {
  "use strict";
  const grades = ["Class A", "Class B", "Class C", "Rejected"];
  const record = fish => fish?.learning || null;
  const verified = fish => {
    const item = record(fish), review = item?.case?.review;
    return review?.verification_status === "verified" && review.grade === item?.human_verified_grade
      && !item.case.excluded && !item.case.deleted && grades.includes(item.human_verified_grade) ? item.human_verified_grade : null;
  };
  const el = (tag, text, className) => Object.assign(document.createElement(tag), {textContent: text || "", ...(className ? {className} : {})});
  async function api(url, options = {}) {
    const response = await fetch(url, {cache: "no-store", ...options});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "The correction could not be saved.");
    return data;
  }
  function label(parent, text, input) {
    const field = el("label", "", "teach-field"); field.append(el("span", text), input); parent.append(field); return input;
  }
  function input(value = "", required = false) { return Object.assign(el("input"), {type: "text", value, required, maxLength: 1000}); }
  function choice(values, value) {
    const select = el("select");
    for (const text of values) select.append(Object.assign(el("option", text), {value: text}));
    select.value = value; return select;
  }
  function check(parent, text, checked = false) {
    const box = Object.assign(el("input"), {type: "checkbox", checked});
    const field = el("label", "", "teach-check"); field.append(box, el("span", text)); parent.append(field); return box;
  }
  async function open(fish, refresh) {
    const item = record(fish);
    if (!item?.observation_id) return;
    const reviewObservationId = item.review_observation_id || item.observation_id;
    const dialog = el("dialog", "", "teach-dialog"); dialog.setAttribute("aria-label", "Review & Teach fish grade");
    const close = el("button", "Close", "button quiet"); close.type = "button"; close.addEventListener("click", () => dialog.close());
    dialog.append(close, el("h2", `Review & Teach · Fish #${fish.track_id ?? fish.id ?? ""}`),
      el("p", "Save a Human-Verified Grade. Your review is retained on rerun alongside the Original AI Grade."));
    const feedback = el("p", "Loading saved evidence…", "teach-feedback"); feedback.setAttribute("role", "status"); dialog.append(feedback);
    document.body.append(dialog); dialog.addEventListener("close", () => dialog.remove(), {once: true}); dialog.showModal();
    let observation;
    try { observation = await api(`/api/learning/observations/${reviewObservationId}`); }
    catch (error) { feedback.textContent = error.message; return; }
    if (!observation.eligible_for_review) { feedback.textContent = "Only originally Ungraded fish outside the held-out test set can be taught."; return; }
    let current = observation.case;
    if (reviewObservationId !== item.observation_id) dialog.append(el('p',
      'This saved Human-Verified Grade belongs to the same source image and matched fish box from an earlier inspection. Edits apply to that review. Current AI measurements and learning eligibility remain separate.'));
    let lastRevision = current?.revision ?? observation.case_tombstone_revision;
    const previous = current?.review || {};
    feedback.textContent = current ? `Saved: ${previous.grade} · ${current.state.replaceAll("_", " ")}` : "Original AI result: Ungraded";
    const crop = el("img"); crop.className = "teach-crop"; crop.alt = "Original fish crop with MobileSAM candidate contour";
    crop.src = `/api/learning/observations/${reviewObservationId}/crop?overlay=true`;
    dialog.append(crop);
    const mask = check(dialog, "Show MobileSAM candidate contour (not verified ground truth)", true);
    mask.addEventListener("change", () => { crop.src = `/api/learning/observations/${reviewObservationId}/crop?overlay=${mask.checked}`; });
    const form = el("form"); dialog.append(form);
    const grade = label(form, "Annotator’s grade", choice(grades, previous.grade || ""));
    // No grade is selected until the reviewer makes a choice.
    if (!previous.grade) { const placeholder = Object.assign(el("option", "Choose grade"), {value: "", disabled: true, selected: true}); grade.prepend(placeholder); }
    grade.required = true;
    const head = label(form, "Head condition in the annotation", choice(["obscured/uncertain", "intact", "missing"], previous.head_condition || "obscured/uncertain"));
    const reviewer = label(form, "Reviewed by", input(previous.reviewer || localStorage.getItem("tamban-teach-reviewer") || "", true));
    const advanced = el("details"); advanced.append(el("summary", "Notes, uncertainty & learning eligibility")); form.append(advanced);
    const notes = label(advanced, "Notes", el("textarea")); notes.value = previous.notes || ""; notes.maxLength = 4000;
    const status = label(advanced, "Label status", choice(["verified", "uncertain", "disputed"], previous.verification_status || "verified"));
    const excluded = check(advanced, "Exclude this example from learning", Boolean(current?.excluded));
    const maskVerified = check(advanced, "I manually checked the mask annotation", previous.mask_manually_verified);
    const bboxVerified = check(advanced, "I manually checked the fish bounding box", previous.bbox_manually_verified);
    const evidence = el("details"); evidence.append(el("summary", "Original AI evidence & measurements"));
    const original = observation.original;
    // Keep the human grade picker independent of the recorded AI suggestion.
    const held = globalThis.TambanProvisional?.read(original, observation.original_ai_grade);
    if (held) {
      globalThis.TambanProvisional.badge(evidence, held);
      evidence.append(el("p", [held.primary, held.otherReasons].filter(Boolean).join(" · ")));
    }
    evidence.append(el("pre", JSON.stringify({original_ai_grade: observation.original_ai_grade,
      ungraded_reasons: original.analysis?.reason_codes, head_integrity: original.analysis?.head_integrity?.decision_reason,
      parts: original.parts, geometry: observation.descriptors, source_sha256: observation.content_sha256,
      source_split: observation.split}, null, 2)));
    form.append(evidence);
    const actions = el("div", "", "teach-actions"); form.append(actions);
    const save = el("button", "Save grade", "button primary"); save.type = "submit"; actions.append(save);
    const audit = el("button", "View change history", "button quiet"); audit.type = "button"; audit.hidden = !current; actions.append(audit);
    const remove = el("button", "Delete correction", "button quiet"); remove.type = "button"; remove.hidden = !current; actions.append(remove);
    function update(caseValue) {
      lastRevision = caseValue?.revision ?? (current ? current.revision + 1 : lastRevision);
      current = caseValue;
      item.case = current;
      item.human_verified_grade = current && current.review.verification_status === "verified" && !current.excluded && !current.deleted ? current.review.grade : null;
      if (window.TambanFeatureMonitor) fish.grade_sources = window.TambanFeatureMonitor.gradeSources(fish);
      audit.hidden = remove.hidden = !current;
      refresh?.();
    }
    form.addEventListener("submit", async event => {
      event.preventDefault(); save.disabled = true; feedback.textContent = "Saving correction…";
      try {
        const saved = await api(`/api/learning/observations/${reviewObservationId}/review`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
          grade: grade.value, head_condition: head.value, reviewer: reviewer.value.trim(), review_workflow: "direct_review",
          verification_status: status.value, notes: notes.value,
          excluded: excluded.checked, mask_manually_verified: maskVerified.checked, bbox_manually_verified: bboxVerified.checked,
          ...(lastRevision != null ? {expected_revision: lastRevision} : {})})});
        localStorage.setItem("tamban-teach-reviewer", reviewer.value.trim());
        update(saved);
        feedback.textContent = saved.review.verification_status === "verified" && !saved.excluded
          ? `Saved Human-Verified Grade: ${saved.review.grade}. The Original AI Grade and automatic statistics are unchanged.`
          : "Saved for review only; this label will not teach or replace a result.";
      } catch (error) { feedback.textContent = error.message; }
      finally { save.disabled = false; }
    });
    audit.addEventListener("click", async () => {
      try { const data = await api(`/api/learning/cases/${current.case_id}/audit`); const details = el("details"); details.open = true; details.append(el("summary", "Correction history"), el("pre", JSON.stringify(data.items, null, 2))); dialog.append(details); }
      catch (error) { feedback.textContent = error.message; }
    });
    remove.addEventListener("click", async () => {
      if (!reviewer.value.trim()) { feedback.textContent = "Enter your reviewer name before deleting."; return; }
      if (!window.confirm("Delete this correction from the reference bank? Its audit history will remain.")) return;
      remove.disabled = true;
      try { await api(`/api/learning/cases/${current.case_id}`, {method: "DELETE", headers: {"Content-Type": "application/json"}, body: JSON.stringify({reviewer: reviewer.value.trim(), expected_revision: current.revision})}); update(null); feedback.textContent = "Correction deleted. Original AI result: Ungraded."; }
      catch (error) { feedback.textContent = error.message; }
      finally { remove.disabled = false; }
    });
  }
  function appendAction(parent, fish, refresh) {
    const item = record(fish);
    const existingReview = item?.review_observation_id && item?.case && !item.case.deleted;
    if (!item?.observation_id || (!existingReview && (item.original_ai_grade !== "Ungraded" || item.eligible_for_review !== true))) return;
    const grade = verified(fish);
    const button = el("button", grade ? "Edit grade" : "Review & Teach", "button quiet"); button.type = "button";
    button.addEventListener("click", () => { void open(fish, refresh); }); parent.append(button);
  }
  document.addEventListener("click", event => {
    const options = document.querySelector(".learning-upload-options[open]");
    if (options && !options.contains(event.target)) options.open = false;
  });
  document.addEventListener("keydown", event => {
    const options = document.querySelector(".learning-upload-options[open]");
    if (event.key === "Escape" && options) { options.open = false; event.preventDefault(); }
  });
  window.TambanLearning = {appendAction, verified, record};
})();
