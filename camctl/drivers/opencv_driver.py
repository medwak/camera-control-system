"""USB webcam / RTSP / video-file driver using OpenCV. PTZ is digital (crop + zoom)."""
from __future__ import annotations

import time
from typing import Optional, Union

import numpy as np

from .base import CameraDriver, CameraError
from ..models import CameraSettings, PTZPosition, Frame

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None


class OpenCVCamera(CameraDriver):
    name = "opencv"
    has_ptz = True  # digital PTZ

    def __init__(self, camera_id: str, source: Union[int, str] = 0,
                 display_name: Optional[str] = None, width: int = 0, height: int = 0):
        super().__init__(camera_id, display_name)
        if cv2 is None:
            raise CameraError("opencv-python is not installed (pip install opencv-python)")
        self.source = source
        self._req_size = (width, height)
        self._cap = None
        self._index = 0

    def connect(self):
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            raise CameraError(f"cannot open camera source {self.source!r}")
        if self._req_size[0] and self._req_size[1]:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._req_size[0])
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._req_size[1])
        self._cap = cap
        self.connected = True

    def disconnect(self):
        if self._cap is not None:
            self._cap.release()
        self._cap = None
        self.connected = False

    def resolution(self):
        if self._cap is None:
            return self._req_size
        return (int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))

    def fps(self):
        return float(self._cap.get(cv2.CAP_PROP_FPS)) if self._cap is not None else 0.0

    def apply_settings(self, settings: CameraSettings) -> CameraSettings:
        self._require_connected()
        s = settings.validate()
        c = self._cap
        # Hardware props: drivers silently ignore unsupported ones.
        c.set(cv2.CAP_PROP_BRIGHTNESS, s.brightness)
        c.set(cv2.CAP_PROP_CONTRAST, s.contrast)
        c.set(cv2.CAP_PROP_SATURATION, s.saturation)
        c.set(cv2.CAP_PROP_GAIN, s.gain)
        c.set(cv2.CAP_PROP_AUTOFOCUS, 1 if s.autofocus else 0)
        if not s.autofocus:
            c.set(cv2.CAP_PROP_FOCUS, s.focus * 255)
        if s.exposure_ms > 0:
            c.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)   # manual (V4L2 convention)
            c.set(cv2.CAP_PROP_EXPOSURE, s.exposure_ms)
        else:
            c.set(cv2.CAP_PROP_AUTO_EXPOSURE, 3)   # auto
        c.set(cv2.CAP_PROP_WB_TEMPERATURE, s.white_balance_k)
        self.settings = s
        self.ptz.zoom = s.zoom
        return s

    def move_to(self, position: PTZPosition) -> PTZPosition:
        self._require_connected()
        self.ptz = position.clamped()
        self.settings.zoom = self.ptz.zoom
        return self.ptz

    def _digital_ptz(self, img: np.ndarray) -> np.ndarray:
        z = self.ptz.zoom
        if z <= 1.0 and self.ptz.pan == 0 and self.ptz.tilt == 0:
            return img
        h, w = img.shape[:2]
        cw, ch = int(w / z), int(h / z)
        cx = w / 2 + (self.ptz.pan / 180.0) * (w / 2 - cw / 2)
        cy = h / 2 - (self.ptz.tilt / 90.0) * (h / 2 - ch / 2)
        x0 = int(np.clip(cx - cw / 2, 0, w - cw))
        y0 = int(np.clip(cy - ch / 2, 0, h - ch))
        return cv2.resize(img[y0:y0 + ch, x0:x0 + cw], (w, h))

    def grab(self) -> Frame:
        self._require_connected()
        ok, bgr = self._cap.read()
        if not ok:
            raise CameraError("failed to read frame")
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        self._index += 1
        return Frame(self._digital_ptz(rgb), time.time(), self._index, self.camera_id)
