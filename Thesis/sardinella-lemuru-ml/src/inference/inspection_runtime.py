"""Shared static/live visible-pixel extraction with bounded interactive caching."""
from __future__ import annotations
from src.inference.inspection_timing import stage, timed

import base64
from collections import OrderedDict
from copy import deepcopy
from dataclasses import asdict
import secrets
from threading import RLock
from time import monotonic, perf_counter

import cv2
import numpy as np

from src.features.color import ColorSettings, color_summary_from_maps
from src.features.texture import TextureSettings, texture_features_from_gray
from src.features.fish_surface import pixel_runs
from src.features.masked_damage import DamageSettings, analyze_masked_damage
from src.features.scoped_geometry import measure_visible_geometry
from src.features.pixel_records import FrozenSequence


class InspectionPreviewCache:
    def __init__(self, maximum_bytes=128*1024*1024, ttl=1800, maximum_items=128):
        # Array bytes omit the ownership/geometry tree. Limit both populations.
        if type(maximum_items) is not int or maximum_items < 1:
            raise ValueError("Preview cache must have a positive item limit")
        self.maximum_items = maximum_items
        self.maximum_bytes, self.ttl = maximum_bytes, ttl
        self.items, self.bytes, self.lock = OrderedDict(), 0, RLock()

    def put(self, image, owned, body, head, metadata):
        arrays = [np.array(a, copy=True) if a is not None else None for a in (image,owned,body,head)]
        size = sum(a.nbytes for a in arrays if a is not None)
        if size>self.maximum_bytes:
            return None
        for a in arrays:
            if a is not None:
                a.flags.writeable=False
        token = secrets.token_urlsafe(24)
        with self.lock:
            self._expire()
            while self.items and (self.bytes+size>self.maximum_bytes or len(self.items)>=self.maximum_items):
                self.bytes-=self.items.popitem(last=False)[1][1]
            self.items[token]=(monotonic(),size,arrays,deepcopy(metadata))
            self.bytes+=size
        return token

    def _expire(self):
        for token in list(self.items):
            if monotonic()-self.items[token][0]>self.ttl:
                self.bytes-=self.items.pop(token)[1]

    def get(self, token):
        with self.lock:
            self._expire()
            item=self.items.get(token)
            if item is None:
                raise KeyError("Inspection pixel cache expired; analyze the image again.")
            self.items.move_to_end(token)
            return item[2],deepcopy(item[3])


PREVIEWS=InspectionPreviewCache()


def decode_runs(record):
    shape=record.get("shape")
    if not isinstance(shape,(list,tuple)) or len(shape)!=2 or any(not isinstance(v,int) or v<1 for v in shape) or shape[0]*shape[1]>40_000_000:
        raise ValueError("Invalid cached mask dimensions.")
    mask=np.zeros(shape,bool)
    for row,start,length in record.get("runs",[]):
        if not all(isinstance(v,int) for v in (row,start,length)) or not (0<=row<shape[0] and 0<=start<shape[1] and 0<length<=shape[1]-start):
            raise ValueError("Invalid cached mask run.")
        mask[row,start:start+length]=True
    return mask


def _part_mask(parts, region, shape, origin=(0,0)):
    result=np.zeros(shape,np.uint8)
    for part in parts:
        if getattr(part,"region",None)!=region or getattr(part,"confidence",0)<.25:
            continue
        polygon=getattr(part,"mask",None)
        if polygon is None:
            # Detector boxes provide anatomical context only. Intersect with
            # owned fish pixels downstream; never call this a complete Body.
            bbox=getattr(part,"bbox",None)
            if bbox is not None and len(bbox)==4 and np.isfinite(bbox).all():
                x1,y1,x2,y2=np.asarray(bbox)-np.tile(origin,2)
                left,top=max(0,int(np.ceil(x1))),max(0,int(np.ceil(y1)))
                right,bottom=min(shape[1],int(np.floor(x2))+1),min(shape[0],int(np.floor(y2))+1)
                if right>left and bottom>top:result[top:bottom,left:right]=1
            continue
        points=np.asarray(polygon,dtype=float)
        if points.ndim==2 and points.shape[1]==2 and len(points)>=3 and np.isfinite(points).all():
            cv2.fillPoly(result,[np.rint(points-np.asarray(origin)).astype(np.int32)],1)
    return result.astype(bool) if result.any() else None


