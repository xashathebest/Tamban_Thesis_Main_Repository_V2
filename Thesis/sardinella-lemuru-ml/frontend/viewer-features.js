/* Display-only inspection controls. Raw pixels and recorded measurements only. */
(function(root) {
  'use strict';
  const initial = () => ({cracks:false, measurements:false, brightness:false, texture:false, original:false,
    selected:'all', allChosen:false, style:'outline', opacity:.12, colorMode:'fish',crackMode:'mask',compareSplit:.5});
  const states = {upload: initial(), live: initial()};
  const views = {}, images = new WeakMap(), inspectionImages=new WeakMap(); let callbacks = {};
  const finite = v => typeof v === 'number' && Number.isFinite(v);
  const number = (v,digits=2) => finite(v) ? String(Number(v.toFixed(digits))) : 'Unavailable';
  const id = f => String(f?.track_id ?? f?.id ?? f?.fish_id ?? '?');
  const node = (tag, cls, text) => { const e = document.createElement(tag); if(cls)e.className=cls;if(text!=null)e.textContent=text;return e; };

  function sizeIssues(raw={},method,geometry) {
    if(method==='whole_fish_native_centerline_normals_v1')return ['Saved width uses a retired measurement method. Reanalyze this image.'];
    const l=raw.fish_length_px,w=raw.max_perpendicular_width_px??raw.max_body_width_px,hw=raw.anatomical_height_to_width_ratio,wl=raw.anatomical_width_to_length_ratio;
    if(![l,w,hw,wl].every(v=>finite(v)&&v>0))return ['Complete length, width or ratios were not reliably recorded.'];
    const issues=[];
    if(Math.abs(w/l-wl)>1e-5*Math.max(1,wl)||Math.abs(hw*wl-1)>1e-5)issues.push('Recorded width and anatomical ratios disagree. Reanalyze this image.');
    if(raw.median_perpendicular_width_px!=null&&(!finite(raw.median_perpendicular_width_px)||raw.median_perpendicular_width_px<=0||raw.median_perpendicular_width_px>w))issues.push('The width profile is inconsistent with its maximum.');
    if(geometry?.width_axis){
      const p=geometry.width_axis,t=geometry.width_tangent_unit;
      if(p.length!==2||!p.every(v=>Array.isArray(v)&&v.length===2&&v.every(finite)))return [...issues,'Width endpoints are unavailable.'];
      const dx=p[1][0]-p[0][0],dy=p[1][1]-p[0][1],span=Math.hypot(dx,dy);
      if(Math.abs(span+1-w)>.05)issues.push('Width does not match the recorded silhouette transect.');
      if(t&&(!Array.isArray(t)||t.length!==2||!t.every(finite)||Math.abs(Math.hypot(...t)-1)>1e-4||span<=0||Math.abs(dx*t[0]+dy*t[1])/Math.max(span,1e-12)>1e-4))issues.push('Width is not perpendicular to the recorded anatomical spine.');
    }
    return issues;
  }
  function measurementAvailability(fish) {
    const a=fish?.analysis||{},whole=a.whole_fish_feature_measurements,meta=whole?.mask_metadata||{},size=whole?.features?.size||{};
    const codes=[...(meta.feature_mask_blockers||[]),...(meta.context_reliability_reasons||[]),size.measurement_reason||''];
    const text=codes.join(' '),reasons=[];
    if(!whole)reasons.push('Per-fish MobileSAM measurements were not recorded. Reanalyze with fish segmentation enabled.');
    if(meta.clipped||meta.feature_mask_partial_crop||/frame_clipped|out_of_frame/.test(text))reasons.push('The fish is clipped or its source crop is incomplete; full endpoint-to-endpoint dimensions are unavailable.');
    if(/overlap|neighbor|merged|ambiguous/.test(text))reasons.push('Overlapping fish or ambiguous ownership prevent a reliable individual silhouette.');
    if((meta.shared_pixels_excluded||0)>0)reasons.push('Conflicting ownership pixels were excluded. The complete silhouette cannot be measured safely.');
    if(/ownership|native_mask_geometry_checks_failed/.test(text)&&!reasons.some(r=>r.includes('ownership')))reasons.push('Mask ownership validation failed; this fish cannot use uncertain or neighboring pixels.');
    if(/backend_unavailable|segmentation_unavailable|mask_processing_failed|no_candidate|mask_unavailable/.test(text))reasons.push('Per-fish segmentation is unavailable. Reanalyze when MobileSAM is ready.');
    if(meta.stale_source_frame||/source.*mismatch|source_unavailable|exclusive_whole_fish/.test(text)&&size.measurement_reliable!==true)reasons.push('A matching exclusive whole-fish source is unavailable; stale or shared pixels cannot supply measurements.');
    if(size.measurement_reliable===true)reasons.push(...sizeIssues(size.raw_measurements,size.measurement_method,a.whole_fish_geometry_overlay));
    if(size.measurement_reliable!==true&&!reasons.length)reasons.push(String(size.measurement_reason||'The complete anatomical profile is unresolved. Reanalyze this fish.').replaceAll('_',' '));
    return {available:whole&&size.measurement_reliable===true&&!reasons.length,reasons:[...new Set(reasons)],message:[...new Set(reasons)].join(' ')};
  }

  function values(fish) {
    const a=fish?.analysis||{}, whole=!!a.whole_fish_feature_measurements, body=a.whole_fish_feature_measurements||a.body_feature_measurements||{}, mask=body.mask_metadata||{};
    const parent=fish?.source_parent_id??a.quality_inference?.association?.source_parent_id??id(fish);
    let blocked='';
    if(!body.features)blocked='No feature measurements were recorded';
    else if(mask.parent_track_id==null)blocked='Measurement ownership was not recorded';
    else if(String(mask.parent_track_id)!==String(parent))blocked='Measurement ownership does not match this fish';
    else if(mask.stale_source_frame)blocked='Measurements belong to a stale frame';
    else if((mask.context_reliability_reasons||[]).length)blocked=mask.context_reliability_reasons.join('; ');
    else if((mask.feature_mask_blockers||[]).length)blocked=mask.feature_mask_blockers.join('; ');
    else if(!whole&&(mask.body_window_complete!==true||mask.body_window_clipped!==false))blocked='Body observation window is incomplete or clipped';
    else if(mask.feature_pixels_reliable!==true||mask.native_pixels_modified!==false)blocked='Reliable original fish-owned pixels are unavailable';
    const good=!blocked;
    const size=body.features?.size||{}, color=body.features?.color||{};
    const availability=whole?measurementAvailability(fish):null;
    const raw=good&&size.measurement_reliable===true&&(!whole||availability.available)?size.raw_measurements||{}:{};
    const brightness=good&&color.measurement_reliable===true?color.raw_measurements?.mean_value:null;
    return {whole, length:whole?raw.fish_length_px:raw.body_region_length_px,width:whole?raw.max_perpendicular_width_px:raw.body_region_max_width_px,
      medianWidth:whole?raw.median_perpendicular_width_px:null,area:whole?raw.silhouette_area_px:null,
      ratio:whole?raw.anatomical_height_to_width_ratio:raw.body_height_to_width_ratio, widthRatio:whole?raw.anatomical_width_to_length_ratio:raw.body_width_to_length_ratio,
      brightness:finite(brightness)&&brightness>=0&&brightness<=1?brightness:null, sizeReason:availability?.message||blocked||size.measurement_reason||'No reliable anatomical measurements recorded',
      brightnessReason:blocked||color.measurement_reason||'No reliable fish-owned HSV measurement recorded'};
  }
  function refresh(kind) {
    const view=views[kind];if(!view)return;
    const state=states[kind], rows=view.rows||[];
    for(const [key,button] of Object.entries(view.buttons)) button.setAttribute('aria-pressed',String(state[key]));
    view.crackViews.hidden=!state.cracks;view.crackMode.value=state.crackMode;
    view.compareControl.hidden=!state.cracks||state.crackMode!=='compare';view.compareRange.value=String(Math.round(state.compareSplit*100));
    const label=f=>root.operatorFishLabel?.(f,kind) ?? (kind==='live'
      ? (f.fish_number ? `Fish #${f.fish_number}` : 'Analyzing') : `Fish #${id(f)}`);
    const selected=state.selected, signature=JSON.stringify(rows.map(f=>[id(f),label(f)]));
    if(view.signature!==signature) {
      view.signature=signature;view.select.replaceChildren(new Option(kind==='live'?'All analyzed fish':'All fish','all'));
      rows.forEach(f=>view.select.add(new Option(label(f),id(f))));
      if(selected!=='all'&&!rows.some(f=>id(f)===selected))state.selected='all';
    }
    view.select.value=state.selected;
    view.readout.replaceChildren();
    view.ratioLabel.hidden=true;
    if(!state.measurements&&!state.brightness&&!state.cracks&&!state.texture)return;
    const chosen=rows.filter(f=>state.selected==='all'||id(f)===state.selected);
    if(state.measurements&&chosen.length===1) {
      const v=values(chosen[0]);view.ratioLabel.hidden=false;
      view.ratioLabel.textContent=finite(v.ratio)&&finite(v.widthRatio)?`${label(chosen[0])} · ${v.whole?'Whole fish':'Body'} H/W ${number(v.ratio)} · W/L ${number(v.widthRatio)}`:`${label(chosen[0])} · Measurements unavailable: ${v.sizeReason}`;
    }
    if(!chosen.length) {view.readout.append(node('p','',kind==='live'?'Waiting for analyzed fish. Start inspection to record features.':'Run analysis to record fish measurements and brightness.'));return;}
    chosen.slice(0,8).forEach(f=>{
      const v=values(f), row=node('div','vf-fish-readout');row.append(node('strong','',label(f)));
      if(state.measurements&&v.whole){
        const availability=measurementAvailability(f);
        if(!availability.available){const notice=node('div','vf-unavailable');notice.setAttribute('role','status');notice.append(node('strong','','Length / height and width unavailable'));
          for(const reason of availability.reasons)notice.append(node('p','',reason));
          notice.append(node('small','','Valid visible-region color, texture and surface candidates are evaluated separately.'));row.append(notice);}
      }
      if(state.measurements)row.append(node('span','',finite(v.length)?`${v.whole?'Whole fish':'Body'} L ${number(v.length)} px · W ${number(v.width)} px · H/W ${number(v.ratio)} · W/L ${number(v.widthRatio)}`:`Measurements unavailable: ${v.sizeReason.replaceAll('_',' ')}`));
      if(state.measurements&&finite(v.length)&&finite(v.width)){
        const metrics=node('div','vf-metrics');
        for(const [cls,label,value] of [['vf-length','Length / height (H)',v.length],['vf-width','Maximum width (W)',v.width]]){const metric=node('div',cls);metric.append(node('span','',label),node('strong','',`${number(value)} px`));metrics.append(metric);}row.append(metrics);
      }
      if(state.measurements&&v.whole&&finite(v.width))row.append(node('span','',`Silhouette width includes visible fins; it is separate from supplementary Body tissue evidence.${finite(v.medianWidth)?` Median W ${number(v.medianWidth)} px.`:''}${finite(v.area)?` Owned area ${number(v.area)} px².`:''}`));
      if(state.brightness)row.append(node('span','',finite(v.brightness)?`Measured ${v.whole?'whole-fish':'Body'} Brightness ${number(v.brightness*100)}% HSV V across the recorded owned pixels.`:`Measured brightness unavailable: ${v.brightnessReason.replaceAll('_',' ')}`));
      const features=(f.analysis?.whole_fish_feature_measurements||f.analysis?.body_feature_measurements)?.features||{}, report=f.analysis?.supporting_feature_fusion||{};
      for(const name of ['model2','size','crack','color','texture']) {
        const feature=features[name]||{}, component=report.components?.[name]||{};
        const original=name==='model2'&&report.original_model2_decision?.used===true?report.original_model2_decision:null;
        const applied=!!original||component.used_in_final_decision===true;
        const integrity=f.analysis?.head_integrity;
        const missingAnatomy=name==='model2'&&(integrity?.grade_effect==='withhold'||
          !['Head','Body'].every(region=>f.analysis?.observed_regions?.includes(region)));
        const sizeAvailability=name==='size'&&v.whole?measurementAvailability(f):null;
        const reliable=(component.measurement_reliable??feature.measurement_reliable)&&(!sizeAvailability||sizeAvailability.available);
        const detail=node('details','vf-feature-detail');
        const status=missingAnatomy?'Essential anatomy unavailable':applied?'Applied':
          component.eligible===true?'Eligible but unused':reliable?'Measured / estimated':'Unavailable';
        const label=name==='crack'?'Surface candidates':name==='model2'?'Model 2':name;
        detail.append(node('summary','',label+' · '+status));
        const weight=value=>finite(value)?number(value*100)+'%':'Unavailable';
        const configured=component.configured_weight??report.configuration?.weights?.[name];
        const usedWeight=original?.applied_weight??component.applied_weight;
        detail.append(node('p','',`Configured ${weight(configured)} · Effective ${weight(component.effective_weight)} · Applied ${component.decision_rule?'by rule':weight(usedWeight)}`));
        const hypothesis=component.crack_hypothesis;
        if(name==='crack' && hypothesis){
          if (hypothesis.crack_structure) {
            const shape = hypothesis.crack_structure;
            detail.append(node('p','',`Surface shape · ${String(shape.finding).replaceAll('_',' ')}. ${String(shape.reason).replaceAll('_',' ')}. Inspect the original before confirming a split.`));
          }
          if(hypothesis.largest_span_px!=null){
            const limit=finite(hypothesis.span_width_fraction)
              ? `Candidate #${hypothesis.largest_candidate_number} spans ${number(hypothesis.largest_span_px)} px of a ${number(hypothesis.reference_width_px)} px width (${weight(hypothesis.span_width_fraction)}). The experimental Class B cutoff is ${weight(hypothesis.class_b_width_fraction)} (${number(hypothesis.class_b_cutoff_px)} px).`
              : "Reliable width unavailable. The Class B size rule was skipped.";
            detail.append(node('p','',limit+(component.decision_rule==='experimental_single_crack_class_b_v1'?' Class A changed to Class B by this rule.':'')));
          }
          detail.append(node('p','',`Hypothesis score ${number(hypothesis.hypothesis_score,3)} out of 1 · ${hypothesis.candidate_count} retained · ${number(hypothesis.weighted_extent_px)} weighted pixels. Physical damage remains unverified.`));
          detail.append(node('p','',`Density = ${number(hypothesis.weighted_extent_px)} / √${hypothesis.sample_area_px} = ${number(hypothesis.weighted_density,3)}. Branching, shape and two-sided contrast affect each line’s weight.`));
          if(!component.decision_rule && component.surface_pool_factor!=null) detail.append(node('p','',`Shared surface discount factor ${number(component.surface_pool_factor,3)}. Crack and texture share a weight limit because they can measure the same edges.`));
        }
        const basis=component.scoring_basis==='experimental_unvalidated'?'Provisional support':
          component.calibration_validated===true&&component.calibration_protocol_matches===true?'Validated calibration':
          name==='model2'?'Model 2 support':'No matching calibration';
        const reason=component.decision_rule||component.exclusion_reason||original?.reason||component.reason||'No scoring record';
        if(component.measurement_source_id){
          const calibration=component.calibration_exclusion_reason
            ? `Calibration excluded (${component.calibration_exclusion_reason.replaceAll('_',' ')}).`
            : component.scoring_basis==='validated'?'Matching calibration available.':'';
          detail.append(node('p','',[`Source ${component.measurement_source_id}.`,calibration].join(' ')));
        }
        const method=component.measurement_method||component.measurement_reason||sizeAvailability?.message||feature.measurement_reason;
        detail.append(node('p','',[basis,method,reason].filter(Boolean).join(' · ')));
        detail.append(node('pre','',JSON.stringify({raw:component.raw_measurements||feature.raw_measurements||{},class_evidence:component.class_evidence||{},actual_contribution:original?.actual_weighted_contribution||component.actual_weighted_contribution||{}},null,2)));
        row.append(detail);
      }
      const color=features.color?.raw_measurements||{};
      if(state.brightness)row.append(node('span','',`HSV H ${number(color.mean_hue_deg)}° · S ${number(color.mean_saturation)} · V ${number(color.mean_value)}. Yellow / brown / dark regions are descriptive proxies; shadows remain part of the recorded sample.`));
      if(state.texture)row.append(node('span','',`Recorded texture: ${features.texture?.measurement_reason||'unavailable'}. ${v.whole?'Native pixel pairs and neighborhoods across the complete visible fish.':'Legacy Body sample.'}`));
      if(v.whole&&f.analysis?.body_feature_measurements) {
        const supplementary=node('details','vf-feature-detail');supplementary.append(node('summary','','Supplementary Body evidence'));
        supplementary.append(node('pre','',JSON.stringify(f.analysis.body_feature_measurements.features||{},null,2)));row.append(supplementary);
      }
      view.readout.append(row);
    });
    if(chosen.length>8)view.readout.append(node('small','',`${chosen.length-8} more fish; select one above.`));
    if(kind==='live')view.readout.append(node('small','','Live layers use matching analyzed frames only. Values belong to the latest observation; inspect its saved snapshot for a stable aligned view.'));
  }
  function mount(options={}) {
    callbacks=options;
    for(const kind of ['upload','live']) {
      const host=document.querySelector(`[data-viewer-features="${kind}"]`);if(!host)continue;
      const bar=node('div','vf-buttons'), buttons={};
      for(const [key,label] of [['cracks','Crack Detection'],['measurements','Measurements'],['brightness','Brightness / Color'],['texture','Texture']]) {
        const button=node('button','vf-toggle',label);button.type='button';button.dataset.layer=key;button.setAttribute('aria-pressed','false');
        button.addEventListener('click',async()=>{const enabled=!states[kind][key];states[kind][key]=enabled;
          if(enabled&&states[kind].selected==='all'&&!states[kind].allChosen&&views[kind].rows.length) {
            states[kind].selected=id(views[kind].rows[0]);callbacks.onSelect?.(kind,states[kind].selected);
          }
          // Selection callbacks can synchronously redraw using the previous
          // checkbox state. Keep this click's intent across that redraw.
          states[kind][key]=enabled;
          if(enabled&&(key==='cracks'||key==='measurements'))views[kind].evidence.open=true;
          refresh(kind);
          try{await callbacks.onToggle?.(kind,key,enabled);}catch(error){report(kind,String(error.message||error));}});
        buttons[key]=button;bar.append(button);
      }
      const select=node('select','vf-select');select.setAttribute('aria-label',`${kind==='live'?'Camera':'Photo'} feature fish selection`);
      select.addEventListener('change',()=>{states[kind].selected=select.value;states[kind].allChosen=select.value==='all';refresh(kind);callbacks.onSelect?.(kind,select.value);});bar.append(select);
      const crackViews=node('label','vf-crack-view','Crack view '),crackMode=node('select');crackMode.setAttribute('aria-label','Crack inspection view');
      for(const [value,label] of [['original','Original'],['mask','Crack mask'],['candidates','Crack candidates only'],['compare','Compare original vs crack overlay']])crackMode.add(new Option(label,value));
      crackMode.addEventListener('change',()=>{states[kind].crackMode=crackMode.value;states[kind].original=false;
        if(crackMode.value==='compare'){
          const fish=views[kind].rows.find(f=>id(f)===states[kind].selected),a=fish?.analysis||{};
          const width=a.whole_fish_feature_measurements?.mask_metadata?.native_frame_shape?.[1]||a.segmentation?.mask_overlay?.frame_width_px;
          if(finite(width)&&Array.isArray(fish?.bbox))states[kind].compareSplit=Math.max(.15,Math.min(.85,(fish.bbox[0]+fish.bbox[2])/(2*width)));
        }
        refresh(kind);callbacks.onRedraw?.(kind);if(kind==='live')callbacks.onInspect?.(kind,states[kind].selected);});
      crackViews.append(crackMode);bar.append(crackViews);
      const compareControl=node('label','vf-compare-control','Comparison split '),compareRange=node('input');compareRange.type='range';compareRange.min='15';compareRange.max='85';compareRange.value='50';compareRange.setAttribute('aria-label','Original and crack overlay comparison split');
      compareRange.addEventListener('input',()=>{states[kind].compareSplit=Number(compareRange.value)/100;callbacks.onRedraw?.(kind);});compareControl.append(compareRange);bar.append(compareControl);
      const original=node('button','vf-toggle',kind==='live'?'Compare snapshot':'Compare original');original.type='button';original.setAttribute('aria-pressed','false');
      original.addEventListener('click',()=>{states[kind].original=!states[kind].original;original.setAttribute('aria-pressed',String(states[kind].original));if(kind==='live'&&states[kind].original)callbacks.onInspect?.(kind,states[kind].selected);callbacks.onRedraw?.(kind);});buttons.original=original;bar.append(original);
      if(kind==='live') {const inspect=node('button','vf-toggle','Inspect snapshot');inspect.type='button';inspect.addEventListener('click',()=>callbacks.onInspect?.(kind,states[kind].selected));bar.append(inspect);}
      const settings=node('details','vf-settings'), summary=node('summary','','Display settings');settings.append(summary);
      const body=node('div','vf-settings-body');
      const label=node('label','','Crack display '), mode=node('select');mode.setAttribute('aria-label','Crack mask display mode');
      mode.add(new Option('Thin outline','outline'));mode.add(new Option('Subtle support tint','mask'));
      mode.addEventListener('change',()=>{states[kind].style=mode.value;callbacks.onRedraw?.(kind);});label.append(mode);body.append(label);
      const opacity=node('label','','Overlay opacity '), range=node('input');range.type='range';range.min='5';range.max='20';range.value='12';range.setAttribute('aria-label','Feature overlay strength');
      range.addEventListener('input',()=>{states[kind].opacity=Number(range.value)/100;callbacks.onRedraw?.(kind);});opacity.append(range);body.append(opacity);
      const colorLabel=node('label','','Color evidence '), colorMode=node('select');colorMode.setAttribute('aria-label','Color evidence display');
      for(const [label,value] of [['Full fish context','fish'],['Exact feature sample','sample'],['Full fish brightness heatmap (HSV V)','heatmap'],['Measured yellow / brown / dark proxies','proxies']])colorMode.add(new Option(label,value));
      colorMode.addEventListener('change',()=>{states[kind].colorMode=colorMode.value;callbacks.onRedraw?.(kind);});colorLabel.append(colorMode);body.append(colorLabel);
      if(kind==='live')body.append(node('small','','Choose a crack inspection view to open a source-matched frozen snapshot. The camera pipeline continues normally.'));
      body.append(node('small','','Surface candidates are not confirmed cracks. Feature layers do not change grades or camera exposure.'));settings.append(body);bar.append(settings);
      const guide=node('details','vf-guide'), guideTitle=node('summary','','Mask / crack guide');guide.append(guideTitle);
      const example=node('select');example.setAttribute('aria-label','Feature mask example');
      for(const key of ['A_0','A_1','B_0','B_1','C_0','C_1','Rejected_0','Rejected_1'])example.add(new Option(key.replaceAll('_',' '),key));
      const gallery=node('div','vf-guide-gallery');
      const showGuide=()=>{gallery.replaceChildren();for(const [suffix,title] of [['_crop.png','Original photo'],['_mask_PROXY.png','Proxy fish mask'],['_lines_NOT_CRACKS.png','Texture lines · NOT cracks']]) {
        const figure=node('figure'), image=node('img');image.loading='lazy';image.alt=title;image.src=`/assets/feature-guides/${example.value}${suffix}`;
        figure.append(image,node('figcaption','',title));gallery.append(figure);}};
      example.addEventListener('change',showGuide);guide.addEventListener('toggle',()=>{if(guide.open&&!gallery.childElementCount)showGuide();});
      guide.append(example,gallery,node('small','','These supplied examples guide foreground/background and texture interpretation. Proxy masks and line maps are not verified crack labels.'));
      body.append(guide);
      if(typeof body.showPopover==='function') {
        body.popover='auto';
        settings.addEventListener('toggle',()=>{
          if(settings.open) {
            const r=settings.getBoundingClientRect(), width=Math.min(285,innerWidth-24);
            Object.assign(body.style,{position:'fixed',inset:'auto',margin:'0',width:`${width}px`,
              left:`${Math.max(12,Math.min(innerWidth-width-12,r.right-width))}px`,bottom:`${innerHeight-r.top+8}px`,maxHeight:`${Math.max(100,Math.min(420,r.top-24))}px`});
            body.showPopover();
          } else {try{body.hidePopover();}catch{}}
        });
        body.addEventListener('toggle',event=>{if(event.newState==='closed')settings.open=false;});
      }
      const readout=node('div','vf-readout'), status=node('p','vf-status');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
      const evidence=node('details','vf-evidence-panel'), evidenceTitle=node('summary','','Feature evidence and grading');evidence.id=`vf-${kind}-evidence`;
      evidence.append(evidenceTitle,node('p','vf-legend','Cyan: anatomical length / height · Yellow: maximum perpendicular width · Bright dashed red: suspected crack · Solid red: validated crack · Gray: rejected candidate. Whole-fish pixels supply primary features. Body measurements are supplementary; grading requires matching validated calibration.'),readout,status);
      const ratioLabel=node('span','vf-ratio-label');ratioLabel.hidden=true;bar.append(ratioLabel);
      host.replaceChildren(bar);
      const sidebar=kind==='upload'?document.getElementById('upload-workspace-results'):null;
      if(sidebar)sidebar.prepend(evidence);else host.closest('.fish-media-stage').insertAdjacentElement('afterend',evidence);
      views[kind]={host,buttons,select,readout,status,evidence,ratioLabel,crackViews,crackMode,compareControl,compareRange,rows:[]};refresh(kind);
    }
  }
  function update(kind,rows=[],patch={}) {if(!views[kind])return;views[kind].rows=rows;if(!rows.length){states[kind].allChosen=false;states[kind].original=false;states[kind].crackMode='mask';states[kind].compareSplit=.5;views[kind].candidates?.remove();views[kind].candidates=null;}Object.assign(states[kind],patch);refresh(kind);}
  function report(kind,text) {if(views[kind])views[kind].status.textContent=text;}
  function evidence(record,entry,source) {
    const parent=record?.source_parent_id??record?.parent_track_id;
    return !!record&&record.coordinate_space==='original_frame'&&String(record.frame_id)===String(source?.frameId)
      &&record.frame_id!=null&&source?.frameId!=null&&String(parent)===String(entry.sourceParentId??entry.id)
      &&record.feature_pixels_reliable===true&&entry.sourceIdentityVerified!==false
      &&(record.frame_width_px==null||record.frame_width_px===source.width)
      &&(record.frame_height_px==null||record.frame_height_px===source.height);
  }
  function polygons(values,source) {return (Array.isArray(values)?values:[]).filter(p=>Array.isArray(p)&&p.length>=3&&p.length<=4096
    &&p.every(x=>Array.isArray(x)&&x.length===2&&x.every(finite)&&x[0]>=0&&x[1]>=0&&x[0]<=source.width&&x[1]<=source.height));}
  function path(context,contours) {context.beginPath();for(const p of contours){p.forEach(([x,y],i)=>i?context.lineTo(x,y):context.moveTo(x,y));context.closePath();}}
  function validRuns(runs,source) {return Array.isArray(runs)&&runs.length<=262144&&runs.every(r=>Array.isArray(r)&&r.length===3&&r.every(Number.isInteger)&&r[0]>=0&&r[0]<source.height&&r[1]>=0&&r[2]>r[1]&&r[2]<=source.width);}
  function supportPath(context,record,source) {
    if(record?.support_runs!=null) {if(!validRuns(record.support_runs,source))return false;context.beginPath();for(const [y,left,right] of record.support_runs)context.rect(left,y,right-left,1);return record.support_runs.length>0;}
    const contours=polygons(record?.contours,source);if(!contours.length)return false;path(context,contours);return true;
  }
  function inspectionSupport(entry,source) {
    const primary=entry.analysis?.whole_fish_mask_overlay;
    return evidence(primary,entry,source)&&validRuns(primary.support_runs,source)?primary:fishRegion(entry,source);
  }
  function inspectionImage(image,source) {
    if(!image||(image.naturalWidth||image.width)!==source.width||(image.naturalHeight||image.height)!==source.height)return null;
    const signature=`${image.currentSrc||image.src||''}|${source.frameId}|${source.width}x${source.height}`;
    let cached=inspectionImages.get(image);
    if(cached?.signature===signature)return cached.canvas;
    const canvas=document.createElement('canvas');canvas.width=source.width;canvas.height=source.height;
    const context=canvas.getContext('2d',{willReadFrequently:true});context.drawImage(image,0,0,source.width,source.height);
    let pixels;try{pixels=context.getImageData(0,0,source.width,source.height);}catch{return null;}
    for(let i=0;i<pixels.data.length;i+=4){const gray=Math.round(.2126*pixels.data[i]+.7152*pixels.data[i+1]+.0722*pixels.data[i+2]);pixels.data[i]=pixels.data[i+1]=pixels.data[i+2]=gray;}
    context.putImageData(pixels,0,0);inspectionImages.set(image,{canvas,signature});return canvas;
  }
  function crackInspection(context,image,entries,source,display) {
    const mode=display?.crackMode;
    if(!['mask','candidates','compare'].includes(mode))return {active:false,supported:0};
    const gray=inspectionImage(image,source);if(!gray)return {active:false,supported:0,reason:'High-contrast view requires the matching original source image.'};
    const split=comparisonX(source,display);
    context.save();
    if(mode==='compare'){context.beginPath();context.rect(split,0,source.width-split,source.height);context.clip();}
    context.drawImage(gray,0,0,source.width,source.height);
    context.fillStyle=mode==='candidates'?'#080d14':'rgba(2,7,12,.80)';context.fillRect(0,0,source.width,source.height);
    let supported=0;
    for(const entry of entries){const record=inspectionSupport(entry,source);if(!record)continue;
      supported++;if(mode==='candidates')continue;
      context.save();if(supportPath(context,record,source)){context.clip('evenodd');context.drawImage(gray,0,0,source.width,source.height);}context.restore();
    }
    context.restore();return {active:true,supported,mode,split};
  }
  function comparisonX(source,display) {const b=source.viewBounds||[0,0,source.width,source.height];return b[0]+(b[2]-b[0])*Math.max(.15,Math.min(.85,display.compareSplit??.5));}
  function clipCrackComparison(context,source,display) {
    if(display?.crackMode!=='compare')return;
    const split=comparisonX(source,display);context.beginPath();context.rect(split,0,source.width-split,source.height);context.clip();
  }
  function labelPlacement(points,width,height,source,entries,occupied=[]) {
    const blocked=box=>entries.some(entry=>{const record=inspectionSupport(entry,source);
      if(record?.support_runs)return record.support_runs.some(([y,left,right])=>y>=box.y&&y<box.y+box.height&&left<box.x+box.width&&right>box.x);
      const b=entry.bbox;return Array.isArray(b)&&b[0]<box.x+box.width&&b[2]>box.x&&b[1]<box.y+box.height&&b[3]>box.y;
    })||occupied.some(b=>b.x<box.x+box.width&&b.x+b.width>box.x&&b.y<box.y+box.height&&b.y+b.height>box.y);
    const margin=Math.max(3,source.width/300);
    for(const p of [points[0],points.at(-1)])for(const [dx,dy] of [[margin,margin],[margin,-height-margin],[-width-margin,margin],[-width-margin,-height-margin],[-width/2,margin],[-width/2,-height-margin]]){
      const box={x:Math.round(p[0]+dx),y:Math.round(p[1]+dy),width,height};
      const bounds=source.viewBounds||[0,0,source.width,source.height];
      if(box.x>=bounds[0]&&box.y>=bounds[1]&&box.x+width<=bounds[2]&&box.y+height<=bounds[3]&&!blocked(box))return box;
    }
    return null;
  }
  function measurementLabels(context,evidence,source,line,font,entries,occupied=[]) {
    context.save();context.font=`600 ${font}px system-ui`;const labels=[];
    for(const measurement of evidence.lines){
      const text=`${measurement.key==='length'?'L':'W'} ${number(measurement.value)} px`,padding=line*4;
      const box=labelPlacement(measurement.points,Math.ceil(context.measureText(text).width+padding*2),Math.ceil(font+padding*2),source,entries,occupied);
      if(!box)continue;occupied.push(box);labels.push({...box,key:measurement.key,text});
      context.fillStyle='rgba(5,15,24,.94)';context.fillRect(box.x,box.y,box.width,box.height);
      context.fillStyle=measurement.key==='length'?'#39e8ff':'#ffe06c';context.fillText(text,box.x+padding,box.y+padding+font*.85);
    }
    context.restore();return labels;
  }
  function fishRegion(entry,source) {
    const seg=entry.segmentation||entry.analysis?.segmentation||{},r=seg.mask_overlay;
    return r&&entry.sourceIdentityVerified!==false&&entry.frameMatches!==false
      &&r.coordinate_space==='original_frame'&&r.frame_id!=null&&String(r.frame_id)===String(source?.frameId)
      &&String(r.parent_track_id??seg.parent_track_id)===String(entry.sourceParentId??entry.id)
      &&r.frame_width_px===source?.width&&r.frame_height_px===source?.height
      &&r.visual_pixels_exclusive===true&&r.display_only===true&&r.scope==='whole_fish_sam_visual_context'
      &&validRuns(r.support_runs,source)&&r.support_runs.length?r:null;
  }
  function clipFish(context,entry,source) {
    const r=fishRegion(entry,source);if(!r||!supportPath(context,r,source))return false;
    context.clip('evenodd');return true;
  }
  function containsFish(entry,source,x,y) {
    const r=fishRegion(entry,source);if(!r||!finite(x)||!finite(y))return false;
    x=Math.floor(x);y=Math.floor(y);return r.support_runs.some(([row,left,right])=>row===y&&left<=x&&x<right);
  }
  function wholeMask(context,entry,source,line=1,opacity=.12,fill=true) {
    const r=fishRegion(entry,source);if(!r)return false;
    context.save();
    if(!clipFish(context,entry,source)){context.restore();return false;}
    if(fill&&supportPath(context,r,source)){context.fillStyle=entry.color||'#6bcada';context.globalAlpha=Math.min(.18,Math.max(0,opacity));context.fill('evenodd');}
    const contours=polygons(r.contours,source);
    if(contours.length){path(context,contours);context.strokeStyle='#7dd3fc';context.globalAlpha=.75;context.lineWidth=line;context.setLineDash([]);context.stroke();}
    context.restore();return true;
  }
  function clipBody(context,entry,source) {const record=entry.analysis?.body_window_overlay;if(!evidence(record,entry,source)||!supportPath(context,record,source))return false;context.clip('evenodd');return true;}
  function clipFeature(context,entry,source) {const record=entry.analysis?.whole_fish_feature_measurements?entry.analysis?.whole_fish_mask_overlay:entry.analysis?.body_window_overlay;if(!evidence(record,entry,source)||!supportPath(context,record,source))return false;context.clip('evenodd');return true;}
  function brightness(context,image,entry,source,display=states.upload) {
    if(!image||(image.naturalWidth||image.width)!==source.width||(image.naturalHeight||image.height)!==source.height)return false;
    const bodyMode=['sample','proxies'].includes(display.colorMode);
    const whole=!!entry.analysis?.whole_fish_feature_measurements;
    const record=whole?entry.analysis?.whole_fish_mask_overlay:bodyMode?entry.analysis?.body_window_overlay:fishRegion(entry,source);
    if(!record||((whole||bodyMode)&&!evidence(record,entry,source)))return false;
    if(!supportPath(context,record,source))return false;
    const opacity=Math.min(.20,Math.max(.05,display.opacity??.12));
    context.save();context.clip('evenodd');
    if(bodyMode&&fishRegion(entry,source))clipFish(context,entry,source);
    if(display.colorMode!=='heatmap') {
      context.globalAlpha=opacity;
      if(display.colorMode==='proxies'&&record.color_regions) {
        for(const [name,color] of [['yellow_proxy','#facc15'],['brown_proxy','#b47536'],['dark_proxy','#8b93bd']]) {
          if(supportPath(context,record.color_regions[name],source)){context.fillStyle=color;context.fill('evenodd');}
        }
      } else {context.fillStyle='#27d6b4';context.fill('evenodd');}
      context.restore();return true;
    }
    let cached=images.get(image);
    const width=source.width, height=source.height;
    const signature=`${image.currentSrc||image.src||''}|${source.frameId}`;
    if(!cached||cached.width!==width||cached.height!==height||cached.signature!==signature) {
      const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;const c=canvas.getContext('2d',{willReadFrequently:true});c.drawImage(image,0,0,width,height);
      let pixels;try{pixels=c.getImageData(0,0,width,height);}catch{context.restore();return false;}
      for(let i=0;i<pixels.data.length;i+=4){const v=Math.max(pixels.data[i],pixels.data[i+1],pixels.data[i+2])/255;pixels.data[i]=Math.round(255*v);pixels.data[i+1]=Math.round(200*(1-Math.abs(2*v-1)));pixels.data[i+2]=Math.round(255*(1-v));}
      c.putImageData(pixels,0,0);cached={canvas,width,height,signature};images.set(image,cached);
    }
    context.globalAlpha=opacity;context.drawImage(cached.canvas,0,0,source.width,source.height);context.restore();
    return true;
  }
  function bodyMeasurements(context,entry,source,line,font) {
    const record=entry.analysis?.whole_fish_feature_measurements?entry.analysis?.whole_fish_geometry_overlay:entry.analysis?.body_geometry_overlay;if(!evidence(record,entry,source))return false;
    const valid=p=>Array.isArray(p)&&p.length>=2&&p.every(x=>Array.isArray(x)&&x.length===2&&x.every(finite)&&x[0]>=0&&x[1]>=0&&x[0]<=source.width&&x[1]<=source.height);
    if(!valid(record.centerline)||!valid(record.width_axis))return false;
    context.save();if(!clipFeature(context,entry,source)){context.restore();return false;}context.lineWidth=line;context.setLineDash([line*3,line*2]);
    for(const [p,color] of [[record.centerline,'#39e8ff'],[record.width_axis,'#ffe06c']]){context.strokeStyle=color;context.beginPath();p.forEach(([x,y],i)=>i?context.lineTo(x,y):context.moveTo(x,y));context.stroke();}
    context.setLineDash([]);
    for(const [points,color] of [[record.centerline,'#39e8ff'],[record.width_axis,'#ffe06c']])for(const p of [points[0],points[points.length-1]]) {context.fillStyle=color;context.beginPath();context.arc(...p,line*2,0,2*Math.PI);context.fill();}
    context.restore();return true;
  }
  function texture(context,entry,source,line=1) {
    const a=entry.analysis||{},producer=a.whole_fish_feature_measurements||a.body_feature_measurements;
    const record=a.whole_fish_feature_measurements?a.whole_fish_mask_overlay:a.body_window_overlay;
    if(producer?.features?.texture?.measurement_reliable!==true||!evidence(record,entry,source))return false;
    const contours=polygons(record.contours||fishRegion(entry,source)?.contours,source);if(!contours.length)return false;
    context.save();if(!supportPath(context,record,source)){context.restore();return false;}context.clip('evenodd');
    path(context,contours);context.strokeStyle='#c4a0ff';context.lineWidth=line;context.setLineDash([]);context.stroke();context.restore();return true;
  }
  function candidates(kind,items,onPick,selected=null) {
    const view=views[kind];if(!view)return;
    view.candidates?.remove();const panel=node('div','vf-candidates');view.candidates=panel;
    if(states[kind].cracks&&items.length) {
      const label=node('label','','Inspect surface candidate '), select=node('select');select.setAttribute('aria-label','Surface candidate selection');
      select.add(new Option('Choose a candidate',''));
      items.forEach(({entry,candidate})=>select.add(new Option(`Fish #${entry.id} · Candidate ${candidate.index+1} · ${candidate.status}`,candidate.id)));
      select.value=selected||'';select.addEventListener('change',()=>{const picked=items.find(i=>i.candidate.id===select.value);if(picked)onPick(picked);});label.append(select);panel.append(label);
      const picked=items.find(i=>i.candidate.id===selected);
      if(picked){const c=picked.candidate,l=c.location;panel.append(node('p','',`${c.status} · Extent ${number(l.estimated_length_px)} px · Skeleton ${number(l.skeleton_length_px)} px · Confidence ${number(l.confidence)} heuristic · Severity ${c.severity}. ${c.reason}`));}
    }
    view.evidence.append(panel);
  }
  const api={mount,update,report,values,sizeIssues,measurementAvailability,brightness,texture,fishRegion,containsFish,clipFish,wholeMask,clipBody,clipFeature,supportPath,validRuns,bodyMeasurements,evidence,candidates,inspectionSupport,crackInspection,clipCrackComparison,labelPlacement,measurementLabels,get:kind=>states[kind]};root.TambanViewerFeatures=api;
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(typeof globalThis!=='undefined'?globalThis:window);
