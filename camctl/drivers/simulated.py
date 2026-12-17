"""Simulated camera: a synthetic scene with a moving object, realistic PTZ motion
(limited slew speed), and image settings that visibly affect the frames.
Lets the whole system run and be tested with no hardware."""
from __future__ import annotations

import math
import time
from typing import Optional

import numpy as np

from .base import CameraDriver, CameraError
from ..models import CameraSettings, PTZPosition, Frame

MAX_PAN_SPEED = 120.0   # deg/s
MAX_TILT_SPEED = 80.0   # deg/s
MAX_ZOOM_SPEED = 5.0    # x/s


class SimulatedCamera(CameraDriver):
    name = "simulated"
    has_ptz = True

    def __init__(self, camera_id: str = "sim0", display_name: Optional[str] = None,
                 width: int = 640, height: int = 360, fps: float = 15.0,
                 realtime: bool = False, seed: int = 1):
        super().__init__(camera_id, display_name)
        self.width, self.height, self._fps = width, height, fps
        self.realtime = realtime      # if True, move_to blocks for the slew time
        self._index = 0
        self._t0 = time.time()
        self._rng = np.random.default_rng(seed)
        self._target = PTZPosition()
        self._moving_since = None
        self._start_pos = PTZPosition()
        self._sim_clock = 0.0         # deterministic clock when not realtime
        self.object_visible = True
        yy, xx = np.mgrid[0:height, 0:width]
        self._xx, self._yy = xx.astype(np.float32), yy.astype(np.float32)

    def connect(self):
        self.connected = True
        self._t0 = time.time()

    def disconnect(self):
        self.connected = False

    def resolution(self):
        return self.width, self.height

    def fps(self):
        return self._fps

    def apply_settings(self, settings: CameraSettings) -> CameraSettings:
        self._require_connected()
        self.settings = settings.validate()
        self.ptz.zoom = self.settings.zoom
        return self.settings

    # --- PTZ
    def _slew_time(self, a: PTZPosition, b: PTZPosition) -> float:
        return max(abs(b.pan - a.pan) / MAX_PAN_SPEED,
                   abs(b.tilt - a.tilt) / MAX_TILT_SPEED,
                   abs(b.zoom - a.zoom) / MAX_ZOOM_SPEED)

    def move_to(self, position: PTZPosition) -> PTZPosition:
        self._require_connected()
        target = position.clamped()
        duration = self._slew_time(self.ptz, target)
        if self.realtime and duration > 0:
            time.sleep(duration)
        self._sim_clock += duration
        self.ptz = target
        self.settings.zoom = target.zoom
        return self.ptz

    # --- capture
    def _scene(self, t: float) -> np.ndarray:
        h, w = self.height, self.width
        pan, tilt, zoom = self.ptz.pan, self.ptz.tilt, self.ptz.zoom
        # World coordinates: pan shifts horizontally, tilt vertically, zoom scales
        wx = (self._xx - w / 2) / zoom + pan * 8.0
        wy = (self._yy - h / 2) / zoom - tilt * 8.0
        base = np.zeros((h, w, 3), np.float32)
        base[..., 0] = 0.35 + 0.25 * np.sin(wx / 90.0)
        base[..., 1] = 0.40 + 0.25 * np.sin(wy / 70.0 + 1.0)
        base[..., 2] = 0.45 + 0.20 * np.sin((wx + wy) / 120.0 + 2.0)
        grid = ((np.floor(wx / 50) + np.floor(wy / 50)) % 2) * 0.08
        base += grid[..., None]
        if self.object_visible:
            ox = 150.0 * math.sin(t * 0.8)
            oy = 60.0 * math.sin(t * 1.3)
            d2 = (wx - ox) ** 2 + (wy - oy) ** 2
            base[d2 < 30.0 ** 2] = (0.95, 0.2, 0.15)
        return base

    def grab(self) -> Frame:
        self._require_connected()
        t = time.time() - self._t0 if self.realtime else self._sim_clock
        if not self.realtime:
            self._sim_clock += 1.0 / self._fps
        img = self._scene(t)
        s = self.settings
        # exposure/gain/brightness/contrast/saturation
        exposure_gain = 1.0 if s.exposure_ms == 0 else min(4.0, s.exposure_ms / 33.0)
        img = img * exposure_gain * (1.0 + s.gain / 50.0)
        img = (img - 0.5) * (0.5 + s.contrast * 1.0) + 0.5 + (s.brightness - 0.5)
        gray = img.mean(axis=2, keepdims=True)
        img = gray + (img - gray) * (s.saturation * 2.0)
        # white balance tint
        k = (s.white_balance_k - 5500) / 5500.0
        img[..., 0] *= 1.0 + 0.15 * k
        img[..., 2] *= 1.0 - 0.15 * k
        # blur when out of focus (autofocus -> sharp)
        if not s.autofocus:
            blur = int(abs(s.focus - 0.5) * 12)
            if blur:
                kernel = np.ones(2 * blur + 1, np.float32) / (2 * blur + 1)
                img = np.apply_along_axis(lambda r: np.convolve(r, kernel, "same"), 1, img)
        img += self._rng.normal(0, 0.005 + s.gain / 2000.0, img.shape).astype(np.float32)
        out = (np.clip(img, 0, 1) * 255).astype(np.uint8)
        self._index += 1
        return Frame(out, time.time(), self._index, self.camera_id)
