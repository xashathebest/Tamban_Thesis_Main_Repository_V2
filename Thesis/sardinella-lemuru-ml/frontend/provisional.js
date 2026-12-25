/* Read one recorded observation at a time. No prediction, cross-frame state or counting. */
(() => {
  "use strict";
  const colors = {"Class A":"#087664", "Class B":"#175cba", "Class C":"#b54d0a", Rejected:"#b52e40"};
  const unavailable = "Provisional grade unavailable.";
  const isGrade = grade => typeof grade === "string" && Object.hasOwn(colors, grade);
  const clean = value => typeof value === "string" ? value.trim() : "";
  const describe = code => code.replace(/^UG_/, "").replaceAll("_"," ").toLowerCase();
  const same = (a,b) => a != null && b != null && String(a) === String(b);

  function matchesObservation(event,a) {
    const lock = a.grade_lock;
    const id = event.track_id ?? event.id ?? event.fish_id;
    const source = a.inspection_source || {};
    const video = source.type === "uploaded_video";
    const videoConflict = video && (
      (source.video_track_id != null && !same(source.video_track_id,id)) ||
      (source.source_detection_id != null && event.source_detection_id != null &&
       !same(source.source_detection_id,event.source_detection_id)));
    const mapped = event.sourceIdNamespace && event.sourceIdentityVerified === true;
    const expected = video && same(source.video_track_id,id) ? source.source_detection_id ?? id :
      mapped ? event.sourceParentId ?? id : id;
    const mismatch = videoConflict || event.sourceIdentityVerified === false || event.frameMatches === false ||
      (id != null && a.fish_id != null && !same(expected,a.fish_id)) ||
      (lock?.track_id != null && id != null && !same(id,lock.track_id) && !same(expected,lock.track_id));
    return !mismatch;
  }

  function read(event, finalGrade) {
    if (!event) return null;
    const a = event.analysis || event.quality_analysis || event;
    const lock = a.grade_lock;
    if (event.grade_locked || lock?.locked) return null;
    const recorded = a.final_verdict?.schema === "inspection_verdict_v1" ? a.final_verdict.grade : a.feature_fusion?.final_grade ?? a.inspection_evidence?.final_grade ??
      event.ai_final_grade ?? a.ai_final_grade ?? event.final_grade ?? a.final_grade ?? event.quality ?? event.grade;
    if ((finalGrade ?? recorded) !== "Ungraded" || isGrade(recorded) || isGrade(event.quality)) return null;
    // A track with no grading observation is still collecting evidence.
    if ((event.grade_state === "pending" || event._active_result) && recorded !== "Ungraded") return null;
    const mismatch = !matchesObservation(event,a);
    const row = mismatch ? {} : a;
    const grade = row.provisional_grade, score = row.provisional_score;
    const valid = isGrade(grade) && Number.isFinite(score) && score >= 0 && score <= 1;
    const codes = [...new Set((Array.isArray(row.reason_codes) ? row.reason_codes :
      clean(row.reason_codes).split(",")).map(clean).filter(Boolean))];
    const code = clean(row.verdict_reason_code) || codes[0] || "";
    const primary = clean(row.verdict_reason_text) || (code ? describe(code) : "Reason not recorded.");
    const additional = codes.filter(item => item !== code);
    const fixed = valid ? (score*100).toFixed(2) : "";
    const percent = valid ? fixed+"%" : "";
    const advice = row.decision_audit?.review_recommendation;
    const review = advice?.automatic === false && isGrade(advice.grade) && advice.grade !== "Rejected" ? advice : null;
    return {review, grade:valid ? grade : null, score:valid ? score : null, percent, percentValue:valid ? Number(fixed) : null,
      completeness:row.decision_audit?.required_completeness,
      primary, code, additional, otherReasons:additional.map(describe).join(" · "),
      color:review ? colors[review.grade] : valid ? colors[grade] : "#546c7a", label:review ? "Review only · "+review.grade+" (low confidence)" : valid ? "Provisional: "+grade+" · "+percent : unavailable};
  }

  function rows(info) {
    if (!info) return [];
    const result = [["Provisional grade", info.grade || unavailable]];
    if (info.review) result.push(["Low-confidence recommendation",info.review.grade+" · review only"],
      ["Why review",info.review.reason],["Candidate support",pct(info.review.support)]);
    if (info.grade) result.push(["Provisional weighted support",info.percent]);
    result.push(["Primary reason for withholding",info.primary]);
    if (info.additional.length) result.push(["Additional blocking reasons",info.otherReasons]);
    if (Number.isFinite(info.completeness)) result.push(["Required anatomy present",pct(info.completeness)]);
    return result;
  }

  function badge(parent, info) {
    if (!parent || !info) return;
    const chip = document.createElement("span");
    chip.className = "provisional-grade";
    chip.style.setProperty("--provisional-color",info.color);
    chip.textContent = info.label;
    chip.setAttribute("aria-label", info.review ? info.label : info.grade ? "Provisional grade "+info.grade+", weighted support "+info.percent : unavailable);
    parent.append(chip);
  }

  function placeOverlays(layer) {
    const labels = [...layer.querySelectorAll(".provisional-overlay")];
    if (!labels.length) return;
    const bounds = layer.getBoundingClientRect();
    const placed = [];
    // Measure together so a replay frame needs only one layout pass.
    const sizes = labels.map(label => [label,label.getBoundingClientRect(),label.parentElement.getBoundingClientRect()]);
    for (const [label,rect,fish] of sizes) {
      const x = Math.max(bounds.left, Math.min(rect.left,bounds.right-rect.width-2));
      const clamp = y => Math.max(bounds.top,Math.min(y,bounds.bottom-rect.height-2));
      const options = [rect.top,fish.bottom-rect.height,fish.top-rect.height-2,fish.bottom+2];
      for (const box of placed) options.push(box.bottom+2,box.top-rect.height-2);
      const clear = y => placed.every(box => x>=box.right || x+rect.width<=box.left ||
        y>=box.bottom || y+rect.height<=box.top);
      const y = options.map(clamp).sort((a,b)=>Math.abs(a-rect.top)-Math.abs(b-rect.top)).find(clear) ?? clamp(rect.top);
      placed.push({left:x,top:y,right:x+rect.width,bottom:y+rect.height});
      label.style.transform = "translate("+(x-rect.left)+"px,"+(y-rect.top)+"px)";
    }
  }

  function fields(info) {
    return {"Review-only recommendation":info?.review?.grade || "", "Recommendation reason":info?.review?.reason || "",
      "Provisional grade":info?.grade || "", "Provisional score (0-1)":info?.score ?? "",
      "Provisional weighted grade support (%)": info?.percentValue ?? "",
      "Provisional display":info?.label || "", "Primary withholding code":info?.code || "",
      "Primary withholding reason":info?.primary || "", "Additional blocking reasons":info?.additional.join(", ") || ""};
  }
  const pct = v => Number.isFinite(v) ? (100*v).toFixed(2)+"%" : "—";
  const readable = value => clean(value).replaceAll("_"," ") || "—";
  const scores = row => Object.entries(row || {}).filter(([k,v])=>isGrade(k) && Number.isFinite(v))
    .map(([k,v])=>k+" "+pct(v)).join(" · ") || "—";

  function auditFor(event, grade) {
    if (!event) return null;
    const a = event.analysis || event.quality_analysis || event;
    const audit = a.decision_audit;
    if (!audit || audit.final_grade !== grade || !matchesObservation(event,a)) return null;
    return audit;
  }

  function renderAudit(parent, event, grade) {
    if (!parent || !event) return;
    const a = event.analysis || event.quality_analysis || event;
    const audit = auditFor(event,grade);
    const components = a.supporting_feature_fusion?.components;
    // Older history records can still show the original feature decisions.
    if (!audit && (!components || a.decision_audit || !matchesObservation(event,a) || a.final_grade !== grade)) return;
    const details = document.createElement("details");
    details.className = "decision-audit";
    const add = (root,tag,label) => {
      const el = document.createElement(tag);
      el.textContent = label;
      root.append(el);
      return el;
    };
    add(details,"summary",audit?.decision_method || "How the verdict was reached");
    details.addEventListener("toggle", () => {
      if (!details.open || details.dataset.ready) return;
      details.dataset.ready = "1";
      const facts = add(details,"dl","");
      function row(label,value) {
        add(facts,"dt",label);
        add(facts,"dd",value);
      }
      row("Recorded verdict",grade+" · "+(a.verdict_reason_text || readable(a.verdict_reason_code)));
      const model = a.model1_detection || event.model1_detection;
      if (model?.predicted_label) row("Model 1",model.predicted_label+" · confidence "+pct(model.confidence));
      if (audit) {
        for (const [name,rule] of Object.entries(audit.reviewed_rules || {})) {
          const shift = rule.score_shift ?? rule.applied_score_shift;
          row("Reviewed "+name, [rule.defect_kind,rule.severity,rule.score_target,
            Number.isFinite(shift) ? "support shift "+pct(shift) : null,rule.contribution_reason].filter(Boolean).map(readable).join(" / "));
        }
        const advice = audit.review_recommendation;
        if (advice && grade === "Ungraded") {
          row("Review only",advice.grade+" · low confidence · "+pct(advice.support)+" candidate support");
          row("Recommendation reason",advice.reason);
          row("Recommendation weights",Object.entries(advice.weights || {}).map(([k,v])=>readable(k)+" "+pct(v)).join(" · "));
        }
        row("Required anatomy",pct(audit.required_completeness)+" present · "+(audit.required_regions || []).join(" + "));
        row("Mean presence confidence",pct(audit.mean_presence_confidence));
        for (const [name,entry] of Object.entries(audit.regions || {})) {
          row(name,readable(entry.state)+" · "+(entry.grade || "no grade")+" · confidence "+pct(entry.grade_confidence)+
            " · configured "+pct(entry.configured_weight)+" · policy "+pct(entry.policy_weight)+
            " · eligible share "+pct(entry.available_weight));
        }
        row("Raw region support",scores(audit.raw_region_support));
        row("Available regions only",scores(audit.available_region_support)+" · diagnostic only");
        row("Candidate mixture",scores(audit.candidate_support));
        const r = audit.recorded_ranking || {};
        if (r.runner_up) row("Recorded margin",(r.leader || "Tie")+" vs "+r.runner_up+" · "+pct(r.margin));
        if (Number.isFinite(audit.threshold)) row("Support threshold",pct(audit.threshold));
        if (audit.gate) row("Fusion rule",readable(audit.gate));
        if (audit.physical_assessment) row("Physical rejection check",readable(audit.physical_assessment));
        if (audit.crack_structure) row("Surface shape",readable(audit.crack_structure)+" · "+
          readable(audit.crack_structure_reason || "cause_unverified"));
        if (audit.crack_size_met != null) row("Crack size criterion",
          (audit.crack_size_met ? "Met" : "Below cutoff")+(audit.crack_verified ? " · verified damage" : " · candidate only"));
      }
      row("Recorded class support",scores(a.weighted_scores));
      for (const [name,c] of Object.entries(components || {})) {
        const section = add(details,"details","");
        const applied = c.used_in_final_decision === true;
        add(section,"summary",(name === "model2" ? "Model 2" : readable(name))+
          " · "+(applied && c.decision_rule ? "rule applied" : applied ? "applied" : "withheld")+" · "+pct(c.applied_weight));
        const list = add(section,"dl","");
        const item = (k,v) => {add(list,"dt",k); add(list,"dd",v);};
        item("Reliability",pct(c.measurement_reliability));
        item("Configured / effective / applied",[c.configured_weight,c.effective_weight,c.applied_weight].map(pct).join(" / "));
        item("Grade evidence",scores(c.class_evidence));
        item("Candidate contribution",scores(c.weighted_contribution));
        item("Applied contribution",scores(c.actual_weighted_contribution));
        item("Rule",readable(c.exclusion_reason || c.decision_rule || c.reason));
        if (c.scoring_basis) item("Scoring basis",readable(c.scoring_basis));
        if (c.calibration_exclusion_reason) item("Calibration",readable(c.calibration_exclusion_reason));
        if (Array.isArray(c.calibration_failure_reasons) && c.calibration_failure_reasons.length)
          item("Calibration checks",c.calibration_failure_reasons.map(readable).join(", "));
        if (c.actual_influence?.grade_without_feature) item("Without this feature",c.actual_influence.grade_without_feature);
        if (c.measurement_method) item("Measurement",readable(c.measurement_method));
        for (const [k,v] of Object.entries(c.raw_measurements || {}))
          if (Number.isFinite(v)) item(readable(k),Number(v.toPrecision(6))+" "+(c.measurement_units?.[k] || ""));
      }
    });
    parent.append(details);
    return details;
  }
  globalThis.TambanProvisional = {read, rows, badge, fields, placeOverlays, renderAudit, auditFor};
})();
