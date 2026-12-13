"""Consistency gates for recorded whole-fish metrology; no pixel substitution."""
import math


def size_issues(raw,method,geometry=None):
    if method=='whole_fish_native_centerline_normals_v1':
        return ['retired_whole_fish_width_method_reanalysis_required']
    finite=lambda v:isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
    length=raw.get('fish_length_px');width=raw.get('max_perpendicular_width_px',raw.get('max_body_width_px'))
    hw=raw.get('anatomical_height_to_width_ratio');wl=raw.get('anatomical_width_to_length_ratio')
    if not all(finite(v) and v>0 for v in (length,width,hw,wl)):
        return ['whole_fish_dimensions_missing_or_nonfinite']
    issues=[]
    if not math.isclose(width/length,wl,rel_tol=1e-5) or not math.isclose(hw*wl,1.,rel_tol=1e-5):
        issues.append('whole_fish_size_ratios_inconsistent')
    median=raw.get('median_perpendicular_width_px')
    if median is not None and (not finite(median) or not 0<median<=width):
        issues.append('whole_fish_width_profile_inconsistent')
    geometry=geometry or {}
    if geometry:
        points=geometry.get('width_axis');tangent=geometry.get('width_tangent_unit')
        if (not isinstance(points,list) or len(points)!=2 or any(not isinstance(p,list) or len(p)!=2
                or not all(finite(v) for v in p) for p in points)):
            return [*issues,'whole_fish_width_endpoints_unavailable']
        vector=[points[1][i]-points[0][i] for i in range(2)];span=math.hypot(*vector)
        if not math.isclose(span+1.,width,abs_tol=.05):
            issues.append('whole_fish_width_disagrees_with_silhouette_transect')
        if tangent is not None and (not isinstance(tangent,list) or len(tangent)!=2
                or not all(finite(v) for v in tangent) or not math.isclose(math.hypot(*tangent),1.,abs_tol=1e-4)
                or span<=0 or abs(sum(a*b for a,b in zip(vector,tangent)))/max(span,1e-12)>1e-4):
            issues.append('whole_fish_width_not_perpendicular_to_spine')
    return issues
