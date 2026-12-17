import json
import threading
import urllib.request

import numpy as np
import pytest

from camctl import CameraManager, PTZPosition
from camctl.drivers import SimulatedCamera, create_driver
from camctl.drivers.base import CameraError
from camctl.motion import MotionDetector
from camctl.patrol import Patrol, PatrolStep
from camctl.presets import PresetStore
from camctl.recorder import Recorder, snapshot
from camctl.server import make_handler
from http.server import ThreadingHTTPServer


@pytest.fixture
def mgr(tmp_path):
    m = CameraManager(str(tmp_path / "presets.json"))
    m.add(SimulatedCamera("c1", width=160, height=90, fps=10))
    yield m
    m.close()


def test_requires_connection():
    with pytest.raises(CameraError):
        SimulatedCamera().grab()


def test_grab_shape(mgr):
    f = mgr.grab("c1")
    assert f.image.shape == (90, 160, 3) and f.image.dtype == np.uint8


def test_settings_clamped_and_visible(mgr):
    dark = mgr.set_settings("c1", brightness=0.0) and mgr.grab("c1").image.mean()
    bright = mgr.set_settings("c1", brightness=1.0) and mgr.grab("c1").image.mean()
    assert bright > dark
    s = mgr.set_settings("c1", zoom=99, gain=-5)
    assert s.zoom == 20.0 and s.gain == 0.0


def test_unknown_setting(mgr):
    with pytest.raises(CameraError):
        mgr.set_settings("c1", bogus=1)


def test_ptz_limits_and_changes_view(mgr):
    a = mgr.grab("c1").image.copy()
    pos = mgr.move_to("c1", pan=500, tilt=-500, zoom=3)
    assert (pos.pan, pos.tilt, pos.zoom) == (180.0, -90.0, 3.0)
    assert not np.array_equal(a, mgr.grab("c1").image)
    assert mgr.home("c1").to_dict() == PTZPosition().to_dict()


def test_relative_move(mgr):
    mgr.move_to("c1", pan=10)
    assert mgr.move_relative("c1", d_pan=5).pan == 15


def test_presets_persist(tmp_path, mgr):
    mgr.move_to("c1", pan=30, tilt=10, zoom=2)
    mgr.save_preset("c1", "door")
    mgr.home("c1")
    assert mgr.goto_preset("c1", "door").pan == 30
    assert PresetStore(str(tmp_path / "presets.json")).list("c1") == ["door"]
    with pytest.raises(KeyError):
        mgr.goto_preset("c1", "nope")


def test_patrol(mgr):
    mgr.move_to("c1", pan=20); mgr.save_preset("c1", "a")
    mgr.move_to("c1", pan=-20); mgr.save_preset("c1", "b")
    visited = []
    Patrol(mgr.get("c1"), mgr.presets, [PatrolStep("a", 0), PatrolStep("b", 0)], loops=2,
           on_arrive=lambda s, i: visited.append(s.preset)).run()
    assert visited == ["a", "b", "a", "b"]


def test_motion_detection(mgr):
    cam = mgr.get("c1")
    cam.object_visible = False
    det = MotionDetector()
    for _ in range(5):
        assert not det.update(cam.grab()).detected
    cam.object_visible = True
    assert det.update(cam.grab()).detected


def test_snapshot_and_record(tmp_path, mgr):
    p = snapshot(mgr.get("c1"), str(tmp_path))
    assert p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    r = Recorder(mgr.get("c1"), str(tmp_path / "rec"))
    path = r.record(1)
    assert path.exists() and r.frames_written == 10


def test_factory_and_config(tmp_path):
    assert create_driver("sim", "x").name == "simulated"
    with pytest.raises(CameraError):
        create_driver("nope", "x")
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"cameras": [{"id": "a", "driver": "simulated",
                                            "settings": {"brightness": 0.7}}]}))
    m = CameraManager.from_config(str(cfg), None)
    assert m.get("a").settings.brightness == 0.7
    m.close()


def test_rest_api(mgr):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(mgr))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def call(path, body=None):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None)
        return urllib.request.urlopen(req).read()

    assert json.loads(call("/cameras"))[0]["id"] == "c1"
    assert json.loads(call("/cameras/c1/ptz", {"pan": 12}))["pan"] == 12
    assert json.loads(call("/cameras/c1/settings", {"gain": 5}))["gain"] == 5
    assert call("/cameras/c1/snapshot.png")[:4] == b"\x89PNG"
    with pytest.raises(urllib.error.HTTPError):
        call("/cameras/c1/settings", {"bogus": 1})
    srv.shutdown()
