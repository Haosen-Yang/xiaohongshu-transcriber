"""A local-only profile persistence test. No Xiaohongshu account or data is used."""
from __future__ import annotations
import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
import time
import wave
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import requests
import note_browser
import core
import xhs_source

BASE = Path(__file__).resolve().parent.parent / ".xhs-build"
def make_clip(folder):
    """Generate a disposable, spoken fixture with built-in Windows speech synthesis."""
    import imageio_ffmpeg
    from win32com.client import Dispatch

    wav = folder / "test.wav"
    out = folder / "test.mp4"
    stream = Dispatch("SAPI.SpFileStream")
    voice = Dispatch("SAPI.SpVoice")
    stream.Open(str(wav), 3, False)
    try:
        voice.AudioOutputStream = stream
        voices = voice.GetVoices("Language=804")
        if voices.Count:
            voice.Voice = voices.Item(0)
            voice.Speak("欢迎大家体验本地语音识别。这是一段测试。")
        else:
            voice.Speak("Welcome to the local speech recognition test. This is a sample recording.")
    finally:
        stream.Close()
    with wave.open(str(wav), "rb") as spoken:
        duration = spoken.getnframes()/spoken.getframerate()
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-nostdin",
                    "-f", "lavfi", "-i", f"color=c=blue:s=320x240:r=12:d={duration:.3f}", "-i", str(wav),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)],
                   check=True, timeout=30)
    return out.read_bytes()



NOTE = "a" * 24
MEDIA = "https://player-test.xhscdn.com/video.mp4"


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def serve(self, data, mime):
        self.send_response(200)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path=="/set":
            self.send_response(302)
            self.send_header("Set-Cookie","demo=fixture; Max-Age=600; HttpOnly; SameSite=Strict; Path=/")
            self.send_header("Location","/explore/"+NOTE)
            self.end_headers()
        elif self.path.startswith("/explore/"):
            if "demo=fixture" not in self.headers.get("Cookie",""):
                self.send_response(302)
                self.send_header("Location","/login")
                self.end_headers()
                return
            self.server.seen += 1
            page = """<!DOCTYPE html><html><head><title>Local playback</title>
             <meta property='og:video' content='""" + MEDIA + """'></head>
             <body><div id="noteContainer">
             <video muted autoplay loop playsinline width="270" height="270"></video>
             <script>fetch('/video.mp4').then(r=>r.blob()).then(b=>{
                document.querySelector('video').src=URL.createObjectURL(b)
             })</script></div></body></html>"""
            if self.path.endswith("?stream"):
                # Chromium's MediaStream is playable, with empty currentSrc and infinite duration.
                page = """<!DOCTYPE html><html><body><div id="noteContainer">
                <video muted autoplay playsinline width="270" height="270"></video>
                </div>
                <script>
                window.__INITIAL_STATE__ = {note:{noteDetailMap:{'NOTE_ID':{note:{
                    noteId:'NOTE_ID',type:'video',video:{media:{video:{duration:6},
                    stream:{EF4:[{masterUrl:'MEDIA_URL',audioChannels:2,duration:5500}]}}}}}}}};
                const front=document.querySelector('video');
                const canvas=document.createElement('canvas');
                const ctx=canvas.getContext('2d');
                front.srcObject=canvas.captureStream(10);
                front.play();
                setInterval(()=>{ctx.fillRect(0,0,300,150)},100);
                </script></body></html>""".replace("NOTE_ID",NOTE).replace("MEDIA_URL",MEDIA)
            self.serve(page.encode(),"text/html")
        elif self.path == '/video.mp4':
            self.serve(self.server.clip,"video/mp4")
        else:
            self.serve(b"Demo only","text/html")


class Flow(unittest.TestCase):
    @unittest.skipUnless((BASE / "wv-test" / "NoteBrowser.exe").is_file(),
                         "请先运行 xhs_app/browser/build.ps1 -TestOnly，以启用 WebView2 集成测试")
    def test_restart_then_audio(self):
        server = ThreadingHTTPServer(("127.0.0.1",0),Fixture)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with TemporaryDirectory() as tmp:
            server.clip = make_clip(Path(tmp))
        server.seen = 0
        threading.Thread(target=server.serve_forever, daemon=True).start()
        localhost = "http://127.0.0.1:%d" % server.server_address[1]
        cancel = threading.Event()
        profile = Path(self.enterContext(TemporaryDirectory(ignore_cleanup_errors=True))) / "WebProfile"
        host = BASE / "wv-test" / "NoteBrowser.exe"
        with patch.object(note_browser,"HOST",host), patch.dict(os.environ,{
                'NOTE_TEST_PORT':str(server.server_address[1]), 'NOTE_TEST_PROFILE':str(profile)}):
            request=note_browser._invoke
            page = "/explore/"+NOTE
            with self.assertRaisesRegex(xhs_source.UserError,"要求登录"):
                request(localhost+page,cancel)
            self.assertEqual(request(localhost+"/set",cancel)["status"],"playable")
            self.assertEqual(server.seen,1)
            # Wait for WebView2 to flush the profile on teardown before starting a new process.
            time.sleep(3.0)
            def local_view(value,event):
                return request(localhost+page,event)
            original_get = requests.Session.get
            def local_cdn(session,uri,**kwargs):
                self.assertEqual(uri,MEDIA)
                return original_get(session,localhost+"/video.mp4",**kwargs)
            with TemporaryDirectory() as folder, patch.object(note_browser,"_invoke",local_view), \
                 patch.object(requests.Session,"get",local_cdn):
                # SAPI and Media Foundation use different COM apartments. Match the app worker.
                with ThreadPoolExecutor(max_workers=1) as worker:
                    out = worker.submit(core.run, "https://www.xiaohongshu.com/explore/"+NOTE,
                                        Path(folder), cancel, threading.Event(), lambda *args:None).result()
                self.assertEqual(server.seen,2)
                self.assertTrue(out.read_text(encoding="utf-8-sig").strip())
                self.assertEqual(len(list(Path(folder).iterdir())),1)
                print("Local playback, persistent fixture profile, CPU and TXT verified")
            result=request(localhost+page+"?stream",cancel)
            self.assertEqual(result["media"], MEDIA)
            self.assertEqual(result["seconds"],6)


if __name__ == "__main__":
    unittest.main()
