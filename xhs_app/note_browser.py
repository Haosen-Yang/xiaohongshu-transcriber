"""A private WebView2 profile is shared only by the login and note windows of this app."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from threading import Thread
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

from xhs_source import UserError, extract_url, NOTE_PATH, _url

ROOT = Path(__file__).resolve().parent
FOLDER = ROOT / "browser" if getattr(sys, "frozen", False) else ROOT.parent / ".xhs-build" / "browser"
HOST = FOLDER / "NoteBrowser.exe"
RUNTIME = "未能打开内置浏览器，请检查 Microsoft Edge WebView2 运行时是否已安装。"
ERRORS = {
    "runtime": RUNTIME,
    "network": "小红书官网连接失败，请检查网络后重试。",
    "mismatch": "打开的页面与分享链接不一致，请重新复制这条视频笔记的分享链接。",
    "unavailable": "官网未打开这条笔记。请确认登录状态，再用「分享 → 复制链接」获取带完整参数的新链接。",
    "image": "这条是图文笔记。请换一条有清晰讲话声的视频笔记。",
    "not_signed_in": "网页仍提示登录。请点「登录小红书」，在网页里扫码后再返回。",
    "stream": "播放器没有提供可直接转写的完整视频，请使用「录电脑声音」。",
    "expired": "等待网页超时。请在「登录小红书」中确认登录状态，再重试。",
    "cancel": "已关闭小红书网页。",
    "login": "小红书要求登录，请先点击「登录小红书」。",
    "clear_failed": "清除登录状态失败，请稍后重试。",
}


def _invoke(request, cancel):
    if not HOST.is_file():
        raise UserError(RUNTIME)
    # Do not put share parameters, account data or the media link on the command line.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("WEBVIEW2_")}
    try:
        with subprocess.Popen([str(HOST)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
                              env=env, cwd=HOST.parent) as child:
            # Drain long signed media URLs before waiting for the helper to exit.
            response = bytearray()
            reader = Thread(target=lambda: response.extend(child.stdout.read()), daemon=True)
            reader.start()
            try:
                child.stdin.write((request + "\n").encode("utf-8"))
                child.stdin.flush()
                end = time.monotonic() + (900 if request == "login" else 255)
                while child.poll() is None:
                    if cancel.wait(.15) or time.monotonic() > end:
                        raise UserError(ERRORS["cancel" if cancel.is_set() else "expired"])
                reader.join()
                answer = json.loads(response.decode("utf-8-sig"))
            finally:
                if child.poll() is None:
                    try:
                        child.stdin.close()
                    except BrokenPipeError:
                        pass
                    try:
                        child.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        child.terminate()
                reader.join(timeout=2)
    except (OSError, ValueError) as exc:
        raise UserError(RUNTIME) from exc
    if not isinstance(answer, dict) or answer.get("status") not in ("returned", "cleared", "playable"):
        raise UserError(ERRORS.get(answer.get("status") if isinstance(answer,dict) else None, ERRORS["unavailable"]))
    return answer


def login(cancel):
    return _invoke("login", cancel)["status"]


class Playback(NamedTuple):
    urls: list[str]
    title: str
    ident: str
    seconds: float


def resolve(value, cancel):
    target = extract_url(value)
    result = _invoke(target, cancel)
    expected = NOTE_PATH.fullmatch(urlsplit(target).path)
    ident = result.get("id", "")
    if not isinstance(ident, str) or not NOTE_PATH.fullmatch("/explore/" + ident):
        raise UserError(ERRORS["mismatch"])
    if expected and expected[1].lower() != ident:
        raise UserError(ERRORS["mismatch"])
    media = result.get("media")
    if not isinstance(media, str):
        raise UserError(ERRORS["unavailable"])
    title = " ".join(str(result.get("title") or "小红书视频").split())[:80]
    choices = [_url(media, media=True)]
    for url in (result.get("alternates") or [])[:2]:
        if isinstance(url, str) and len(url) <= 4096:
            choices.append(_url(url, media=True))
    return Playback(choices, title, ident, float(result.get("seconds") or 0))

