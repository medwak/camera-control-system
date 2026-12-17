from __future__ import annotations

import abc
from typing import Optional

from ..models import CameraSettings, PTZPosition, Frame, CameraInfo


class CameraError(Exception):
    pass


class CameraDriver(abc.ABC):
    """Interface every camera backend implements."""

    name = "base"
    has_ptz = False

    def __init__(self, camera_id: str, display_name: Optional[str] = None):
        self.camera_id = camera_id
        self.display_name = display_name or camera_id
        self.connected = False
        self.settings = CameraSettings()
        self.ptz = PTZPosition()

    # --- lifecycle
    @abc.abstractmethod
    def connect(self) -> None: ...

    @abc.abstractmethod
    def disconnect(self) -> None: ...

    # --- capture
    @abc.abstractmethod
    def grab(self) -> Frame: ...

    @abc.abstractmethod
    def resolution(self) -> tuple: ...

    @abc.abstractmethod
    def fps(self) -> float: ...

    # --- image settings
    @abc.abstractmethod
    def apply_settings(self, settings: CameraSettings) -> CameraSettings:
        """Apply settings, return what was actually applied."""

    # --- PTZ (optional)
    def move_to(self, position: PTZPosition) -> PTZPosition:
        raise CameraError(f"{self.name} driver has no PTZ support")

    def move_relative(self, d_pan: float = 0.0, d_tilt: float = 0.0, d_zoom: float = 0.0) -> PTZPosition:
        cur = self.get_position()
        return self.move_to(PTZPosition(cur.pan + d_pan, cur.tilt + d_tilt, cur.zoom + d_zoom))

    def get_position(self) -> PTZPosition:
        return self.ptz

    def stop(self) -> None:
        pass

    def info(self) -> CameraInfo:
        w, h = self.resolution()
        return CameraInfo(self.camera_id, self.display_name, self.name, w, h,
                          self.fps(), self.has_ptz, self.connected)

    def _require_connected(self):
        if not self.connected:
            raise CameraError(f"camera '{self.camera_id}' is not connected")

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.disconnect()
