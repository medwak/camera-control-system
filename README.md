# Camera Control System

Python software to control cameras: live capture, image settings, PTZ (pan/tilt/zoom),
presets, patrol tours, snapshots, video recording, motion detection, and a REST API with
a small web control page. Works with **no hardware** (built-in simulator) and with real
cameras through pluggable drivers.

## Drivers
| Driver | Hardware | PTZ |
|---|---|---|
| `simulated` | none (synthetic scene) | simulated, speed-limited |
| `opencv` | USB webcam, RTSP stream, video file | digital (crop/zoom) |
| `onvif` | ONVIF IP cameras | real mechanical PTZ |

Add your own by subclassing `camctl.drivers.base.CameraDriver`.

## Install
```
pip install numpy                  # core
pip install opencv-python          # USB/RTSP, MP4 recording
pip install onvif-zeep             # ONVIF PTZ cameras
pip install -e . && pytest         # dev
```

## Quick start
```
python -m camctl init                              # writes cameras.json (simulated camera)
python -m camctl list
python -m camctl snapshot sim0
python -m camctl set sim0 brightness=0.6 gain=10 autofocus=false focus=0.7
python -m camctl ptz sim0 --pan 30 --tilt 10 --zoom 2
python -m camctl ptz sim0 --relative --pan 5       # nudge
python -m camctl ptz sim0 --home
python -m camctl preset sim0 save door
python -m camctl preset sim0 goto door
python -m camctl patrol sim0 door window --dwell 5 --loops 3
python -m camctl record sim0 10                    # 10 s -> recordings/
python -m camctl monitor sim0 --seconds 30         # snapshots on motion
python -m camctl serve --port 8080                 # web UI + REST API
```
See `cameras.example.json` for USB and ONVIF camera entries.

## REST API
```
GET  /cameras                      GET  /cameras/<id>
GET  /cameras/<id>/snapshot.png    POST /cameras/<id>/settings   {"brightness":0.6}
POST /cameras/<id>/ptz             {"pan":10,"tilt":-5,"zoom":2} | {"d_pan":5} | {"home":true}
GET|POST /cameras/<id>/presets     {"save":"door"} | {"goto":"door"} | {"delete":"door"}
```
The server binds to 127.0.0.1 by default and has no authentication; put it behind a
reverse proxy with auth before exposing it to a network.

## Python use
```python
from camctl import CameraManager
from camctl.drivers import SimulatedCamera
m = CameraManager(); m.add(SimulatedCamera("sim0"))
m.move_to("sim0", pan=30, zoom=2); frame = m.grab("sim0")
```

## Layout
`camctl/models.py` data types · `drivers/` backends · `manager.py` multi-camera registry (thread-safe) ·
`presets.py` · `patrol.py` · `motion.py` · `recorder.py` · `server.py` · `cli.py` · `tests/`
