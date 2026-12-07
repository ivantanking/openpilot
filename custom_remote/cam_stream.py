import sys, time, subprocess, io, threading, urllib.parse
import numpy as np
from PIL import Image
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
sys.path[:0] = ["/data/openpilot", "/data/openpilot/openpilot"]
from msgq.visionipc import VisionIpcClient, VisionStreamType
STREAMS = {"road": VisionStreamType.VISION_STREAM_ROAD, "wide": VisionStreamType.VISION_STREAM_WIDE_ROAD, "driver": VisionStreamType.VISION_STREAM_DRIVER}
def make_lut(g, k): return np.array([min(255, int(((i / 255.0) ** g) * 255 * k)) for i in range(256)], dtype=np.uint8)
LUTS = {"0": make_lut(0.80, 1.05), "1": make_lut(0.65, 1.35), "2": make_lut(0.55, 1.65), "3": make_lut(0.45, 2.00)}
lock = threading.Lock()
active_clients, spawned_proc, sleep_timer, latest_v = 0, None, None, 0.0
CFG = "/data/tailscale/sleep_sec.txt"
sleep_sec = float(open(CFG).read().strip()) if __import__("os").path.exists(CFG) else 10.0
VCFG = "/data/tailscale/low_v.txt"
low_v = float(open(VCFG).read().strip()) if __import__("os").path.exists(VCFG) else 11.4
class ThreadedHTTPServer(ThreadingMixIn, HTTPServer): daemon_threads = True
def v_loop():
    global latest_v
    low_cnt = 0
    pd_obj = None
    try:
        import cereal.messaging as messaging
        sm = messaging.SubMaster(["peripheralState"])
    except Exception:
        sm = None
    while True:
        found = 0.0
        if sm is not None:
            try:
                sm.update(300)
                if sm.updated["peripheralState"]:
                    raw = sm["peripheralState"].voltage
                    v = raw / 1000.0 if raw > 100 else float(raw)
                    if 10.0 <= v <= 15.5:
                        found = v
            except Exception:
                pass
        if found == 0.0:
            try:
                if pd_obj is None:
                    from panda import Panda
                    pd_obj = Panda()
                h = pd_obj.health()
                raw = h.get("voltage", 0)
                v = raw / 1000.0 if raw > 100 else float(raw)
                if 10.0 <= v <= 15.5:
                    found = v
            except Exception:
                pd_obj = None
        if found > 0.0:
            latest_v = found
            if low_v > 0 and found < low_v:
                low_cnt += 1
                if low_cnt >= 6:
                    print(f"低電壓保護觸發 ({found:.2f}V < {low_v}V)，執行關機", flush=True)
                    subprocess.Popen(["sudo", "poweroff"])
            else:
                low_cnt = 0
        else:
            latest_v = 0.0
            low_cnt = 0
        time.sleep(5.0)

