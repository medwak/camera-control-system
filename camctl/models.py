from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict
from typing import Optional, Dict

import numpy as np


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


@dataclass
class CameraSettings:
    """Image settings. Ranges: brightness/contrast/saturation 0..1, gain 0..100 dB-ish,
    exposure in milliseconds (0 = auto), focus 0..1 (0 = near, 1 = infinity), zoom 1..max."""
    brightness: float = 0.5
    contrast: float = 0.5
    saturation: float = 0.5
    exposure_ms: float = 0.0
    gain: float = 0.0
    focus: float = 0.5
    autofocus: bool = True
    white_balance_k: int = 5500
    zoom: float = 1.0

    LIMITS = {
        "brightness": (0.0, 1.0),
        "contrast": (0.0, 1.0),
        "saturation": (0.0, 1.0),
        "exposure_ms": (0.0, 1000.0),
        "gain": (0.0, 100.0),
        "focus": (0.0, 1.0),
        "white_balance_k": (2500, 10000),
        "zoom": (1.0, 20.0),
    }

    def validate(self) -> "CameraSettings":
        for name, (lo, hi) in self.LIMITS.items():
            value = getattr(self, name)
            clamped = clamp(value, lo, hi)
            setattr(self, name, int(clamped) if name == "white_balance_k" else clamped)
        return self

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class PTZPosition:
    pan: float = 0.0    # degrees, -180..180
    tilt: float = 0.0   # degrees, -90..90
    zoom: float = 1.0   # 1..20

    def clamped(self) -> "PTZPosition":
        return PTZPosition(
            clamp(self.pan, -180.0, 180.0),
            clamp(self.tilt, -90.0, 90.0),
            clamp(self.zoom, 1.0, 20.0),
        )

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class CameraInfo:
    id: str
    name: str
    driver: str
    width: int
    height: int
    fps: float
    has_ptz: bool
    connected: bool = False

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class Frame:
    image: np.ndarray            # HxWx3 uint8, RGB
    timestamp: float = field(default_factory=time.time)
    index: int = 0
    camera_id: str = ""

    @property
    def shape(self):
        return self.image.shape
