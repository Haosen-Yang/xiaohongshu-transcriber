"""离线合同测试。所有 HTTP POST 都被替身拦截，不能发生网费或 API 消费。"""
from __future__ import annotations
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch, MagicMock
import wave

import requests

import core
import deepseek
import proofread
import note_browser
from xhs_source import UserError, extract_url


def response(data, status=200):
    reply = MagicMock()
    reply.__enter__.return_value = reply
    reply.status_code = status
    reply.json.return_value = data
    return reply


def answer(text):
    return response({"choices":[{"message":{"content":text},"finish_reason":"stop"}]})


class Modes(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name)
        self.calls = []
        self.events = []
        self.frames = 3*16000
        self.source = self.folder/"试验.wav"
        self.source.touch()
        def decode(source, pcm, check):
            pcm.write_bytes(b'\x30\x00'*self.frames)
            return self.frames
        self.enterContext(patch.object(core.win_audio,"decode",decode))
        self.post = self.enterContext(patch.object(requests.Session,"post"))
        self.local = self.enterContext(patch.object(core,"_recognize",return_value="扫码登陆小红书，每次转写12分钟。\n"))

    def permit(self, seconds, chars):
        self.calls.append((seconds,chars))
        return "fake-key-for-tests"

    def go(self,**kwargs):
        return core.run(self.source,self.folder,Event(),Event(),lambda *args:self.events.append(args),**kwargs)

    def test_default_and_proofread(self):
        original = self.go()
        self.assertIn("登陆",original.read_text(encoding="utf-8-sig"))
        edited = self.go(proof="local")
        self.assertIn("登录",edited.read_text(encoding="utf-8-sig"))
        self.assertIn("校对稿",edited.name)
        self.assertEqual(len(list(self.folder.glob("*.txt"))),3)
        self.assertEqual(proofread.local("吃小红薯，登陆火星，二级管理。"),"吃小红薯，登陆火星，二级管理。")
        words = proofread.dictionary("集电级=集电极\n集电级电流=集电极电流\nA+B=C+")
        self.assertEqual(proofread.local("集电级电流A+B",words),"集电极电流C+")
        with self.assertRaises(UserError):
            proofread.dictionary("a=b=1")
        self.post.assert_not_called()

    def test_no_authorization(self):
        with self.assertRaises(core.Cancelled):
            self.go(speech="ds")
        with self.assertRaises(core.Cancelled):
            self.go(speech="ds", authorize=lambda *_:None)
        saved = self.go(proof="ds",authorize=lambda *_:None)
        self.assertTrue(saved.exists())
        self.post.assert_not_called()

    def test_long_speech(self):
        self.frames = 263*16000+773
        self.post.return_value = response({"text":"录音内容。"})
        path = self.go(speech="ds",authorize=self.permit)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0],(self.frames/16000,None))
        self.local.assert_not_called()
        self.assertEqual(self.post.call_count,3)
        size = 0
        for call in self.post.call_args_list:
            self.assertFalse(call.kwargs["allow_redirects"])
            self.assertEqual(call.args[0],"https://api.deepseek.com/v1/tools/asr")
            wav = call.kwargs["files"]["file"][1]
            self.assertLess(len(wav),8*1024*1024)
            with wave.open(BytesIO(wav)) as sound:
                self.assertEqual((sound.getframerate(),sound.getnchannels(),sound.getsampwidth()),(16000,1,2))
                self.assertLessEqual(sound.getnframes(),118*16000)
                size += sound.getnframes()
        self.assertEqual(size,self.frames)
        self.assertEqual(path.read_text(encoding="utf-8-sig").count("录音内容"),3)

    def test_speech_then_proof(self):
        self.post.side_effect = [response({"text":"扫码登陆小红书账号。"}),answer("扫码登录小红书账号。")]
        path = self.go(speech="ds", proof="ds", authorize=self.permit)
        self.assertEqual(self.calls,[(3,None)])
        self.assertEqual(len(list(self.folder.glob("*.txt"))),2)
        self.assertEqual(path.read_text(encoding="utf-8-sig"),"扫码登录小红书账号。\n")
        self.assertEqual(self.post.call_count,2)

    def test_text_only(self):
        self.post.return_value = answer("扫码登录小红书，每次转写12分钟。")
        path=self.go(proof="ds",authorize=self.permit)
        self.assertEqual(self.calls,[(None,len(self.local.return_value))])
        self.assertEqual(self.post.call_count,1)
        call=self.post.call_args
        self.assertEqual(call.args[0],"https://api.deepseek.com/chat/completions")
        self.assertNotIn("files",call.kwargs)
        data=call.kwargs["json"]
        self.assertEqual(data["model"],"deepseek-flash")
        self.assertEqual(data["messages"][1]["content"],self.local.return_value.strip())
        self.assertIn("校对稿",path.name)

    def test_invalid_result_preserves_original(self):
        self.post.side_effect = [answer("扫码登录小红书，每次转写13分钟。"),
                                 response({"error":{"message":"UNSAFE"}},401),answer("摘要"),
                                 requests.Timeout("UNSAFE")]
        for i in range(4):
            path=self.go(proof="ds",authorize=self.permit)
            self.assertEqual(path.read_text(encoding="utf-8-sig"),self.local.return_value)
            self.assertEqual(self.events[-1][0],"notice")
            self.assertNotIn("UNSAFE",str(self.events))
        self.assertEqual(self.post.call_count,4)

    def test_split_unicode_text(self):
        text = "尝试。内容\n文字" * 630 + "一段结尾。\n"
        parts = list(proofread.chunks(text))
        self.assertEqual("".join(parts),text)
        self.assertLessEqual(max(map(len, parts)),1200)
        self.assertEqual(proofread.smart(text,lambda s:s,lambda:None,lambda *args:None),text)

    def test_scope(self):
        a = deepseek.Client("dummy",speech=True)
        with self.assertRaises(UserError):
            a.correct("不传文本")
        a.close()
        b = deepseek.Client("dummy",proof=True)
        with self.assertRaises(UserError):
            b.recognize(b'\x30\x00')
        b.close()
        self.post.assert_not_called()

    def test_desktop_share(self):
        ident="a"*24
        link="https://www.xiaohongshu.com/discovery/item/"+ident+"?source=webshare&xhsshare=pc_web&xsec_token=x_01%2B=&xsec_source=pc_share"
        self.assertEqual(extract_url("分享 "+link.replace("&","&amp;")+"，复制本条"),link)
        result = dict(id=ident,title="视频",media="https://sns-video-v4.xhscdn.com/v.mp4",seconds=153)
        with patch.object(note_browser,"_invoke",return_value=result):
            self.assertEqual(note_browser.resolve(link,Event()).seconds,153)
            result["alternates"] = ["https://evil.invalid/out"]
            with self.assertRaises(UserError):
                note_browser.resolve(link,Event())
            result["id"] = "b"*24
            with self.assertRaises(UserError):
                note_browser.resolve(link,Event())
