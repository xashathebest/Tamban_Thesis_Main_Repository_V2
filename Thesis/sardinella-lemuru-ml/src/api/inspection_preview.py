"""Pixel-only previews. No inference, grade mutation or calibration promotion."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from fastapi.responses import Response

from src.inference.inspection_runtime import preview_inspection

router=APIRouter(prefix="/api/inspection",tags=["inspection"])


class PreviewRequest(BaseModel):
    token: str = Field(min_length=16,max_length=100)
    settings: dict = Field(default_factory=dict)
    include_images: bool = True


@router.post("/preview")
def preview(request: PreviewRequest):
    try:
        return preview_inspection(request.token,request.settings,include_images=request.include_images)
    except KeyError as error:
        raise HTTPException(410,str(error)) from error
    except (ValueError,TypeError) as error:
        raise HTTPException(422,str(error)) from error


@router.get("/configuration")
def configuration():
    from dataclasses import asdict
    from src.features.masked_damage import DamageSettings
    return {"defaults":asdict(DamageSettings()),"validated_configuration":None,
            "validation_status":"No independently validated crack configuration is installed."}


@router.post("/export")
def export_preview(request: PreviewRequest):
    """Portable pixel diagnostics, separate from immutable recorded grading."""
    import base64
    import io
    import json
    import zipfile
    import cv2
    from src.inference.inspection_runtime import PREVIEWS, decode_runs
    try:
        data=preview_inspection(request.token,request.settings)
        arrays,_=PREVIEWS.get(request.token)
        output=io.BytesIO()
        with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
            for key in ("original_image","grayscale_image"):
                archive.writestr(key+".png",base64.b64decode(data.pop(key).split(",",1)[1]))
            damage = data["damage"]
            empty = arrays[1] & False
            for name,mask in (("owned_mask",arrays[1]),("accepted_damage_mask",decode_runs(damage["binary_mask"])),
                              ("linear_crack_mask",decode_runs(damage["linear_crack_mask"]) if "linear_crack_mask" in damage else empty),
                              ("body_opening_mask",decode_runs(damage["body_openings"]["binary_mask"]) if "body_openings" in damage else empty),
                              ("uncertain_damage_mask",decode_runs(data["damage"]["uncertain_mask"]))):
                ok,png=cv2.imencode(".png",mask.astype("uint8")*255)
                if ok:archive.writestr(name+".png",png.tobytes())
            data["research_role"]="diagnostic_only_not_calibration_or_independent_test"
            data["recorded_grading"]="Export the fish event/CSV for the recorded final grade and feature utilization; this preview never modifies it."
            archive.writestr("pixel_inspection.json",json.dumps(data,indent=2,allow_nan=False))
        return Response(output.getvalue(),media_type="application/zip",headers={"Content-Disposition":'attachment; filename="fish-pixel-inspection.zip"'})
    except KeyError as error:
        raise HTTPException(410,str(error)) from error
    except (ValueError,TypeError) as error:
        raise HTTPException(422,str(error)) from error