def _png(image):
    success,data=cv2.imencode(".png",image,[cv2.IMWRITE_PNG_COMPRESSION,2])
    return "data:image/png;base64,"+base64.b64encode(data).decode("ascii") if success else None


def measure_inspection(image_rgb, owned, *, body=None, head=None, metadata=None, profile="image", cache=True):
    started=perf_counter()
    metadata=dict(metadata or {})
    owned=np.asarray(owned,bool)
    if owned.ndim != 2 or image_rgb.shape[:2] != owned.shape:
        raise ValueError("Owned mask must align with the original fish pixels.")
    if metadata.get("ownership_ambiguous") or metadata.get("identity_mismatch"):
        owned=np.zeros_like(owned)
    bounds=metadata.get("crop_bounds",[0,0,owned.shape[1],owned.shape[0]])
    geometry=measure_visible_geometry(owned,body_mask=body,metadata=metadata,offset=bounds[:2])
    geometry_ms=(perf_counter()-started)*1000
    damage=timed("masked_damage")(analyze_masked_damage)(image_rgb,owned,body_mask=body,head_mask=head,metadata=metadata)
    damage_ms=(perf_counter()-started)*1000-geometry_ms
    color={"calculated":False, "values":{}, "reason":"No owned pixels."}
    texture={"calculated":False,"values":{},"reason":"No intact owned texture pixels."}
    color_start=perf_counter()
    color_ms=texture_ms=0.
    if owned.any():
        settings=ColorSettings()
        with stage("visible_color_conversion"):
            rgb_float=image_rgb.astype(np.float32)/255.
            hsv=cv2.cvtColor(rgb_float,cv2.COLOR_RGB2HSV)
            lightness=cv2.cvtColor(rgb_float,cv2.COLOR_RGB2LAB)[...,0]
        with stage("visible_hsv_statistics"):
            values,(yellow,brown,dark,specular,_)=color_summary_from_maps(hsv,lightness,owned,settings)
        values={k:v if not isinstance(v,float) or np.isfinite(v) else None for k,v in values.items()}
        values.update(yellow_coverage_percent=100*float(yellow.sum()/owned.sum()), brown_coverage_percent=100*float(brown.sum()/owned.sum()),
                      specular_coverage_percent=100*float(specular.sum()/owned.sum()), valid_fish_pixels=int(owned.sum()))
        color={"calculated":True,"values":values,"measurement_reliability":.8 if specular.sum()/owned.sum()<.25 else .4,
               "calibration_validated":False,"scope":"visible_owned_surface", "color_protocol":"opencv_float32_hsv_lab_v1", "reason":"HSV coverage; dark luminance does not also count as yellowing.",
               "masks":{name:{"encoding":"row_runs","shape":list(owned.shape),"runs":FrozenSequence(pixel_runs(mask))} for name,mask in (("yellow",yellow),("brown",brown),("dark",dark),("specular",specular))}}
        color_ms=(perf_counter()-color_start)*1000
        texture_start=perf_counter()
        # Remove candidate pixels and their immediate neighborhoods from texture.
        damage_mask=damage.get("overlay_mask",np.zeros_like(owned)).astype(bool)
        intact=owned & ~(cv2.dilate(damage_mask.astype(np.uint8),np.ones((3,3),np.uint8))>0)
        gray=cv2.cvtColor(image_rgb,cv2.COLOR_RGB2GRAY).astype(np.float32)/255.
        scale=min(1.,(512 if profile=="conveyor" else 768)/max(owned.shape))
        if scale<1:
            size=(max(1,round(owned.shape[1]*scale)),max(1,round(owned.shape[0]*scale)))
            mass=cv2.resize(intact.astype(np.float32),size,interpolation=cv2.INTER_AREA)
            gray=cv2.resize(gray*intact,size,interpolation=cv2.INTER_AREA)/np.maximum(mass,1e-6)
            intact=mass>=.999
        if intact.sum()>=64:
            texture_values=timed("visible_texture")(texture_features_from_gray)(gray,intact,TextureSettings())
            texture_values={k:v for k,v in texture_values.items() if not isinstance(v,float) or np.isfinite(v)}
            texture={"calculated":True,"values":texture_values,"scope":"owned_surface_excluding_suspected_damage",
                     "analysis_scale":scale,"scale_protocol":"bounded_768_image_512_conveyor_v1", "calibration_validated":False,
                     "measurement_reliability":.75,"reason":"GLCM, LBP and gradients; damage excluded to limit duplicate evidence."}
        texture_ms=(perf_counter()-texture_start)*1000
    for record in (geometry,damage,color,texture):
        record.update({k:metadata[k] for k in ("frame_id","parent_track_id","frame_width_px","frame_height_px","crop_bounds") if k in metadata})
    geometry["visualization"]={**geometry.get("visualization",{}),**{k:metadata[k] for k in ("frame_id","parent_track_id","frame_width_px","frame_height_px") if k in metadata}}
    serial_damage={k:v for k,v in damage.items() if k!="overlay_mask"}
    serial_damage["coordinate_space"]="crop_local_native_pixels"
    result={"schema_version":"inspection_evidence_v1","execution_profile":profile,"source":metadata,
        "geometry":geometry,"crack":serial_damage,"color":color,"texture":texture,
        "performance":{"geometry_ms":geometry_ms,"damage_ms":damage_ms,"color_ms":color_ms,"texture_ms":texture_ms,"color_texture_ms":(perf_counter()-color_start)*1000,
                       "total_ms":(perf_counter()-started)*1000,"models_rerun":False}}
    if cache and owned.any():
        result["preview_token"]=PREVIEWS.put(image_rgb,owned,body,head,{**metadata,"geometry":geometry,"color":color})
    result["performance"]["total_ms"]=(perf_counter()-started)*1000
    return result