def sleep_cam():
    global spawned_proc
    with lock:
        if active_clients == 0 and spawned_proc is not None:
            try: spawned_proc.terminate(); spawned_proc.wait(timeout=3)
            except Exception: pass
            subprocess.run(["pkill", "-f", "camerad"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            spawned_proc = None

def on_conn():
    global active_clients, spawned_proc, sleep_timer
    with lock:
        active_clients += 1
        if sleep_timer: sleep_timer.cancel(); sleep_timer = None
        if subprocess.run(["pgrep", "-f", "camerad"], stdout=subprocess.PIPE).returncode != 0:
            spawned_proc = subprocess.Popen(["/data/openpilot/openpilot/system/camerad/camerad"], cwd="/data/openpilot/openpilot", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    return False
def on_disc():
    global active_clients, sleep_timer
    with lock:
        active_clients = max(0, active_clients - 1)
        if active_clients == 0 and spawned_proc is not None:
            if sleep_timer: sleep_timer.cancel()
            sleep_timer = threading.Timer(sleep_sec, sleep_cam); sleep_timer.start()

def to_jpg(buf, lv="2", full=False):
    w, h, s = buf.width, buf.height, buf.stride
    d = np.frombuffer(buf.data, dtype=np.uint8)
    if len(d) >= h * s * 3: rgb = d[:h * s * 3].reshape((h, s, 3))[:, :w, :]
    else:
        y = d[:h * s].reshape((h, s))[:, :w].astype(np.float32)
        uv = d[h * s:h * s + (h // 2) * s].reshape((h // 2, s))[:, :w]
        u = np.repeat(np.repeat(uv[:, 0::2], 2, 0), 2, 1).astype(np.float32) - 128.0
        v = np.repeat(np.repeat(uv[:, 1::2], 2, 0), 2, 1).astype(np.float32) - 128.0
        rgb = np.dstack((np.clip(y+1.402*v,0,255), np.clip(y-0.344136*u-0.714136*v,0,255), np.clip(y+1.772*u,0,255))).astype(np.uint8)
    img = Image.fromarray(LUTS.get(lv, LUTS["2"])[rgb], "RGB")
    if not full: img = img.resize((960, 604), Image.Resampling.BILINEAR)
    o = io.BytesIO(); img.save(o, format="JPEG", quality=95 if full else 68)
    return o.getvalue()
HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>C4</title>
<style>body{margin:0;background:#000;color:#fff;font-family:sans-serif;display:flex;flex-direction:column;height:100vh}.bar{display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:6px;padding:8px;background:#111}button{background:#2c2c2e;color:#fff;border:0;padding:8px 11px;border-radius:8px;font-size:13px;cursor:pointer}button.a{background:#0a84ff;font-weight:bold}button.g{background:#30d158;color:#000;font-weight:bold}button.s{background:#ff9f0a;color:#000;font-weight:bold}#bat{padding:6px 8px;font-size:13px;font-weight:bold}.v{flex:1;display:flex;justify-content:center;align-items:center;overflow:hidden}img{max-width:100%;max-height:100%}</style></head>
<body><div class="bar"><button id="road" class="a" onclick="sw(this.id)">標準</button><button id="wide" onclick="sw(this.id)">廣角</button><button id="driver" onclick="sw(this.id)">車內</button><button class="s" onclick="snap()">📸 截圖</button><span id="bat">🔋 --V</span><button id="rb" style="background:#636366" onclick="pw(this,'reboot','🔄 重啟')">🔄 重啟</button><button id="po" style="background:#ff453a" onclick="pw(this,'poweroff','⏻ 關機')">⏻ 關機</button></div>
<div class="bar"><button id="g0" onclick="sg(0)">正常</button><button id="g1" onclick="sg(1)">1.35x</button><button id="g2" class="g" onclick="sg(2)">1.65x</button><button id="g3" onclick="sg(3)">2.0x</button><select id="slp" onchange="ss(this.value)" style="background:#2c2c2e;color:#fff;border:0;padding:7px 8px;border-radius:8px;font-size:13px"><option value="5">休眠 5秒</option><option value="10">休眠 10秒</option><option value="30">休眠 30秒</option><option value="60">休眠 60秒</option><option value="180">休眠 3分</option></select><select id="lv" onchange="slv(this.value)" style="background:#2c2c2e;color:#fff;border:0;padding:7px 8px;border-radius:8px;font-size:13px"><option value="0">低壓關機:關</option><option value="11.2">低壓 11.2V</option><option value="11.4">低壓 11.4V</option><option value="11.5">低壓 11.5V</option><option value="11.6">低壓 11.6V</option><option value="11.8">低壓 11.8V</option></select></div>
<div class="v"><img id="cam" src="/stream.mjpg?cam=road&gain=2"/></div>
<script>
var c="road",g=2,tm={};
function up(){var i=document.getElementById("cam");i.src="";setTimeout(function(){i.src="/stream.mjpg?cam="+c+"&gain="+g+"&t="+Date.now()},150)}
function sw(t){c=t;["road","wide","driver"].forEach(function(k){document.getElementById(k).className=(k===t?"a":"")});up()}
function sg(l){g=l;[0,1,2,3].forEach(function(k){document.getElementById("g"+k).className=(k===l?"g":"")});up()}
function snap(){var a=document.createElement("a");a.href="/snap.jpg?cam="+c+"&gain="+g+"&t="+Date.now();a.download="C4_"+c+"_"+Date.now()+".jpg";document.body.appendChild(a);a.click();a.remove()}
function pw(b,m,orig){if(b.dataset.ok!=="1"){b.dataset.ok="1";b.innerText="確定"+orig+"?";tm[m]=setTimeout(function(){b.dataset.ok="0";b.innerText=orig},3500);return}clearTimeout(tm[m]);b.dataset.ok="0";b.innerText="執行中...";fetch("/"+m)}
function ss(v){fetch("/sleep?s="+v)}fetch("/sleep").then(function(r){return r.json()}).then(function(d){document.getElementById("slp").value=String(Math.round(d.s))});
function slv(v){fetch("/lowv?v="+v)}fetch("/lowv").then(function(r){return r.json()}).then(function(d){document.getElementById("lv").value=d.v===0?"0":d.v.toFixed(1)});
setInterval(function(){fetch("/v").then(function(r){return r.json()}).then(function(d){var b=document.getElementById("bat");if(d.v>1){b.innerText="🔋 "+d.v.toFixed(2)+"V";b.style.color=d.v>=12.2?"#30d158":(d.v>=11.9?"#ff9f0a":"#ff453a")}})},3000);
</script></body></html>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        p = urllib.parse.urlparse(self.path)
        if p.path == "/":
            self.send_response(200); self.send_header("Content-type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(HTML.encode())
        elif p.path in ("/reboot", "/poweroff"):
            self.send_response(200); self.end_headers()
            subprocess.Popen(["sudo", p.path[1:]])
        elif p.path == "/sleep":
            global sleep_sec
            qs = urllib.parse.parse_qs(p.query)
            if "s" in qs:
                sleep_sec = max(3.0, float(qs["s"][0]))
                open(CFG, "w").write(str(sleep_sec))
            self.send_response(200); self.send_header("Content-type", "application/json"); self.end_headers(); self.wfile.write(f"{{\"s\":{sleep_sec}}}".encode())
        elif p.path == "/lowv":
            global low_v
            qs = urllib.parse.parse_qs(p.query)
            if "v" in qs:
                low_v = float(qs["v"][0])
                open(VCFG, "w").write(str(low_v))
            self.send_response(200); self.send_header("Content-type", "application/json"); self.end_headers(); self.wfile.write(f"{{\"v\":{low_v}}}".encode())
        elif p.path == "/v":
            self.send_response(200); self.send_header("Content-type", "application/json"); self.end_headers(); self.wfile.write(f'{{"v":{latest_v}}}'.encode())
        elif p.path in ("/stream.mjpg", "/snap.jpg"):
            qs = urllib.parse.parse_qs(p.query); cam = qs.get("cam", ["road"])[0]; gain = qs.get("gain", ["2"])[0]; snap = (p.path == "/snap.jpg")
            js = on_conn()
            try:
                if js: time.sleep(2.5)
                c = VisionIpcClient("camerad", STREAMS.get(cam, VisionStreamType.VISION_STREAM_ROAD), True)
                for _ in range(25):
                    if c.connect(False): break
                    time.sleep(0.4)
                if not c.is_connected(): self.send_error(503); return
                if snap:
                    b = next((c.recv() for _ in range(10) if not time.sleep(0.1)), None)
                    if not b: self.send_error(504); return
                    f = to_jpg(b, gain, True)
                    self.send_response(200); self.send_header("Content-Type", "image/jpeg"); self.send_header("Content-Disposition", f'attachment; filename="C4_{cam}_{int(time.time())}.jpg"'); self.end_headers(); self.wfile.write(f)
                else:
                    self.send_response(200); self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME"); self.end_headers()
                    while True:
                        b = c.recv()
                        if b is None: continue
                        f = to_jpg(b, gain, False)
                        self.wfile.write(b"--FRAME\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(f)).encode() + b"\r\n\r\n" + f + b"\r\n"); time.sleep(0.25)
            except Exception: pass
            finally: on_disc()
        else: self.send_error(404)

if __name__ == "__main__":
    threading.Thread(target=v_loop, daemon=True).start()
    ThreadedHTTPServer(("0.0.0.0", 8088), H).serve_forever()
