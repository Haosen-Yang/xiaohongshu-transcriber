"""仅从小红书允许直接查看的分享页读取该笔记的公开播放地址。"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from threading import Event
from urllib.parse import urljoin, urlsplit

import requests


class UserError(Exception):
    """可以直接展示给用户的提示。"""


SHORT = {"xhslink.com", "www.xhslink.com", "xhslink.cn", "www.xhslink.cn"}
NOTES = {"www.xiaohongshu.com", "xiaohongshu.com", "m.xiaohongshu.com"}
LINK = re.compile(
    r"(?<![a-z0-9/._@:-])(?:https?://)?(?:(?:www\.|m\.)?xiaohongshu\.com|(?:www\.)?xhslink\.(?:com|cn))"
    r"/[a-z0-9_/~.?%&=#:+-]+", re.I | re.ASCII,
)
NOTE_PATH = re.compile(r"/(?:explore|discovery/item|search_result|user/profile/[a-f0-9]{24})/([a-f0-9]{24})/?", re.I)
RESTRICTED = "未识别到能直接打开的视频笔记。请在笔记中点「分享 → 复制链接」，保留完整参数。"
INVALID = "请粘贴小红书视频笔记的完整链接，或在小红书点「分享」后选择「复制链接」。"
NETWORK = "网络连接失败，请检查网络后重试，或选择已保存到电脑的视频。"
BAD_MEDIA = "无法读取完整视频，请重新复制分享链接，或选择已保存到电脑的视频。"


def _url(raw, media=False):
    if "\\" in raw or any(ord(c) <= 32 for c in raw):
        raise UserError(BAD_MEDIA if media else INVALID)
    try:
        u = urlsplit(raw)
        host = u.hostname or ""
        if u.scheme not in ("http", "https") or u.username is not None or u.port is not None:
            raise ValueError()
    except ValueError:
        raise UserError(BAD_MEDIA if media else INVALID) from None
    if media:
        if not re.fullmatch(r"(?:[a-z0-9-]+\.)+xhscdn\.com", host):
            raise UserError(BAD_MEDIA)
    elif host in SHORT:
        if not re.fullmatch(r"/(?:[a-zA-Z]+/)?[a-zA-Z0-9_-]+/?", u.path):
            raise UserError(INVALID)
    elif host not in NOTES or not NOTE_PATH.fullmatch(u.path):
        raise UserError(RESTRICTED if host in NOTES else INVALID)
    return u._replace(scheme="https", netloc=host, fragment="").geturl()


def extract_url(value: str) -> str:
    """从分享文案提取一条正式链接，只在本地解析，保留分享参数。"""
    links = set()
    for m in LINK.finditer(value.replace("&amp;", "&")):
        url = m.group().rstrip(".")
        links.add(_url(url if "://" in url else "https://" + url))
    if not links:
        raise UserError(INVALID)
    if len(links) > 1:
        raise UserError("一次请只粘贴一条小红书视频笔记。")
    return links.pop()


def _check(cancel):
    if cancel.is_set():
        raise UserError("已停止。")


def _open(session, url, cancel, media=False):
    """在每次请求前核对来源，拒绝跨出平台的跳转和登录页。"""
    expected = None
    for _ in range(6):
        _check(cancel)
        url = _url(url, media)
        if not media:
            path = NOTE_PATH.fullmatch(urlsplit(url).path)
            if path:
                ident = path[1].lower()
                if expected and expected != ident:
                    raise UserError(RESTRICTED)
                expected = ident
        response = session.get(url, timeout=(7, 18), allow_redirects=False, stream=True)
        if response.is_redirect:
            response.close()
            url = urljoin(url, response.headers["Location"])
            continue
        if response.status_code != 200 or (not media and not expected):
            response.close()
            raise UserError(BAD_MEDIA if media else RESTRICTED)
        return response, expected
    raise UserError(BAD_MEDIA if media else RESTRICTED)


class _Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = {}

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            values = dict(attrs)
            name = values.get("property") or values.get("name") or ""
            if values.get("content"):
                self.tags.setdefault(name.lower(), values["content"])


def _note(page, ident):
    marker = re.search(r"window\.__INITIAL_STATE__\s*=\s*", page)
    if not marker:
        return {}
    raw = page[marker.end():].split("</script>", 1)[0]
    # 网页状态中有 JS 的 undefined，禁止执行网页脚本，字符串内的同名文本需原样保留。
    raw = re.sub(r'"(?:[^"\\]|\\.)*"|\bundefined\b',
                 lambda m: "null" if m[0] == "undefined" else m[0], raw)
    try:
        state, _ = json.JSONDecoder().raw_decode(raw)
    except (ValueError, RecursionError):
        return {}
    for keys in [("note", "noteDetailMap", ident, "note"), ("noteData", "data", "noteData")]:
        note = state
        for key in keys:
            note = note.get(key) if isinstance(note, dict) else None
        if isinstance(note, dict) and note:
            if str(note.get("noteId") or note.get("id") or ident).lower() != ident:
                raise UserError(RESTRICTED)
            return note
    return {}


def _parse(page, ident):
    meta = _Meta()
    meta.feed(page)
    note = _note(page, ident)
    if note.get("type") in ("normal", "image"):
        raise UserError("这是图文笔记，请换成含有人声的视频笔记。")
    title = note.get("title") or meta.tags.get("og:title") or note.get("desc") or "小红书视频"
    title = " ".join(str(title).split())[:96] or "小红书视频"
    streams = note
    for key in ("video", "media", "stream"):
        streams = streams.get(key) if isinstance(streams, dict) else None
    variants = []
    if isinstance(streams, dict):
        for group in streams.values():
            if isinstance(group, list):
                variants.extend(s for s in group if isinstance(s, dict) and s.get("audioChannels") != 0)
    # 优先选有声且体积较小的版本，不需要下载高清画面。
    urls = []
    for v in sorted(variants, key=lambda s: s["size"] if isinstance(s.get("size"), int) else float("inf")):
        urls.append(v.get("masterUrl"))
        if isinstance(v.get("backupUrls"), list):
            urls.extend(v["backupUrls"])
    urls.extend(meta.tags.get(k) for k in ("og:video:secure_url", "og:video:url", "og:video"))
    for raw in urls:
        if isinstance(raw, str) and raw:
            try:
                return _url(urljoin("https://www.xiaohongshu.com/", raw), True), title
            except (ValueError, UserError):
                continue
    raise UserError(RESTRICTED)


def download(value: str, folder: Path, cancel: Event, progress, *, browser=None) -> tuple[Path, str, str]:
    url = extract_url(value)
    _check(cancel)
    progress("正在读取小红书分享链接…", None)
    with requests.Session() as session:
        session.trust_env = False  # 不使用 .netrc 或浏览器账户
        session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                 "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36"})
        try:
            if browser is not None:
                progress("请在内置窗口打开笔记，必要时登录小红书…", None)
                playback = browser(url, cancel)
                choices, title, ident = playback.urls, playback.title, playback.ident
                _check(cancel)
            else:
                response, ident = _open(session, url, cancel)
                with response:
                    data = bytearray()
                    for chunk in response.iter_content(65536):
                        _check(cancel)
                        data.extend(chunk)
                        if len(data) > 8 * 1024 * 1024:
                            raise UserError(RESTRICTED)
                media, title = _parse(data.decode("utf-8", "replace"), ident)
                choices = [media]
            progress("正在下载视频…", 0)
            session.headers.update({"Referer": "https://www.xiaohongshu.com/", "Accept-Encoding": "identity"})
            dest = folder / "video.mp4"
            for i,media in enumerate(choices):
                try:
                    _fetch_media(session,media,dest,cancel,progress)
                    break
                except (UserError, requests.RequestException):
                    _check(cancel)
                    if i+1 == len(choices):
                        raise
                    progress("正在尝试这条笔记的备用播放地址…", 0)
            _check(cancel)
            progress("视频已下载", 100)
            return dest, title, ident
        except requests.RequestException:
            _check(cancel)
            raise UserError(NETWORK) from None
        except ValueError:
            raise UserError(RESTRICTED) from None


def _fetch_media(session, media, dest, cancel, progress):
    response, _ = _open(session, media, cancel, True)
    with response:
        total = int(response.headers.get("Content-Length") or 0)
        written, percent = 0, -1
        with dest.open("wb") as output:
            for block in response.iter_content(256 * 1024):
                _check(cancel)
                written += output.write(block)
                if total:
                    next_percent = min(99, written * 100 // total)
                    if next_percent != percent:
                        percent = next_percent
                        progress(f"正在下载视频… {percent}%", percent)
    if not written or (total and written != total):
        raise UserError(BAD_MEDIA)
    with dest.open("rb") as video:
        if video.read(12)[4:8] != b"ftyp":
            raise UserError(BAD_MEDIA)
