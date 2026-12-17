from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from .models import PTZPosition


class PresetStore:
    """Named PTZ positions per camera, persisted as JSON."""

    def __init__(self, path: Optional[str] = None):
        self.path = Path(path) if path else None
        self._data: Dict[str, Dict[str, dict]] = {}
        if self.path and self.path.exists():
            self._data = json.loads(self.path.read_text())

    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._data, indent=2))

    def save(self, camera_id: str, name: str, pos: PTZPosition):
        self._data.setdefault(camera_id, {})[name] = pos.to_dict()
        self._save()

    def get(self, camera_id: str, name: str) -> PTZPosition:
        try:
            return PTZPosition(**self._data[camera_id][name])
        except KeyError:
            raise KeyError(f"no preset '{name}' for camera '{camera_id}'") from None

    def delete(self, camera_id: str, name: str):
        self._data.get(camera_id, {}).pop(name, None)
        self._save()

    def list(self, camera_id: str) -> List[str]:
        return sorted(self._data.get(camera_id, {}))
