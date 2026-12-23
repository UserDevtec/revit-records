"""Single-user, temporary, loopback-only viewer for trusted files."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import secrets, shutil, tempfile, time, webbrowser
from urllib.parse import unquote
from revit_records.reader import run

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Open a model · Revit Records</title>
<style>
body{margin:0;background:#edf3f6;color:#17364a;font:16px/1.6 system-ui;display:grid;min-height:100vh;place-items:center}
main{width:min(580px,80vw);padding:36px;background:white;border-radius:20px;box-shadow:0 12px 50px #23475912}
b{color:#087766;letter-spacing:2px;font-size:13px}h1{margin:.4em 0}label{display:block;text-align:center;padding:56px 10px;border:2px dashed #85afa9;border-radius:14px;cursor:pointer;background:#f4faf9}
label:hover,label:focus-within,.over{background:#dff4ef}input{position:absolute;opacity:0;width:1px}
strong{display:block;font-size:20px}button{background:white;border:1px solid #ccdadd;border-radius:7px;padding:8px;cursor:pointer;color:inherit}small{color:#4b6476}
</style><main><b>REVIT RECORDS &nbsp; / &nbsp; LOCAL VIEWER</b><h1>Open a project or family</h1>
<label id="zone"><input type="file" accept=".rvt,.rfa"><strong>Drop an RVT or RFA here</strong>or click to browse</label>
<p role="status">Use trusted Revit 2026 files. Decoding runs on this computer.</p>
<small>Coverage varies by category. Save the 3D page before stopping the viewer. Temporary reports expire after 60 minutes without a request.</small>
<p><button>Stop viewer</button></p></main>
<script>
const input=document.querySelector("input"),statusLine=document.querySelector("p"),zone=document.querySelector("label");
async function loadFile(f){
 if(!f||input.disabled)return;
 input.disabled=true;statusLine.textContent="Reading "+f.name+" and building geometry…";
 try{
 let res=await fetch("open",{method:"POST",headers:{"X-File-Name":encodeURIComponent(f.name),"Content-Type":"application/octet-stream"},body:f});
 let msg=await res.text();if(res.ok){location.assign(msg);return}
 statusLine.textContent=msg;
 }catch{statusLine.textContent="Connection lost. Restart the viewer."}
 input.disabled=false;input.value="";
}
window.onpageshow=()=>{input.disabled=false;input.value=""};
input.onchange=()=>loadFile(input.files[0]);
window.ondragover=e=>{e.preventDefault();zone.className="over"};
window.ondragleave=()=>zone.className="";
window.ondrop=e=>{e.preventDefault();zone.className="";loadFile(e.dataTransfer.files[0])};
document.querySelector("button").onclick=async()=>{await fetch("stop",{method:"POST"});document.querySelector("main").textContent="Viewer stopped."};
</script></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, text, mime="text/plain"):
        body = text.encode("utf8") if isinstance(text, str) else text
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header(
            "Content-Length",
            str(body.stat().st_size if isinstance(body, Path) else len(body)),
        )
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'",
        )
        self.end_headers()
        if isinstance(body, Path):
            with body.open("rb") as f:
                shutil.copyfileobj(f, self.wfile)
        else:
            self.wfile.write(body)

    def valid(self):
        return self.headers.get("Host") == self.server.host and self.path.startswith(
            self.server.prefix
        )

    def do_GET(self):
        s = self.server
        if self.valid():
            if self.path == s.prefix:
                return self.reply(200, PAGE, "text/html")
            if self.path in s.pages:
                return self.reply(200, s.pages[self.path], "text/html")
        self.reply(404, "Unknown page")

    def do_POST(self):
        s = self.server
        if not self.valid() or self.headers.get("Origin") != "http://" + s.host:
            return self.reply(403, "Forbidden")
        if self.path == s.prefix + "stop":
            s.running = False
            return self.reply(200, "Stopped")
        if self.path != s.prefix + "open":
            return self.reply(404, "Unknown action")
        name = (
            unquote(self.headers.get("X-File-Name", ""))
            .replace("\\", "/")
            .split("/")[-1]
        )
        suffix = Path(name).suffix.lower()
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = 0
        if suffix not in (".rvt", ".rfa") or not 8 <= size <= 2**31:
            return self.reply(400, "Choose an RVT or RFA up to 2 GiB.")
        key = secrets.token_hex(10)
        out = s.folder / key
        try:
            with tempfile.TemporaryDirectory(dir=s.folder) as temp:
                src = Path(temp) / ("input" + suffix)
                with src.open("wb") as file:
                    header = self.rfile.read(8)
                    if header != bytes.fromhex("d0cf11e0a1b11ae1"):
                        return self.reply(400, "Unrecognized Revit container.")
                    file.write(header)
                    size -= 8
                    while size:
                        block = self.rfile.read(min(1048576, size))
                        if not block:
                            raise ValueError("Incomplete upload")
                        file.write(block)
                        size -= len(block)
                report = Path(temp) / "report"
                run(src, report, name)
                out.mkdir()
                for page in ("index.html", "webgl.html"):
                    (report / page).rename(out / page)
                    s.pages[s.prefix + key + "/" + page] = out / page
        except Exception:
            return self.reply(
                422,
                "Could not decode this file. Check its version or run reader.py for diagnostics.",
            )
        self.reply(200, key + "/webgl.html")


class Viewer(HTTPServer):
    def __init__(self, folder):
        super().__init__(("127.0.0.1", 0), Handler)
        self.folder = Path(folder)
        self.host = "127.0.0.1:" + str(self.server_port)
        self.prefix = "/" + secrets.token_urlsafe(24) + "/"
        self.pages = {}
        self.running = True
        self.last = time.monotonic()
        self.timeout = 2

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(30)
        return sock, addr

    def loop(self):
        while self.running:
            self.handle_request()
            if time.monotonic() - self.last > 3600:
                break

    def finish_request(self, *args):
        try:
            super().finish_request(*args)
        finally:
            self.last = time.monotonic()


def serve():
    with tempfile.TemporaryDirectory() as folder, Viewer(folder) as server:
        url = "http://" + server.host + server.prefix
        if not webbrowser.open(url):
            from tkinter import messagebox

            messagebox.showinfo("Open this local URL", url)
        server.loop()
