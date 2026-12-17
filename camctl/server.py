"""REST API + MJPEG-free live view (PNG snapshot) using only the standard library.

GET  /cameras                         list cameras
GET  /cameras/<id>                    info + settings + PTZ position
GET  /cameras/<id>/snapshot.png       current frame
POST /cameras/<id>/settings           JSON {"brightness":0.6,...}
POST /cameras/<id>/ptz                JSON {"pan":10,"tilt":-5,"zoom":2} or {"d_pan":5} or {"home":true}
GET  /cameras/<id>/presets            list presets
POST /cameras/<id>/presets            JSON {"save":"door"} or {"goto":"door"} or {"delete":"door"}
GET  /                                tiny HTML control page
"""
from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .drivers.base import CameraError
from .imageio import encode_png
from .manager import CameraManager

PAGE = """<!doctype html><meta charset=utf-8><title>Camera Control</title>
<style>body{font:14px system-ui;margin:20px;max-width:760px}img{width:100%;background:#222}
button{margin:2px;padding:6px 10px}</style>
<h2>Camera Control</h2>
<select id=cam></select> <button onclick=ptz({home:true})>Home</button>
<div><button onclick=ptz({d_pan:-10})>&larr;</button><button onclick=ptz({d_pan:10})>&rarr;</button>
<button onclick=ptz({d_tilt:10})>&uarr;</button><button onclick=ptz({d_tilt:-10})>&darr;</button>
<button onclick=ptz({d_zoom:1})>Zoom +</button><button onclick=ptz({d_zoom:-1})>Zoom -</button></div>
<img id=view alt="live view">
<script>
const sel=document.getElementById('cam'),view=document.getElementById('view');
fetch('/cameras').then(r=>r.json()).then(l=>{l.forEach(c=>sel.add(new Option(c.name,c.id)));});
function ptz(b){fetch('/cameras/'+sel.value+'/ptz',{method:'POST',body:JSON.stringify(b)})}
setInterval(()=>{if(sel.value)view.src='/cameras/'+sel.value+'/snapshot.png?'+Date.now()},300);
</script>"""

ROUTE = re.compile(r"^/cameras/([^/]+)(?:/(snapshot\.png|settings|ptz|presets))?/?$")


def make_handler(mgr: CameraManager):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def _dispatch(self, method):
            path = self.path.split("?")[0]
            try:
                if path == "/" and method == "GET":
                    return self._send(200, PAGE.encode(), "text/html")
                if path.rstrip("/") == "/cameras" and method == "GET":
                    return self._send(200, mgr.list())
                m = ROUTE.match(path)
                if not m:
                    return self._send(404, {"error": "not found"})
                cid, sub = m.groups()
                cam = mgr.get(cid)
                if sub is None and method == "GET":
                    return self._send(200, {"info": cam.info().to_dict(),
                                            "settings": cam.settings.to_dict(),
                                            "ptz": cam.get_position().to_dict()})
                if sub == "snapshot.png" and method == "GET":
                    return self._send(200, encode_png(mgr.grab(cid).image), "image/png")
                if sub == "settings" and method == "POST":
                    return self._send(200, mgr.set_settings(cid, **self._body()).to_dict())
                if sub == "ptz" and method == "POST":
                    b = self._body()
                    if b.get("home"):
                        pos = mgr.home(cid)
                    elif any(k in b for k in ("d_pan", "d_tilt", "d_zoom")):
                        pos = mgr.move_relative(cid, b.get("d_pan", 0), b.get("d_tilt", 0), b.get("d_zoom", 0))
                    else:
                        pos = mgr.move_to(cid, b.get("pan"), b.get("tilt"), b.get("zoom"))
                    return self._send(200, pos.to_dict())
                if sub == "presets":
                    if method == "GET":
                        return self._send(200, mgr.presets.list(cid))
                    b = self._body()
                    if "save" in b:
                        mgr.save_preset(cid, b["save"])
                    elif "goto" in b:
                        mgr.goto_preset(cid, b["goto"])
                    elif "delete" in b:
                        mgr.presets.delete(cid, b["delete"])
                    else:
                        return self._send(400, {"error": "expected save/goto/delete"})
                    return self._send(200, {"ok": True})
                return self._send(405, {"error": "method not allowed"})
            except (CameraError, KeyError, TypeError, ValueError) as exc:
                self._send(400, {"error": str(exc)})

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

    return Handler


def serve(mgr: CameraManager, host: str = "127.0.0.1", port: int = 8080):
    srv = ThreadingHTTPServer((host, port), make_handler(mgr))
    print(f"Camera control server on http://{host}:{port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        mgr.close()
