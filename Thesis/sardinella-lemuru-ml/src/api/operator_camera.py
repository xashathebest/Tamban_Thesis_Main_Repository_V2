"""Backend device discovery and an idle-only, time-limited camera test."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from threading import Event, Thread
from time import monotonic


def directshow_catalog(include_modes):
    # Run the COM graph in a disposable process. Some USB/virtual camera
    # drivers retain a handle until their COM apartment is destroyed.
    from pygrabber.dshow_graph import FilterGraph
    names = FilterGraph().get_input_devices()
    devices = []
    for index, name in enumerate(names):
        modes = set()
        if include_modes:
            try:
                graph = FilterGraph()
                graph.add_video_input_device(index)
                for fmt in graph.get_input_device().get_formats():
                    for key in ("min_framerate", "max_framerate"):
                        width, height, fps = int(fmt["width"]), abs(int(fmt["height"])), round(fmt[key], 2)
                        if width > 0 and height > 0 and 0 < fps <= 500:
                            modes.add((width, height, fps))
            except Exception:
                # Connected devices can refuse capabilities while busy.
                pass
        devices.append(dict(index=index, name=name, available=True, modes=sorted(modes, reverse=True)))
    return devices


def discover(service, *, modes=True):
    if os.name == "nt" and service._requested_capture_backend() in (None, "dshow"):
        try:
            run = subprocess.run([sys.executable, "-m", "src.api.operator_camera", str(int(modes))],
                                 capture_output=True, timeout=12, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            devices = json.loads(run.stdout.decode("ascii").splitlines()[-1])
            for item in devices:
                item["active"] = service.has_live_worker() and item["index"] == service.camera_index
            return dict(devices=devices, configured_camera_index=service.camera_index,
                        active=service.has_live_worker(), scan_limit=len(devices), backend="dshow")
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            pass
    result = service.camera_devices()
    result["devices"] = [item for item in result["devices"] if item["available"]]
    if sys.platform.startswith("linux"):
        from pathlib import Path
        for item in result["devices"]:
            path = Path(f"/sys/class/video4linux/video{item['index']}/name")
            if path.is_file():
                item["name"] = path.read_text().strip()
    return result


def set_format(capture, cv2, mode):
    if not mode:
        return
    width, height, fps = mode
    for key, value in ((cv2.CAP_PROP_FRAME_WIDTH, width), (cv2.CAP_PROP_FRAME_HEIGHT, height),
                       (cv2.CAP_PROP_FPS, fps)):
        capture.set(key, value)
    actual = [capture.get(key) for key in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FPS)]
    if not all(abs(value - requested) < tolerance for value, requested, tolerance in zip(actual, mode, (.5, .5, .2))):
        raise ValueError("Camera declined the requested resolution or FPS. Choose device defaults and retry.")


def orient(frame, angle, cv2):
    if not angle:
        return frame
    return cv2.rotate(frame, {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
                              270: cv2.ROTATE_90_COUNTERCLOCKWISE}[angle])


def thumbnail(frame, bbox, cv2):
    """Optional, bounded crop of the actual counting frame."""
    import base64
    try:
        left, top, right, bottom = (max(0, round(x)) for x in bbox)
        crop = frame[top:bottom, left:right]
        if not crop.size:
            return {}
        scale = min(1., 180 / max(crop.shape[:2]))
        crop = cv2.resize(crop, (max(1, round(crop.shape[1]*scale)), max(1, round(crop.shape[0]*scale))))
        ok, encoded = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 79])
        if ok:
            return {"thumbnail": "data:image/jpeg;base64," + base64.b64encode(encoded).decode("ascii")}
    except (ValueError, TypeError, cv2.error):
        pass
    return {}


class CameraTest:
    """No inference, recording or tracking. Lifecycle guarded by the app's model lock."""
    def __init__(self):
        self.worker = None
        self.stop = Event()
        self.frame = None
        self.error = None
        self.touched = 0.

    @property
    def active(self):
        return self.worker is not None and self.worker.is_alive()

    def close(self):
        self.stop.set()
        if self.active:
            self.worker.join(timeout=4)
        if self.active:
            raise TimeoutError("Waiting for the camera driver to release the device. Retry shortly.")
        self.frame = None

    def start(self, service):
        self.close()
        self.error = None
        self.touched = monotonic()
        self.stop.clear()
        self.worker = Thread(target=self._run, args=(service,), name="camera-test", daemon=True)
        self.worker.start()

    def _run(self, service):
        import cv2
        capture = None
        try:
            capture, _ = service._open_capture(cv2)
            if capture is None:
                raise ValueError("Camera unavailable. Close other camera apps, check permissions and reconnect.")
            while not self.stop.is_set() and monotonic() - self.touched < 10:
                ok, frame = capture.read()
                if not ok or frame is None:
                    raise ValueError("Camera stopped sending frames. Reconnect the camera.")
                frame = orient(frame, service.orientation, cv2)
                ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                if ok:
                    self.frame = jpeg.tobytes()
                self.stop.wait(.075)
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.frame = None
            if capture is not None:
                capture.release()


if __name__ == "__main__":
    print(json.dumps(directshow_catalog(sys.argv[1] == "1")))
