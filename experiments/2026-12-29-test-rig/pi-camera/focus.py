"""Live picture and sharpness number of the rig camera at http://HOST:8090, to focus its lens by hand. Stops after 40 minutes or at Ctrl-C."""
import http.server, subprocess, threading, time
new = threading.Condition(); last = [b"", 0]
PAGE = b"""<!doctype html><meta name=viewport content="width=device-width"><title>Rig camera focus</title>
<body style="margin:0;background:#111;color:#fff;font:20px system-ui;text-align:center">
<div style="padding:8px">Sharpness <b id=n style="font-size:40px">-</b> &nbsp; best <b id=b>-</b></div>
<img src=/s style="width:100%;max-width:900px"><script>let m=0;setInterval(async()=>{let v=+(await(await fetch('/n')).text());
n.textContent=v;m=Math.max(m,v);b.textContent=m;n.style.color=v>=m*0.97?'#7f7':'#fff'},400)</script>"""
def camera():
    p = subprocess.Popen("rpicam-vid -n -t 0 --codec mjpeg --quality 60 --width 960 --height 720 --mode 1296:972 --framerate 6 -o -".split(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    buf = b""
    while data := p.stdout.read1(65536):
        buf += data
        while (e := buf.find(b"\xff\xd9")) >= 0:
            s = buf.find(b"\xff\xd8")
            if 0 <= s < e:
                with new: last[0], last[1] = buf[s:e + 2], last[1] + 1; new.notify_all()
            buf = buf[e + 2:]
class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200)
        if self.path == "/s":
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=f"); self.end_headers()
            try:
                while True:
                    with new: new.wait(5); j = last[0]
                    self.wfile.write(b"--f\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(j) + j + b"\r\n")
            except OSError: return
        else:  # the size of the JPEG grows with the detail in it
            body = str(len(last[0]) // 100).encode() if self.path == "/n" else PAGE
            self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
threading.Thread(target=camera, daemon=True).start()
s = http.server.ThreadingHTTPServer(("", 8090), Page); s.daemon_threads = True
end = threading.Timer(2400, s.shutdown); end.daemon = True; end.start()
try: s.serve_forever()
except KeyboardInterrupt: pass
finally: subprocess.run(["pkill", "-x", "rpicam-vid"])