@timed("visible_inspection")
def inspect_model_observation(crop_bgr, parts, *, feature_mask=None, metadata=None, mask_context=None,
                              track_id=None, frame_id=None, bounds=None, frame_shape=None, profile="image"):
    metadata=dict(metadata or {})
    local_parts=parts
    image=crop_bgr
    owned=feature_mask
    origin=(0,0)
    if bounds is not None:
        bounds=list(bounds) if not hasattr(bounds,"x1") else [bounds.x1,bounds.y1,bounds.x2,bounds.y2]
    else:
        bounds=[0,0,image.shape[1],image.shape[0]]
    provider=getattr(mask_context,"_experimental",None)
    if provider is not None:
        metadata["mask_backend"]="mobilesam_experimental"
        from src.inference.surface_evidence import measure_owned_surface
        surface=measure_owned_surface(provider,track_id,include_damage=False)
        brightness=surface.get("brightness",{})
        encoding=brightness.get("owned_mask")
        owned=None
        metadata.update(brightness.get("mask_metadata",{}))
        if encoding and encoding.get("runs"):
            owned=decode_runs(encoding)
            new_bounds=brightness["crop_bounds"]
            origin=(new_bounds[0]-bounds[0],new_bounds[1]-bounds[1])
            bounds=new_bounds
            image=provider.frame[bounds[1]:bounds[3],bounds[0]:bounds[2]]
    if owned is None or owned.shape!=image.shape[:2]:
        owned=np.zeros(image.shape[:2],bool)
    body=_part_mask(local_parts,"Body",owned.shape,origin)
    head=_part_mask(local_parts,"Head",owned.shape,origin)
    frame_shape=frame_shape or image.shape
    metadata.update(frame_id=frame_id,parent_track_id=track_id,crop_bounds=bounds,
                    frame_width_px=frame_shape[1],frame_height_px=frame_shape[0])
    metadata["body_anatomical_polygon"]=any(getattr(p,"region",None)=="Body" and getattr(p,"mask",None) is not None for p in parts)
    metadata["body_context_source"]="anatomical_polygon" if metadata["body_anatomical_polygon"] else "detector_context_intersected_with_owned_pixels"
    metadata["body_complete"]=bool(metadata["body_anatomical_polygon"] and body is not None and not (body[0].any() or body[-1].any() or body[:,0].any() or body[:,-1].any())
                                    and np.count_nonzero(body & owned)>=.95*np.count_nonzero(body))
    metadata["body_clipped"]=body is not None and not metadata["body_complete"]
    regions={getattr(p,"region",None) for p in parts if getattr(p,"confidence",0)>=.25}
    metadata["clipped"]=bool(metadata.get("clipped") or (bounds[0]<=0 and owned[:,0].any()) or
        (bounds[1]<=0 and owned[0].any()) or (bounds[2]>=frame_shape[1] and owned[:,-1].any()) or
        (bounds[3]>=frame_shape[0] and owned[-1].any()))
    metadata["whole_fish_complete"]=bool({"Head","Body","Tail"}.issubset(regions) and not metadata.get("clipped")
                                           and not metadata.get("ambiguous_pixel_count") and owned.any())
    result=measure_inspection(cv2.cvtColor(image,cv2.COLOR_BGR2RGB),owned,body=body,head=head,metadata=metadata,profile=profile)
    if provider is not None and track_id in getattr(provider,"_surface_results",{}):
        damage=deepcopy(result["crack"])
        damage["overlay_mask"]=decode_runs(damage["binary_mask"]).astype(np.uint8)*255
        provider._surface_results[track_id]["surface_damage"]=damage
    return result


