"""python -m unittest discover -s xhs_app -p test_xhs_source.py（全部离线）。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import xhs_source as xhs


NOTE = "000000000000000000000000"
FULL = "https://www.xiaohongshu.com/discovery/item/" + NOTE + "?xsec_token=abc_DEF%2B=&xsec_source=app"
SHORT = "https://xhslink.cn/o/Example123"
MP4 = "https://sns-video-bd.xhscdn.com/sample.mp4"
MEDIA = b"\x00\x00\x00\x18ftypmp42"
DATA = '''
<script>window.__INITIAL_STATE__ = {"post":undefined,"note":{"noteDetailMap":{
 "bad":{"note":{"title":"wrong"}},
 "ID":{"note":{"noteId":"ID","type":"video","title":"undefined 第一课","video":{"media":{"stream":{
   "h264":[{"masterUrl":"https://x.example.net/fake.mp4","size":1},
           {"masterUrl":"MEDIA_URL","size":20}]
 }}}}}
}}}</script>
'''.replace("ID", NOTE).replace("MEDIA_URL", MP4.replace("/", "\\u002F"))


class Response:
    def __init__(self, data=b"", location=None):
        self.headers = {"Content-Length": str(len(data))}
        self.body = data
        self.is_redirect = bool(location)
        self.status_code = 302 if location else 200
        if location:
            self.headers["Location"] = location

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def iter_content(self, count):
        yield self.body


class Cases(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.cancel = Event()
        self.report = []
        stub = patch.object(xhs.requests.Session, "get")
        self.fetch = stub.start()
        self.addCleanup(stub.stop)

    def run_download(self):
        return xhs.download(SHORT, self.dir, self.cancel, lambda *msg: self.report.append(msg))

    def test_host_and_share(self):
        self.assertEqual(xhs.extract_url("分享 " + FULL + "，打开小红书！"), FULL)
        self.assertEqual(xhs.extract_url("1. 视频 http://xhslink.cn/o/Example123。"), SHORT)
        app = "https://xhslink.com/a/123abc"
        self.assertEqual(xhs.extract_url(app[8:]), app)
        for pattern in ["explore/", "user/profile/" + "a" * 24 + "/"]:
            url = "https://www.xiaohongshu.com/" + pattern + NOTE
            self.assertEqual(xhs.extract_url(url), url)
        self.fetch.assert_not_called()

    def test_invalid(self):
        for fake in ("https://example.org/" + SHORT, "https://xhslink.cn.evil.com/abc",
                     "https://xhslink.cn@evil.com/o/ax", "ftp://xhslink.cn/o/key",
                     "http://127.0.0.1/?" + "next=x", "example.org/xhslink.com/o/1",
                     "https://www.xiaohongshu.com/login", FULL + " " + SHORT, ""):
            with self.subTest(value=fake), self.assertRaises(xhs.UserError):
                xhs.extract_url(fake)

    def test_success(self):
        self.fetch.side_effect = [Response(location=FULL), Response(DATA.encode()), Response(MEDIA)]
        path, title, ident = self.run_download()
        self.assertEqual(path.read_bytes(), MEDIA)
        self.assertEqual((title, ident), ("undefined 第一课", NOTE))
        self.assertEqual([c.args[0] for c in self.fetch.call_args_list], [SHORT, FULL, MP4])
        self.assertEqual(self.report[-1][1], 100)

    def test_platform_html(self):
        url, title = xhs._parse(f'<meta content="第一课" name="og:title"><meta property="og:video" content="{MP4}">', NOTE)
        self.assertEqual((url, title), (MP4, "第一课"))
        for html in (DATA.replace('"video","title"', '"normal","title"'), '<title>请登录</title>',
                     '<meta property="og:video" content="https://img.xhscdn.com.evil.org/1">'):
            with self.assertRaises(xhs.UserError):
                xhs._parse(html, NOTE)

    def test_disallowed_redirects(self):
        for url in ("https://www.xiaohongshu.com/404", "https://www.xiaohongshu.com/login",
                    "https://xhslink.cn.evil.org/danger", "https://127.0.0.1/"):
            self.fetch.reset_mock()
            self.fetch.return_value = Response(location=url)
            with self.assertRaises(xhs.UserError):
                self.run_download()
            self.fetch.assert_called_once()

    def test_media_redirect_boundaries(self):
        self.fetch.side_effect = [Response(location=FULL), Response(DATA.encode()), Response(location="https://evil.org/")]
        with self.assertRaises(xhs.UserError):
            self.run_download()
        self.assertEqual(self.fetch.call_count, 3)

    def test_wrong_media(self):
        for file in [Response(b"<!doctype html>"), Response(MEDIA)]:
            file.headers["Content-Length"] = "5000" if file.body == MEDIA else str(len(file.body))
            self.fetch.side_effect = [Response(location=FULL), Response(DATA.encode()), file]
            with self.assertRaises(xhs.UserError):
                self.run_download()

    def test_cancel(self):
        self.cancel.set()
        with self.assertRaises(xhs.UserError):
            self.run_download()
        self.fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
