from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Dict, List, Optional

from .drivers import create_driver
from .drivers.base import CameraDriver, CameraError
from .models import CameraSettings, PTZPosition
from .presets import PresetStore


class CameraManager:
    """Registry of cameras with thread-safe access, presets and config loading."""

    def __init__(self, presets_path: Optional[str] = "presets.json"):
        self._cams: Dict[str, CameraDriver] = {}
        self._locks: Dict[str, threading.RLock] = {}
        self.presets = PresetStore(presets_path)

    # --- registry
    def add(self, driver: CameraDriver, connect: bool = True) -> CameraDriver:
        if driver.camera_id in self._cams:
            raise CameraError(f"camera id '{driver.camera_id}' already registered")
        self._cams[driver.camera_id] = driver
        self._locks[driver.camera_id] = threading.RLock()
        if connect:
            driver.connect()
        return driver

    def remove(self, camera_id: str):
        self.get(camera_id).disconnect()
        del self._cams[camera_id], self._locks[camera_id]

    def get(self, camera_id: str) -> CameraDriver:
        try:
            return self._cams[camera_id]
        except KeyError:
            raise CameraError(f"unknown camera '{camera_id}'") from None

    def lock(self, camera_id: str) -> threading.RLock:
        return self._locks[camera_id]

    def list(self) -> List[dict]:
        return [c.info().to_dict() for c in self._cams.values()]

    def ids(self) -> List[str]:
        return list(self._cams)

    def close(self):
        for c in self._cams.values():
            try:
                c.disconnect()
            except Exception:
                pass

    # --- operations (all serialised per camera)
    def set_settings(self, camera_id: str, **changes) -> CameraSettings:
        cam = self.get(camera_id)
        with self.lock(camera_id):
            current = cam.settings.to_dict()
            unknown = set(changes) - set(current)
            if unknown:
                raise CameraError(f"unknown setting(s): {', '.join(sorted(unknown))}")
            current.update(changes)
            return cam.apply_settings(CameraSettings(**current))

    def move_to(self, camera_id: str, pan=None, tilt=None, zoom=None) -> PTZPosition:
        cam = self.get(camera_id)
        with self.lock(camera_id):
            cur = cam.get_position()
            return cam.move_to(PTZPosition(cur.pan if pan is None else pan,
                                           cur.tilt if tilt is None else tilt,
                                           cur.zoom if zoom is None else zoom))

    def move_relative(self, camera_id: str, d_pan=0.0, d_tilt=0.0, d_zoom=0.0) -> PTZPosition:
        with self.lock(camera_id):
            return self.get(camera_id).move_relative(d_pan, d_tilt, d_zoom)

    def home(self, camera_id: str) -> PTZPosition:
        return self.move_to(camera_id, 0.0, 0.0, 1.0)

    def save_preset(self, camera_id: str, name: str):
        with self.lock(camera_id):
            self.presets.save(camera_id, name, self.get(camera_id).get_position())

    def goto_preset(self, camera_id: str, name: str) -> PTZPosition:
        with self.lock(camera_id):
            return self.get(camera_id).move_to(self.presets.get(camera_id, name))

    def grab(self, camera_id: str):
        with self.lock(camera_id):
            return self.get(camera_id).grab()

    # --- config
    @classmethod
    def from_config(cls, path: str, presets_path: Optional[str] = "presets.json") -> "CameraManager":
        """Config JSON: {"cameras": [{"id": "lobby", "driver": "simulated", "options": {...}}, ...]}"""
        cfg = json.loads(Path(path).read_text())
        mgr = cls(presets_path)
        for c in cfg.get("cameras", []):
            drv = create_driver(c["driver"], c["id"], **c.get("options", {}))
            mgr.add(drv)
            if "settings" in c:
                mgr.set_settings(c["id"], **c["settings"])
        return mgr