class TrackMeasurements:
    """Select real observations; never project old mask coordinates onto new frames."""
    def __init__(self):
        self.tracks={}

    @staticmethod
    def rank(record):
        geometry=record.get("geometry",{})
        scope=geometry.get("measurement_scope")
        return ({"complete_whole_fish":3,"complete_anatomical_body":2,"partial_visible_body":1,"partial_visible_fish":0}.get(scope,-1),
                geometry.get("measurement_reliability",0),geometry.get("values",{}).get("visible_silhouette_area_px",0))

    def observe(self,track_id,record):
        previous=self.tracks.get(track_id)
        positive=(previous or {}).get("positive_damage")
        damage=record.get("crack",{})
        if not (previous or {}).get("finalized") and damage.get("assessment_reliable") and damage.get("accepted_candidate_count",0)>0:
            if positive is None or damage.get("measurement_reliability",0)>positive["crack"].get("measurement_reliability",0):
                positive={"crack":deepcopy(damage),"source":deepcopy(record.get("source",{})),"preview_token":record.get("preview_token")}
        if previous is None or (not previous.get("finalized") and self.rank(record)>self.rank(previous["best"])):
            self.tracks[track_id]={"best":deepcopy(record),"observations":(previous or {}).get("observations",0)+1,"finalized":False,"positive_damage":positive}
        elif not previous.get("finalized"):
            previous["observations"]+=1
            previous["positive_damage"]=positive
        current=self.tracks[track_id]
        return {**deepcopy(current["best"]),"track_measurements":{"observations":current["observations"],"finalized":current["finalized"],
            "selected_frame_id":current["best"].get("source",{}).get("frame_id"),"current_frame_id":record.get("source",{}).get("frame_id"),
            "overlay_requires_selected_frame":True},"positive_damage_observation":deepcopy(current.get("positive_damage"))}

    def finalize(self,track_id):
        if track_id in self.tracks:
            self.tracks[track_id]["finalized"]=True


def preview_inspection(token, options=None, *, include_images=True):
    arrays,metadata=PREVIEWS.get(token)
    image,owned,body,head=arrays
    settings=DamageSettings(**(options or {}))
    damage=analyze_masked_damage(image,owned,body_mask=body,head_mask=head,metadata=metadata,settings=settings)
    result={"damage":{k:v for k,v in damage.items() if k!="overlay_mask"},"geometry":metadata.get("geometry"),
            "color":metadata.get("color"),"source":{k:v for k,v in metadata.items() if k not in {"geometry","color"}},
            "settings":asdict(settings),"experimental":True,"grade_modified":False,"models_rerun":False}
    # Slider changes reuse the same decoded images in the browser.
    if include_images:
        gray=cv2.cvtColor(image,cv2.COLOR_RGB2GRAY)
        rgba=np.dstack((gray,gray,gray,owned.astype(np.uint8)*255))
        result.update(original_image=_png(cv2.cvtColor(image,cv2.COLOR_RGB2BGR)),grayscale_image=_png(rgba))
    return result
