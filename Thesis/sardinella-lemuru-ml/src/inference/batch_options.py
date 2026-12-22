"""Opt-in quality batch experiments. Read once so a session cannot change modes."""
import os

_SUPPORTED = {"transects", "sam_input", "nvml", "surface"}
ENABLED = frozenset(
    item.strip() for item in os.environ.get("FISH_EXPERIMENTAL_BATCH_OPTIONS", "").split(",")
) & _SUPPORTED

TRANSECTS = "transects" in ENABLED
SAM_INPUT = "sam_input" in ENABLED
NVML = "nvml" in ENABLED
SURFACE = "surface" in ENABLED
