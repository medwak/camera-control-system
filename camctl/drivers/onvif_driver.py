"""ONVIF IP camera driver (real mechanical PTZ). Video comes from the camera's RTSP stream via OpenCV.
Requires: pip install onvif-zeep opencv-python"""
from __future__ import annotations

import time
from typing import Optional

from .base import CameraError
from .opencv_driver import OpenCVCamera, cv2
from ..models import CameraSettings, PTZPosition

try:
    from onvif import ONVIFCamera
except ImportError:  # pragma: no cover
    ONVIFCamera = None


class ONVIFCameraDriver(OpenCVCamera):
    name = "onvif"
    has_ptz = True

    def __init__(self, camera_id: str, host: str, port: int = 80, user: str = "admin",
                 password: str = "", rtsp_url: Optional[str] = None,
                 display_name: Optional[str] = None):
        if ONVIFCamera is None:
            raise CameraError("onvif-zeep is not installed (pip install onvif-zeep)")
        super().__init__(camera_id, rtsp_url or "", display_name)
        self.host, self.port, self.user, self.password = host, port, user, password
        self._onvif = self._media = self._ptz_svc = self._profile = None

    def connect(self):
        try:
            self._onvif = ONVIFCamera(self.host, self.port, self.user, self.password)
            self._media = self._onvif.create_media_service()
            self._ptz_svc = self._onvif.create_ptz_service()
            self._profile = self._media.GetProfiles()[0]
            if not self.source:
                req = self._media.create_type("GetStreamUri")
                req.ProfileToken = self._profile.token
                req.StreamSetup = {"Stream": "RTP-Unicast", "Transport": {"Protocol": "RTSP"}}
                uri = self._media.GetStreamUri(req).Uri
                self.source = uri.replace("rtsp://", f"rtsp://{self.user}:{self.password}@", 1)
        except Exception as exc:
            raise CameraError(f"ONVIF connection to {self.host} failed: {exc}") from exc
        super().connect()

    def _status(self) -> PTZPosition:
        st = self._ptz_svc.GetStatus({"ProfileToken": self._profile.token})
        pos = st.Position
        # ONVIF normalised space: pan/tilt -1..1, zoom 0..1
        return PTZPosition(pos.PanTilt.x * 180.0, pos.PanTilt.y * 90.0, 1.0 + pos.Zoom.x * 19.0)

    def get_position(self) -> PTZPosition:
        try:
            self.ptz = self._status()
        except Exception:
            pass
        return self.ptz

    def move_to(self, position: PTZPosition) -> PTZPosition:
        self._require_connected()
        p = position.clamped()
        req = self._ptz_svc.create_type("AbsoluteMove")
        req.ProfileToken = self._profile.token
        req.Position = {"PanTilt": {"x": p.pan / 180.0, "y": p.tilt / 90.0},
                        "Zoom": {"x": (p.zoom - 1.0) / 19.0}}
        self._ptz_svc.AbsoluteMove(req)
        self.ptz = p
        return p

    def stop(self) -> None:
        if self._ptz_svc is not None:
            self._ptz_svc.Stop({"ProfileToken": self._profile.token})

    def _digital_ptz(self, img):
        return img  # mechanical PTZ: no digital crop
