/* Read-only presentation of recorded evidence. Never computes a fish grade. */
(function (root) {
  "use strict";
  const definitions = [
    ["model2", "Model 2", 70], ["size", "Size / H-W ratio", 15], ["crack", "Crack detection", 5],
    ["color", "Color / HSV", 5], ["texture", "Texture", 5], ["sam", "MobileSAM / masks", null],
  ];
  const grades = ["Class A", "Class B", "Class C", "Rejected"];
  const finite = n => typeof n === "number" && Number.isFinite(n);
  const object = v => v && typeof v === "object" && !Array.isArray(v) ? v : {};
  const human = v => String(v || "Not recorded").replaceAll("_", " ");
  const numbers = values => Object.values(object(values)).filter(finite);
  const hasMeasurements = values => numbers(values).length > 0;
  const positive = values => numbers(values).some(n => n > 0);
  const close = (a, b) => finite(a) && finite(b) && Math.abs(a-b) <= 1e-6;
  const format = value => finite(value) ? Number(value.toFixed(5)).toLocaleString(undefined, {maximumFractionDigits: 5})
    : typeof value === "boolean" ? value ? "Yes" : "No" : value == null ? "Not recorded" : String(value);
  const percent = value => finite(value) ? `${format(value*100)}%` : "Not recorded";
  const grade = value => grades.includes(value) ? value : "Ungraded";

  function gradeSources(event={}) {
    const a=object(event.analysis||event.quality_analysis),fusion=object(a.feature_fusion),learning=object(event.learning);
    const lock=object(a.grade_lock);
    const original=lock.locked===true&&grades.includes(lock.grade)?lock.grade:
      a.final_verdict?.schema==='inspection_verdict_v1'?a.final_verdict.grade:
      fusion.schema_version==='feature_fusion_v1'?fusion.final_grade:
      [event.ai_final_grade,a.ai_final_grade,event.final_grade,a.final_grade,event.quality,a.quality].find(v=>v!=null&&v!=='');
    const review=object(learning.case?.review),assistance=object(learning.learning_assisted);
    const human=grades.includes(learning.human_verified_grade)&&review.verification_status==='verified'
      &&review.grade===learning.human_verified_grade&&!learning.case?.excluded&&!learning.case?.deleted?learning.human_verified_grade:null;
    const assisted=grades.includes(assistance.grade)&&assistance.eligibility_checks?.accepted===true?assistance.grade:null;
    const ai=grade(original);
    const independentHead = a.verdict_reason_code === "RJ_CONFIRMED_HEAD_ABSENCE"
      && a.head_integrity?.classification === "confirmed_absent" && a.head_integrity?.grade_effect === "reject"
      && a.head_integrity?.reliable_ownership === true && a.head_integrity?.mask_eligibility?.eligible === true
      && Array.isArray(a.head_integrity?.failed_rejection_gates) && a.head_integrity.failed_rejection_gates.length === 0;
    const anatomy = a.anatomical_verification;
    const reviewedAbsence = anatomy?.status === "MISSING" && anatomy.automatic_rejection === true
      && (anatomy.missing_regions || []).some(region => ["Head", "Body"].includes(region)
        && ["MISSING", "CONFIRMED_ABSENT"].includes(anatomy.parts?.[region]?.state) && anatomy.parts[region].source === "reviewed_anatomy"
        && anatomy.parts[region].evidence?.length && (a.reason_codes?.includes(`RJ_CONFIRMED_MISSING_${region.toUpperCase()}`) || (region === "Head" && a.reason_codes?.includes("RJ_CONFIRMED_HEAD_ABSENCE"))));
    const physical = a.physical_rejection_assessment;
    const severeDamage = a.verdict_source === "Independent Physical Rejection" && a.verdict_status === "AUTO_GRADED"
      && a.final_grade === "Rejected" && physical?.automatic_rejection === true
      && physical.validated_severe_damage === true && physical.validated_rejection_rule === true;
    const verdictSource=ai==='Ungraded'?null:ai==='Rejected'&&(independentHead||reviewedAbsence)?'Independent Anatomical Rejection':
      ai==='Rejected'&&(a.verdict_source==='Model 1 Direct Rejection'||severeDamage)?a.verdict_source:'Model 2 + Feature-Based Grading';
    return {original_ai_grade:ai,human_verified_grade:human,learning_assisted_grade:assisted,
      verdict_source:verdictSource,
      learning_suggested_grade:assistance.suggested_grade??null,display_grade:ai,display_grade_source:'Original AI Grade',
      automatic_classified:ai!=='Ungraded',manual_correction:human!=null&&human!==ai};
  }
  function gradeSourceSummary(events=[]) {
    const rows=events.map(gradeSources),counts=key=>Object.fromEntries([...grades,'Ungraded'].map(g=>[g,rows.filter(row=>row[key]===g).length]));
    return {fish:rows.length,original_ai_counts:counts('original_ai_grade'),human_verified_counts:counts('human_verified_grade'),
      learning_assisted_counts:counts('learning_assisted_grade'),automatic_classified:rows.filter(r=>r.automatic_classified).length,
      automatic_ungraded:rows.filter(r=>!r.automatic_classified).length,human_verified:rows.filter(r=>r.human_verified_grade!=null).length,
      learning_assisted:rows.filter(r=>r.learning_assisted_grade!=null).length,manual_corrections:rows.filter(r=>r.manual_correction).length,
      automatic_accuracy:null,accuracy_reason:'Reviewed learning examples are not an independent automatic-classification accuracy study.'};
  }

  function stateForFish(event = {}) {
    const a = object(event.analysis), report = object(a.supporting_feature_fusion), components = object(report.components);
    const locked = object(a.grade_lock);
    const configuration = object(report.configuration), fusion = object(a.feature_fusion), primary = object(fusion.primary_anatomical);
    const body = object(a.body_feature_measurements), whole = object(a.whole_fish_feature_measurements), legacyTexture = object(object(a.supporting_image_measurements).texture);
    const primaryScores = object(primary.scores || object(components.model2).class_evidence || a.weighted_scores);
    const essential = Array.isArray(a.observed_regions) ? ["Head", "Body"].every(r => a.observed_regions.includes(r)) : null;
    const protectedDecision = ["reject", "withhold"].includes(object(a.head_integrity).grade_effect) || Boolean(a.override)
      || report.reason === "independent_integrity_or_existing_rejected_decision_preserved";
    const mixtureApplied = report.contribution_applied === true;
    const verdict = a.final_verdict?.schema === "inspection_verdict_v1" ? a.final_verdict : null;
    const result = {id: event.track_id ?? event.id ?? event.fish_id ?? "?", features: [], warnings: [],
      modelOnly: {grade: typeof report.original_grade === 'string' || Object.hasOwn(primary, 'grade') ? grade(report.original_grade ?? primary.grade) : 'Not recorded', support: report.original_support ?? primary.support ?? null},
      combined: {grade: grade(locked.locked === true ? locked.grade : verdict?.grade ?? report.final_grade ?? a.final_grade ?? event.quality),
        support: locked.locked === true ? a.final_score ?? event.quality_confidence ?? null : verdict ? verdict.support : report.final_support ?? event.quality_confidence ?? null},
      mixtureApplied, experimental: report.experimental === true, assisted: configuration.mode === 'assisted',
      colorRejection: components.color?.decision_rule === 'corroborated_provisional_color_rejection',
      evidenceFrameId: report.feature_observation_frame_id,
      decisionReason: report.reason || a.verdict_reason_text || "Weighted scoring diagnostics not recorded",
      changed: (mixtureApplied || report.changed_classification === true)
        && grade(report.original_grade) !== grade(report.final_grade),
      frameId: object(a.inspection_source).frame_id || object(a.fish_mask).observation_frame_id || event.frame_id || null,
      timestamp: event.timestamp || null, reportRecorded: Object.keys(report).length > 0};

    for (const [name, label, policyWeight] of definitions.filter(row => row[0] !== "sam")) {
      const c = object(components[name]), recorded = Object.keys(c).length > 0;
      const bodyProtocol = String(c.measurement_method || (!recorded ? object(object(body.features)[name]).measurement_method : '') || "").startsWith("owned_body_");
      const scopedProtocol = name === "size" && Boolean(c.measurement_method) && c.measurement_method === a.scoped_body_geometry?.measurement_method;
      const wholeProtocol = name !== 'model2' && (recorded ? String(c.measurement_method || "").startsWith("whole_fish_") : !!a.whole_fish_feature_measurements);
      const normalizedProtocol = String(c.measurement_method||'').startsWith('whole_fish_normalized_');
      const producer = scopedProtocol ? object(a.scoped_body_geometry)
        : wholeProtocol ? object(object(normalizedProtocol?whole.calibration_features:whole.features)[name]) : bodyProtocol ? object(object(body.features)[name])
        : name === "texture" ? legacyTexture : name === "color" ? object(object(a.color).Body)
          : name === "size" ? object(a.fish_geometry) : name === "crack" ? object(a.surface_damage) : {};
      let fallbackRaw = bodyProtocol || wholeProtocol ? producer.raw_measurements : producer.values;
      if (!recorded && !bodyProtocol && !wholeProtocol) {
        const fields = name === 'color' ? ['mean_hue_deg', 'circular_mean_hue_deg', 'mean_saturation', 'mean_value', 'brown_ratio_proxy', 'yellow_ratio_proxy', 'dark_patch_ratio_proxy']
          : name === 'size' ? ['fish_length_px', 'max_body_width_px', 'anatomical_width_to_length_ratio', 'anatomical_height_to_width_ratio', 'body_width_to_length_ratio'] : [];
        const values = producer.candidate_measurements || producer;
        if (fields.length) fallbackRaw = Object.fromEntries(fields.filter(k => finite(values[k])).map(k => [k, values[k]]));
        if (name === 'crack' && ['suspected', 'not_detected'].includes(producer.status)) fallbackRaw = {
          candidate_count: (producer.locations || []).length, estimated_length_px: producer.estimated_length_px};
      }
      const raw = object(c.raw_measurements || fallbackRaw);
      let calculated = name === "model2" ? positive(primaryScores) ? true : Object.keys(primaryScores).length ? false : null
        : hasMeasurements(raw) ? true : recorded ? false : null;
      const eligible = name === "model2" ? essential === null ? null : calculated && essential : recorded ? c.eligible === true : null;
      const provisional = c.scoring_basis === "experimental_unvalidated";
      const validated = provisional ? false : eligible;
      const engineApplied = finite(report.applied_weight_total) && finite(c.applied_weight);
      const effectiveWeight = finite(c.effective_weight) ? c.effective_weight : null;
      const configuredWeight = finite(c.configured_weight) ? c.configured_weight : object(configuration.weights)[name] ?? null;
      const evidence = object(name === "model2" ? c.class_evidence || primaryScores : c.class_evidence);
      const candidateContribution = object(c.weighted_contribution);
      const decisionRule = c.used_in_final_decision === true && c.decision_rule;
      const modelOnlyApplied = name === "model2" && !mixtureApplied && !protectedDecision && essential === true
        && calculated && (report.original_model2_decision?.used === true || report.reason === "model_only_all_supporting_features_excluded"
          || !result.reportRecorded && a.verdict_status === "AUTO_GRADED" && a.final_grade === event.quality);
      let applied = recorded ? mixtureApplied && (positive(candidateContribution) || effectiveWeight > 0 && c.eligible === true) : modelOnlyApplied;
      if (modelOnlyApplied) applied = true;
      if (engineApplied) applied = Boolean(decisionRule) || c.applied_weight > 0 && c.used_in_final_decision === true;
      const actualContribution = applied ? engineApplied ? object(c.actual_weighted_contribution)
        : modelOnlyApplied ? primaryScores : object(c.actual_weighted_contribution || candidateContribution) : {};
      const warnings = [];
      if (c.eligible === true && c.measurement_reliable !== true) warnings.push("Scoring eligibility is asserted without a reliable measurement.");
      if (c.eligible === true && !grades.every(g => finite(evidence[g]))) warnings.push("Eligible component has incomplete class evidence.");
      if (name !== 'model2' && c.eligible === true && c.calibration_validated === false && !provisional) warnings.push("Eligible feature has failed or inactive calibration.");
      if (finite(effectiveWeight) && (effectiveWeight < 0 || effectiveWeight > 1)) warnings.push("Effective scoring weight is outside 0–100%.");
      if (applied && !modelOnlyApplied && !finite(effectiveWeight)) warnings.push("Engine reports grading use without an effective weight.");
      if (effectiveWeight > 0 && c.eligible !== true) warnings.push("Scoring weight assigned to ineligible evidence.");
      if (applied && (calculated !== true || eligible !== true || c.measurement_reliable === false)) warnings.push("Engine reports grading use without calculated, reliable and eligible evidence.");
      if (name !== "model2" && recorded && c.measurement_reliable === true && (bodyProtocol||wholeProtocol||scopedProtocol)
          && (!result.evidenceFrameId || result.evidenceFrameId === result.frameId) && producer.measurement_reliable === false)
        warnings.push("Scoring reliability contradicts the matching feature measurement protocol.");
      if (name !== "model2" && recorded && c.measurement_reliable === true && !bodyProtocol && ["unavailable", "error", "disabled"].includes(producer.status))
        warnings.push(`Scoring reliability contradicts producer status: ${producer.status}.`);
      if ((c.used_in_final_decision === true || c.actual_influence?.used === true) && !mixtureApplied && !modelOnlyApplied && !decisionRule)
        warnings.push("Feature reports actual use while the weighted mixture is not applied.");
      if (!mixtureApplied && !modelOnlyApplied && positive(c.actual_weighted_contribution)) warnings.push("Nonzero actual contribution recorded for an unapplied mixture.");
      if (mixtureApplied && c.eligible === true && finite(effectiveWeight)) {
        for (const g of grades) {
          if (!close(candidateContribution[g], effectiveWeight*(evidence[g] || 0))) {
            warnings.push("Weighted class contributions do not match effective weight × class evidence."); break;
          }
        }
        if (c.used_in_final_decision === false || c.actual_influence?.used === false)
          warnings.push("Applied scoring mixture contradicts the component's recorded use flag.");
        if (c.actual_weighted_contribution && grades.some(g => !close(c.actual_weighted_contribution[g], candidateContribution[g])))
          warnings.push("Actual weighted contributions differ from the applied scoring vector.");
      }
      const error = c.error || producer.error || (producer.status === 'error' ? producer.reason || 'Producer reported an error' : null);
      const reason = error ? typeof error === 'object' ? error.message || JSON.stringify(error) : error
        : name === 'model2' && essential === false ? `Missing essential ${['Head', 'Body'].filter(r => !a.observed_regions.includes(r)).join(' / ')} evidence`
        : decisionRule || c.exclusion_reason || c.reason || producer.measurement_reason || producer.missing_value_reason || producer.reason
        || (a.verdict_source === "Model 1 Direct Rejection" ? "Excluded from the Model 1 direct verdict"
          : name === "model2" ? essential === false ? "Essential Head / Body evidence missing" : "Model 2 diagnostic record unavailable" : "No scoring-stage feature record");
      const disabled = configuration.enabled === false || c.disabled === true || c.status === 'disabled' || producer.status === 'disabled' || /disabled/.test(String(c.reason || ""));
      let status = warnings.length || c.error || producer.error || c.status === 'error' || producer.status === "error" ? "Error"
        : disabled ? "Disabled" : eligible === true ? "Active" : calculated === true ? "Unreliable" : "Unavailable";
      result.features.push({name, label, policyWeight, status, calculated, validated, eligible, applied: recorded || modelOnlyApplied ? Boolean(applied) : null,
        configuredWeight, effectiveWeight, appliedWeight: engineApplied ? c.applied_weight : applied ? modelOnlyApplied ? 1 : effectiveWeight : 0,
        raw, evidence, candidateContribution, actualContribution, warnings,
        measurementReliability: c.measurement_reliability ?? null, provisional,
        executionStatus: applied ? "Used in decision" : c.eligible === true ? "Evaluated, unused" : calculated ? "Measured, excluded" : "Not calculated",
        reason, measurementReason: c.measurement_reason || producer.measurement_reason, scope: c.measurement_scope || producer.measurement_scope || producer.scope || "Not recorded",
        method: c.measurement_method || producer.measurement_method || producer.method || "Not recorded",
        calibration: c.calibration_validated ?? null, calibrationId: c.calibration_id,
        sourceId: c.measurement_source_id, calibrationSource: c.calibration_source_id,
        calibrationExclusion: c.calibration_exclusion_reason,
        calibrationValidation: object(c.calibration_validation), referenceRanges: object(c.class_reference_ranges),
        normalization: object(c.normalization),
        calibrationFailures: c.calibration_failure_reasons || [], additionalEvidence: c.additional_evidence_needed,
        influence: object(c.actual_influence), labelScope: c.label_scope,
        applicationReason: applied ? decisionRule ? `Applied by rule (${human(decisionRule)}).`
          : modelOnlyApplied ? "Original Model 2 evidence used; no supporting mixture applied."
          : "Recorded weighted contribution used by the scoring engine." : report.reason || "No confirmed grading contribution",
        runtimeNote: bodyProtocol && legacyTexture.status === "unavailable" && name === "texture"
          ? "Legacy whole-fish texture is unavailable; the scoring engine uses the separate Body-window texture protocol shown here." : ""});
    }
    const seg = object(a.segmentation || event.segmentation), mask = object(a.fish_mask), bm = object(body.mask_metadata);
    const samRecorded = seg.backend === "mobilesam_experimental" || mask.backend === "mobilesam_experimental"
      || bm.source === 'mobilesam_exclusive_body_roi_pixels' || bm.backend === 'mobilesam_experimental';
    const wholeValid = mask.measurement_validated === true && mask.ownership_validated === true && !mask.stale_source_frame
      && (mask.parent_track_id == null || String(mask.parent_track_id) === String(result.id));
    const bodySourceMatches = bm.frame_id != null && result.frameId != null && String(bm.frame_id) === String(result.frameId)
      && bm.parent_track_id != null && String(bm.parent_track_id) === String(result.id);
    const bodyValid = bodySourceMatches && bm.feature_pixels_reliable === true && bm.body_window_complete === true && bm.body_window_clipped === false
      && bm.native_pixels_modified === false && !bm.stale_source_frame
      && !(bm.feature_mask_blockers || []).length && !(bm.context_reliability_reasons || []).length;
    const integrityEligibility = object(a.head_integrity?.mask_eligibility);
    const integrityValid = integrityEligibility.eligible === true && integrityEligibility.geometry_checks_passed === true
      && !(integrityEligibility.blocking_reasons || []).length && !(integrityEligibility.ownership_conflicts || []).length
      && !integrityEligibility.native_frame_clipped && !integrityEligibility.analysis_crop_truncated && !mask.stale_source_frame
      && (mask.parent_track_id == null || String(mask.parent_track_id) === String(result.id));
    const samCalculated = samRecorded && (seg.status === "candidate" || positive(object(mask.ownership).metrics) || bm.feature_pixels_reliable === true);
    const wm = object(whole.mask_metadata);
    const wholeSurfaceValid = wm.parent_track_id != null && String(wm.parent_track_id)===String(result.id)
      && wm.frame_id != null && String(wm.frame_id)===String(result.frameId) && wm.feature_pixels_reliable===true
      && wm.native_pixels_modified===false && !wm.stale_source_frame && !(wm.feature_mask_blockers||[]).length;
    const samMeasurementUse = result.features.some(f => f.name !== "model2" && f.applied && /whole_fish_|owned_body_|owned_mask|native_anatomical|owned_body_hsv|native_rgb|exclusive_model2_body|exclusive_visible_torso/.test(f.method));
    const samAnatomyUse = a.head_integrity?.used_for_grading === true && samRecorded;
    const samUsed = samMeasurementUse || samAnatomyUse;
    const previousOwnedEvidence = samMeasurementUse && result.evidenceFrameId != null
      && result.evidenceFrameId !== report.current_observation_frame_id;
    const maskWarnings = [];
    if (samUsed && !samRecorded) maskWarnings.push('Mask-dependent use is reported without MobileSAM source provenance.');
    if (samUsed && !bodyValid && !wholeValid && !wholeSurfaceValid && !integrityValid && !previousOwnedEvidence) maskWarnings.push("Mask-dependent grading use recorded without matching Body, whole-mask or Head-integrity validation.");
    result.features.push({name: "sam", label: "MobileSAM / masks", policyWeight: null,
      status: maskWarnings.length || seg.status === "error" ? "Error" : seg.status === 'disabled' ? 'Disabled' : !samRecorded ? "Unavailable"
        : wholeValid || wholeSurfaceValid || bodyValid || integrityValid ? "Active" : samCalculated ? "Unreliable" : "Unavailable",
      calculated: samRecorded ? Boolean(samCalculated) : null, validated: samRecorded ? wholeValid || wholeSurfaceValid || bodyValid || integrityValid : null,
      eligible: samRecorded ? wholeValid || wholeSurfaceValid || bodyValid || integrityValid || previousOwnedEvidence : null,
      applied: samUsed, configuredWeight: null, effectiveWeight: null, appliedWeight: null,
      reason: previousOwnedEvidence ? `Used owned pixels from feature frame ${result.evidenceFrameId}`
        : wholeValid ? "Reviewed native mask validation passed" : bodyValid ? "Exclusive Body-window engineering checks passed; full fish mask remains unvalidated"
        : wholeSurfaceValid ? "Exclusive visible pixels passed surface-measurement checks"
        : integrityValid ? "Head-integrity mask geometry checks passed; Body-quality ownership remains a separate validation scope"
        : (seg.reasons || mask.feature_mask_blockers || []).join("; ") || seg.reason || "Reliable MobileSAM mask not recorded",
      scope: wholeValid ? "Reviewed whole-fish mask" : bodyValid ? "Exclusive Body window only"
        : wholeSurfaceValid ? "Exclusive visible surface" : integrityValid ? "Head-integrity geometry only" : "No validated mask scope",
      raw: {native_foreground_pixels: object(mask.ownership).metrics?.foreground_pixels ?? mask.feature_foreground_pixels,
        body_foreground_pixels: bm.feature_foreground_pixels, shared_pixels_excluded: bm.shared_pixels_excluded,
        whole_mask_validated: wholeValid, body_window_checks_passed: bodyValid, head_integrity_checks_passed: integrityValid,
        full_fish_frame_clipped: bm.full_fish_frame_clipped ?? mask.clipped,
        supports_owned_measurements: samMeasurementUse, supports_anatomical_verdict: samAnatomyUse},
      evidence: {}, candidateContribution: {}, actualContribution: {}, warnings: maskWarnings,
      applicationReason: samUsed ? "Mask pixels support the recorded grading evidence; segmentation has no independent quality weight." : "No confirmed mask-based grading use."});
    if (mixtureApplied && result.features.filter(f => f.name !== "sam").every(f => finite(f.effectiveWeight))
      && !close(result.features.filter(f => f.name !== "sam").reduce((sum, f) => sum+f.effectiveWeight, 0), 1))
      result.warnings.push("Effective scoring weights do not sum to 100%.");
    if (mixtureApplied && report.combined_scores && grades.some(g => !close(report.combined_scores[g], result.features
      .filter(f => f.name !== "sam").reduce((sum, f) => sum+(f.candidateContribution[g] || 0), 0))))
      result.warnings.push("Combined scores disagree with the sum of component contributions.");
    result.warnings.push(...result.features.flatMap(f => f.warnings.map(w => `${f.label}: ${w}`)));
    return result;
  }

  function overview(events = []) {
    const fish = events.map(stateForFish);
    return {fish: fish.length, gradeSources:gradeSourceSummary(events), warnings: fish.reduce((sum, f) => sum+f.warnings.length, 0),
      changed: fish.filter(f => f.changed).length, mixtureApplied: fish.filter(f => f.mixtureApplied).length,
      features: definitions.map(([name, label, policyWeight]) => ({name, label, policyWeight,
        calculated: fish.filter(f => f.features.find(x => x.name === name).calculated === true).length,
        validated: fish.filter(f => { const feature = f.features.find(x => x.name === name); return feature.eligible === true && feature.status !== 'Error'; }).length,
        applied: fish.filter(f => { const feature = f.features.find(x => x.name === name); return feature.applied && feature.status !== 'Error'; }).length,
        errors: fish.filter(f => f.features.find(x => x.name === name).status === "Error").length}))};
  }

  function el(tag, className, text) {
    const node = document.createElement(tag); if (className) node.className = className;
    if (text != null) node.textContent = text; return node;
  }
  function table(headers, rows) {
    const wrap = el("div", "fm-table-scroll"), table = el("table", "fm-table compact-results-table"), head = el("thead"), tr = el("tr");
    headers.forEach(h => { const th = el("th", "", h); th.scope = "col"; tr.append(th); }); head.append(tr); table.append(head);
    const body = el("tbody");
    for (const row of rows) { const tr = el("tr"); for (const value of row) tr.append(el("td", "", format(value))); body.append(tr); }
    table.append(body); wrap.append(table); return wrap;
  }
  function badge(status) { return el("span", `fm-status fm-${status.toLowerCase()}`, status); }
  function stage(value, inconsistent = false) { const node = el("span", `fm-stage ${inconsistent ? 'fm-warning' : value === true ? "fm-yes" : value === false ? "fm-no" : "fm-unknown"}`,
    inconsistent && value === true ? "⚠ Reported" : value === true ? "✓ Yes" : value === false ? "— No" : "? Not recorded"); return node; }
  function entry(label, value) { const row = el("div", "fm-kv"); row.append(el("dt", "", label), el("dd", "", value)); return row; }
  function valueTable(values) { return table(["Measurement", "Recorded value"], Object.entries(values).map(([k, v]) => [human(k), typeof v === "object" && v !== null ? JSON.stringify(v) : v])); }
  function referenceDistributionRows(ranges) {
    return Object.entries(ranges||{}).flatMap(([grade,value])=>value.metrics
      ?Object.entries(value.metrics).map(([metric,v])=>[grade,human(metric),v.q05,v.median,v.q95,v.records??value.records,v.capture_groups??value.capture_groups])
      :[[grade,'Recorded metric',value.minimum,value.median,value.maximum,null,null]]);
  }

  function renderOverview(container, events, context = {}) {
    if (!container) return;
    const data = overview(events), title = el("div", "fm-heading"), labels = el("div");
    labels.append(el("p", "eyebrow", "FEATURE MONITOR"), el("h3", "", "Evidence in operation")); title.append(labels);
    title.append(el("span", "fm-source", `${context.source || "Analysis"} · ${data.fish} fish`));
    const grid = el("div", "fm-overview-grid");
    for (const feature of data.features) {
      const card = el("div", "fm-overview-card"); card.dataset.feature = feature.name;
      const name = el("div", "fm-tile-heading"); name.append(el("strong", "", feature.label), el("span", "", feature.policyWeight == null ? "Mask support" : `${feature.policyWeight}% policy`));
      card.append(name, el("p", "fm-used", `${feature.applied} / ${data.fish} used`),
        el("small", "", `${feature.calculated} calculated · ${feature.validated} ${feature.name==='sam'?'passed scoped checks':'eligible'}`));
      if (feature.errors) card.append(el("span", "fm-warning", `${feature.errors} inconsistent / error`));
      grid.append(card);
    }
    const foot = el("p", "fm-note", data.fish ? `${data.mixtureApplied} weighted decisions · ${data.changed} grades changed by supporting evidence. Counts cover all fish in this source. Validation is scoped to the recorded feature protocol.`
      : "Run analysis to populate the monitor. No feature is assumed active from configuration alone.");
    if (context.processing) foot.textContent = "Analysis in progress. Previous completed evidence is shown; new stages appear when the backend returns them.";
    const sourceCounts=data.gradeSources;
    const sources=el('p','fm-grade-sources',`Original AI Grade: ${sourceCounts.automatic_classified}/${sourceCounts.fish} automatic decisions, ${sourceCounts.automatic_ungraded} Ungraded · Human-Verified Grade: ${sourceCounts.human_verified} reviewed labels · Learning-Assisted Grade: ${sourceCounts.learning_assisted} accepted results. Manual corrections are not successful automatic classifications; accuracy is not established here.`);
    const gradeCounts=table(['Grade','Original AI Grade','Human-Verified Grade','Learning-Assisted Grade'],
      [...grades,'Ungraded'].map(g=>[g,sourceCounts.original_ai_counts[g],sourceCounts.human_verified_counts[g],sourceCounts.learning_assisted_counts[g]]));
    gradeCounts.classList.add('fm-grade-counts');
    container.replaceChildren(title, sources, gradeCounts, grid, foot);
    if (data.warnings) container.append(el("p", "fm-warning", `${data.warnings} diagnostic inconsistencies. Expand a fish to inspect the recorded contradictions.`));
  }

  function geometryFigure(a, feature) {
    const v = object(a.fish_geometry?.candidate_visualization), boundary = v.silhouette_boundary, path = v.length_path;
    if (!Array.isArray(boundary) || !Array.isArray(path)) return null;
    const validPoints = points => Array.isArray(points) && points.length > 1 && points.every(p => Array.isArray(p) && p.length === 2 && p.every(finite));
    if (!validPoints(boundary) || !validPoints(path)) return null;
    const points = [...boundary, ...path], xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    const x = Math.min(...xs), y = Math.min(...ys), w = Math.max(...xs)-x, h = Math.max(...ys)-y;
    if (w <= 0 || h <= 0 || points.length > 5000) return null;
    const figure = el("figure", "fm-geometry"), svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", `${x-8} ${y-8} ${w+16} ${h+16}`); svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Recorded fish silhouette, anatomical centerline and perpendicular width");
    const line = (pts, color, closePath = false) => { if (!validPoints(pts)) return;
      const p = document.createElementNS(svg.namespaceURI, closePath ? "polygon" : "polyline");
      p.setAttribute("points", pts.map(p => p.join(",")).join(" ")); p.setAttribute("fill", closePath ? "#e8f1f5" : "none");
      p.setAttribute("stroke", color); p.setAttribute("stroke-width", "2"); p.setAttribute("vector-effect", "non-scaling-stroke"); svg.append(p); };
    line(boundary, "#8aa4b4", true); line(path, "#087f8c"); line(v.width_axis, "#c06516");
    figure.append(svg, el("figcaption", "fm-note", `Recorded whole-fish geometry: ${human(v.status)}. Teal: centerline; amber: width. ${feature.scope === "assigned_body_observation_window" ? "Body-window scoring measurements have a separate scope; this silhouette is not their pixel ground truth." : "Display does not validate the mask."}`));
    return figure;
  }
  function colorEvidence(feature) {
    const group = el("div", "fm-color-evidence"); let count = 0;
    for (const [key, title] of [["brown_ratio_proxy", "Brown proxy"], ["yellow_ratio_proxy", "Yellow proxy"], ["dark_patch_ratio_proxy", "Dark patch proxy"], ["specular_ratio_proxy", "Highlight proxy"]]) {
      const value = feature.raw[key]; if (!finite(value) || value < 0 || value > 1) continue;
      const label = el("label", "", `${title} · ${percent(value)}`), meter = el("meter"); meter.min = 0; meter.max = 1; meter.value = value; meter.setAttribute("aria-label", title);
      label.append(meter); group.append(label); count++;
    }
    if (count) group.append(el("p", "fm-note", "Measured pixel fractions; proxies can overlap. Color alone does not establish damage or a grade."));
    return count ? group : null;
  }
  function renderFish(container, event, options = {}) {
    const state = stateForFish(event), a = object(event.analysis);
    container.classList.add("feature-monitor-fish");
    const header = el("div", "fm-heading"); header.append(el("h4", "", "Feature monitoring"), el("span", "fm-source", "Recorded runtime evidence"));
    const comparison = el("div", "fm-comparison");
    const verdictLabel = state.assisted && state.experimental ? "Feature-assisted AI" : state.experimental ? "Experimental AI (unvalidated)" : "Final AI";
    comparison.append(el("div", "", `Model-only: ${state.modelOnly.grade} · ${percent(state.modelOnly.support)}`),
      el("div", "", state.combined.grade === "Ungraded" ? "Final AI verdict · Ungraded" :
        `${verdictLabel}: ${state.combined.grade} · ${percent(state.combined.support)}`),
      el("strong", "", state.colorRejection ? "Color corroborated rejection" : state.changed ? "Supporting evidence changed the grade" : state.mixtureApplied ? "Supporting evidence used · grade unchanged" : "Supporting mixture not applied"));
    globalThis.TambanProvisional?.badge(comparison,globalThis.TambanProvisional.read(event,state.combined.grade));
    const provenance=gradeSources(event);
    const sources=el('div','fm-grade-sources');
    sources.append(entry('Original AI Grade',provenance.original_ai_grade),entry('Human-Verified Grade',provenance.human_verified_grade||'Not reviewed'),entry('Learning-Assisted Grade',provenance.learning_assisted_grade||'Unavailable'));
    if(provenance.learning_suggested_grade&&!provenance.learning_assisted_grade)sources.append(entry('Review suggestion (not an accepted grade)',provenance.learning_suggested_grade));
    container.replaceChildren(header, sources, comparison);
    container.append(el("p", "fm-note", `${human(state.decisionReason)}${state.frameId ? ` · Frame ${state.frameId}` : ""}${state.timestamp ? ` · ${state.timestamp}` : ""}`));
    if (state.warnings.length) { const warnings = el("div", "fm-alert"); warnings.setAttribute("role", "note"); warnings.append(el("strong", "", "Diagnostic inconsistency"));
      const list = el("ul"); state.warnings.forEach(w => list.append(el("li", "", w))); warnings.append(list); container.append(warnings); }
    const matrix = el("div", "fm-table-scroll"), t = el("table", "fm-table compact-results-table fm-matrix"), head = el("thead"), row = el("tr");
    matrix.tabIndex = 0; matrix.setAttribute('aria-label', 'Feature stages; scroll horizontally for all columns');
    for (const text of ["Feature", "Status", "Calculated", "Eligible / mask checks", "Applied to grading"]) { const th = el("th", "", text); th.scope = "col"; row.append(th); }
    head.append(row); t.append(head); const tbody = el("tbody");
    for (const feature of state.features) {
      const tr = el("tr"); tr.dataset.feature = feature.name;
      const name = el("th", "", feature.label); name.scope = "row";
      name.append(el("small", "", feature.policyWeight == null ? "No direct weight" : `${feature.policyWeight}% policy`));
      const status = el("td"); status.append(badge(feature.status));
      tr.append(name, status);
      for (const [index, value] of [feature.calculated, feature.eligible, feature.applied].entries()) { const cell = el("td"); cell.append(stage(value, index > 0 && feature.status === 'Error')); tr.append(cell); }
      tbody.append(tr);
    }
    t.append(tbody); matrix.append(t); container.append(matrix);
    container.append(el("p", "fm-note", "Eligibility describes the active scoring policy. The calibration status and MobileSAM measurement checks are shown in the feature details."));
    for (const feature of state.features) {
      const detail = el("details", "fm-feature-detail"); detail.dataset.feature = feature.name;
      if (options.disclosurePrefix) detail.dataset.disclosureKey = `${options.disclosurePrefix}:monitor:${feature.name}`;
      const summary = el("summary"); summary.append(el("strong", "", feature.label), badge(feature.status), el("span", "fm-summary-reason", human(feature.reason))); detail.append(summary);
      let populated = false;
      const populate = () => { if (!detail.open || populated) return; populated = true;
        const body = el("div", "fm-feature-body"), facts = el("dl", "fm-facts");
        facts.append(entry("Scope", feature.scope), entry("Configured weight", percent(feature.configuredWeight)), entry("Eligible mixture weight", percent(feature.effectiveWeight)),
          entry("Applied mixture weight", percent(feature.appliedWeight)), entry("Calculation", human(feature.measurementReason)),
          entry("Measurement reliability", percent(feature.measurementReliability)), entry("Execution", feature.executionStatus),
          entry("Validation / exclusion", human(feature.reason)), entry("Application", feature.applicationReason)); body.append(facts);
        if (feature.sourceId) facts.append(entry("Measurement source", feature.sourceId));
        if (feature.calibrationSource) facts.append(entry("Calibration source", feature.calibrationSource));
        if (feature.calibrationExclusion) facts.append(entry("Calibration excluded", human(feature.calibrationExclusion)));
        if (feature.runtimeNote) body.append(el("p", "fm-note", feature.runtimeNote));
        body.append(valueTable(feature.raw));
        if (feature.name !== "sam") {
          body.append(table(["Class", "Evidence", "Eligible weighted contribution", "Actual weighted contribution"], grades.map(g => [g,
            feature.evidence[g], feature.candidateContribution[g], feature.actualContribution[g] ?? 0])));
          if (feature.name !== "model2") {
            const influence = feature.influence;
            body.append(el("p", "fm-note", influence.used === true ? `Without this feature: ${influence.grade_without_feature || "Not recorded"}; final-class support change ${format(influence.final_class_support_delta)}; changed class: ${influence.changed_classification ? "Yes" : "No"}.` : "No confirmed grading influence recorded."));
            const calibration = el("dl", "fm-facts"); calibration.append(entry("Method", feature.method), entry("Calibration", feature.provisional ? "Provisional scoring (unvalidated)" : feature.calibration === true ? `Passed · ${feature.calibrationId || "recorded"}` : feature.calibration === false ? "Not validated / inactive" : "Not recorded"), entry("Label scope", human(feature.labelScope)));
            body.append(calibration);
            if (Object.keys(feature.calibrationValidation).length) body.append(valueTable(feature.calibrationValidation));
            if (feature.calibrationFailures.length) body.append(table(['Validation requirement not met'], feature.calibrationFailures.map(reason => [human(reason)])));
            if (feature.calibrationFailures.length && feature.additionalEvidence) body.append(el('p', 'fm-note', `Evidence needed: ${feature.additionalEvidence}`));
            if (Object.keys(feature.normalization).length) body.append(valueTable(feature.normalization));
            if (Object.keys(feature.referenceRanges).length) {
              const distributions=Object.values(feature.referenceRanges).some(value=>value.metrics);
              body.append(distributions?table(["Reference class", "Measurement", "5th percentile", "Median", "95th percentile", "Fish", "Source groups"], referenceDistributionRows(feature.referenceRanges))
                :table(["Reference class", "Minimum", "Median", "Maximum"],Object.entries(feature.referenceRanges).map(([grade,value])=>[grade,value.minimum,value.median,value.maximum])));
            }
          }
        }
        if (feature.name === "size") {
          const full = object(object(a.whole_fish_feature_measurements?.features).size), scoped = object(a.scoped_body_geometry);
          if (Object.keys(full).length) body.append(el("h5", "", "Complete whole-fish geometry"),
            el("p", "", human(full.measurement_reason)), valueTable(object(full.raw_measurements)));
          if (Object.keys(scoped).length) body.append(el("h5", "", human(scoped.measurement_scope)),
            el("p", "", human(scoped.measurement_reason)), valueTable(object(scoped.raw_measurements)));
          const visual = geometryFigure(a, feature); if (visual) body.append(visual);
        }
        if (feature.name === "color") { const colors = colorEvidence(feature); if (colors) body.append(colors); }
        if (["sam", "size", "crack"].includes(feature.name) && options.onInspect) {
          const button = el("button", "button quiet", feature.name === "crack" ? "Inspect surface candidates" : feature.name === "size" ? "Inspect anatomical measurements" : "Inspect fish mask");
          if (feature.name === 'crack' && !((a.whole_fish_surface_damage || a.body_surface_damage || a.surface_damage)?.locations || []).length) { button.disabled = true; button.textContent = 'No localized crack overlay recorded'; }
          button.type = "button"; button.addEventListener("click", () => options.onInspect(feature.name)); body.append(button);
          body.append(el("p", "fm-note", feature.name === "crack" ? "Viewer shows localized native whole-fish surface candidates. Grading references use the recorded normalization protocol. Surface lines are not confirmed cracks without damage-cause validation." : "Source-matched overlays are available only when the original frame and coordinates were retained."));
        }
        detail.append(body);
      };
      detail.addEventListener("toggle", populate);
      detail.open = Boolean(options.expanded?.has(detail.dataset.disclosureKey)); container.append(detail); populate();
    }
    return state;
  }
  const exportDetails={raw:'Raw measurements (JSON)',calculation:'Calculation status',validation:'Validation status',
    configured_weight:'Configured weight (%)',effective_weight:'Effective weight (%)',applied_weight:'Applied weight (%)',
    used:'Used for grading',contribution:'Actual contribution (JSON; support 0-1)',reason:'Reason / exclusion',method:'Measurement method',scope:'Measurement scope',
    reliability:'Measurement reliability factor',eligibility:'Scoring eligibility',evidence:'Class support (JSON)'};
  const exportLabels={model2:'Model 2',size:'Size / H-W',crack:'Crack candidates',color:'Color / HSV',texture:'Texture'};
  const exportMetrics={
    size:[['length_px','Length (px)',['body_region_length_px','fish_length_px']],['width_px','Width (px)',['body_region_max_width_px','max_body_width_px']],
      ['height_width_ratio','H/W ratio',['anatomical_height_to_width_ratio','body_height_to_width_ratio']],['width_length_ratio','W/L ratio',['anatomical_width_to_length_ratio','body_width_to_length_ratio']]],
    crack:[['candidate_count','Candidate count',['candidate_count']],['extent_px','Candidate extent (px; not confirmed fracture length)',['candidate_length_px','estimated_length_px']],
      ['area_ratio','Candidate / sampled area',['candidate_area_to_body_area','candidate_area_to_fish_area']]],
    color:[['mean_hue_deg','Hue (degrees)'],['mean_saturation','Saturation (0-1)'],['mean_value','Brightness / V (0-1)'],
      ['yellow_ratio_proxy','Yellow proxy (0-1)'],['brown_ratio_proxy','Brown proxy (0-1)'],['dark_patch_ratio_proxy','Dark proxy (0-1)'],
      ['body_highlight_contrast','Body brightness contrast (V99 / diffuse V90 minus 1)'],
      ['body_highlight_yellow_fraction','Body yellow fraction outside highlights (0-1)'],
      ['body_highlight_diffuse_warmth','Body diffuse red-blue chromaticity (-1 to 1)'],
      ['body_highlight_specular_fraction','Body specular highlight fraction (0-1)'],
      ['body_highlight_exposure_v90','Body diffuse brightness V90 (0-1)']],
    texture:[['glcm_contrast','GLCM contrast'],['glcm_homogeneity','GLCM homogeneity'],['glcm_energy','GLCM energy'],['glcm_entropy','GLCM entropy'],['lbp_entropy','LBP entropy'],['edge_density_proxy','Edge density proxy']]};
  function exportFieldKeys(){return Object.keys(exportLabels).flatMap(name=>[...Object.keys(exportDetails),...(exportMetrics[name]||[]).map(row=>row[0])].map(key=>`feature_${name}_${key}`));}
  function exportRows(event={}) {
    const a=object(event.analysis),report=object(a.supporting_feature_fusion),state=stateForFish(event);
    return Object.entries(exportLabels).map(([name,label])=>{
      const f=state.features.find(feature=>feature.name===name),c=object(object(report.components)[name]);
      const original=name==='model2'?object(report.original_model2_decision):{};
      const rule=c.used_in_final_decision===true&&c.decision_rule;
      const used=Boolean(rule)||original.used===true||report.contribution_applied===true&&c.eligible===true&&c.used_in_final_decision!==false;
      const raw=f.raw,configured=c.configured_weight??object(object(report.configuration).weights)[name],effective=c.effective_weight;
      const weight=original.used===true?original.applied_weight:used?c.applied_weight??effective:0;
      const contribution=original.used===true?original.actual_weighted_contribution:used?c.actual_weighted_contribution||c.weighted_contribution||{}:{};
      const values={raw:JSON.stringify(raw),calculation:c.calculation_status||(f.calculated?(c.measurement_reliable===false?'calculated_unreliable':'measured'):'unavailable'),
        validation:name==='model2'&&Array.isArray(a.observed_regions)&&!['Head','Body'].every(r=>a.observed_regions.includes(r))?'essential_anatomy_unavailable':c.validation_status||(c.eligible===true?'validated_for_grading':f.calculated?'not_validated_for_grading':'unavailable'),
        configured_weight:finite(configured)?configured*100:'',effective_weight:finite(effective)?effective*100:'',applied_weight:finite(weight)?weight*100:'',
        used:used?'Yes':'No',contribution:JSON.stringify(contribution||{}),reason:rule||c.exclusion_reason||c.reason||f.measurementReason||f.reason||'No recorded feature evidence',
        reliability:c.measurement_reliability??'',eligibility:Object.keys(c).length?(c.eligible?'Yes':'No'):'',
        evidence:JSON.stringify(c.class_evidence||{}),
        method:c.measurement_method||(f.method==='Not recorded'?'':f.method),scope:c.measurement_scope||(String(f.method).startsWith('owned_body_')?'assigned_body_observation_window':f.scope==='Not recorded'?'':f.scope)};
      const metrics=exportMetrics[name]||[];
      const profile=name==='color'&&c.scoring_basis==='experimental_unvalidated'&&raw.owned_color_profile;
      const metricSource=profile?{...raw,yellow_ratio_proxy:profile.yellow_nonspecular_fraction,
        brown_ratio_proxy:profile.brown_nonspecular_fraction,dark_patch_ratio_proxy:profile.dark_nonspecular_fraction}:raw;
      for(const [key,,aliases] of metrics)values[key]=(aliases||[key]).map(alias=>metricSource[alias]).find(finite)??'';
      if(name==='crack'&&values.extent_px===''&&f.calculated) {
        const body=String(f.method).startsWith('owned_body_'),damage=object(a[body?'body_surface_damage':'surface_damage']);
        if(finite(damage.estimated_length_px))values.extent_px=damage.estimated_length_px;
      }
      const titles={...exportDetails,...Object.fromEntries(metrics.map(([key,title])=>[key,title]))};
      return {name,label,values,fields:Object.fromEntries(Object.entries(values).map(([key,value])=>[`${label}: ${titles[key]}`,value]))};
    });
  }
  function exportColumns(event){return Object.assign({},...exportRows(event).map(row=>row.fields));}
  const api = {stateForFish, overview, renderOverview, renderFish, gradeSources, gradeSourceSummary, exportRows, exportColumns, exportFieldKeys, referenceDistributionRows};
  root.TambanFeatureMonitor = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : window);
