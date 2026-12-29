"""默认使用本机语音模型。联网转写、校稿均要求显式授权。"""
from __future__ import annotations

import os
import sys
import re
import time
import tempfile
import queue
from array import array
from pathlib import Path
from datetime import datetime
from threading import Event

import win_audio
import note_browser
import deepseek
import proofread
from xhs_source import UserError, download

ASSETS = Path(__file__).resolve().parent
FROZEN = getattr(sys, "frozen", False)
ENGINE = ASSETS / "engine" if FROZEN else ASSETS.parent / ".xhs-build"
CPU = ENGINE / "cpu"
MODEL = ENGINE / "Qwen3-ASR-0.6B-Q4_K_M.gguf"
RATE = 16000
FORMATS = {".mp4", ".mov", ".m4v", ".m4a", ".aac", ".mp3", ".wav", ".wma", ".wmv", ".flac"}


class Cancelled(Exception):
    pass


def timecode(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes:02d}:{seconds:02d}"


def ensure_running(cancel: Event):
    if cancel.is_set():
        raise Cancelled()


def segments(audio, length, cloud=False):
    """在静音附近切分，连续取样。远程接口的每段均短于 120 秒。"""
    low, high, limit = (94, 114, 118) if cloud else (19, 26, 29)
    start = 0
    window = RATE // 4
    while length - start > limit * RATE:
        search = start + low * RATE
        audio.seek(2 * search)
        samples = memoryview(audio.read((high-low) * 2 * RATE)).cast("h")
        quiet = min(range(0, len(samples), window),
                    key=lambda i: sum(map(abs, samples[i:i + window:8])))
        end = search + quiet + window // 2
        yield start, end
        start = end
    if start < length:
        yield start, length


def record_loopback(dest, cancel, finish, event):
    """仅在用户明确点按开始后录默认播放设备。没有回环设备时停止，绝不使用麦克风。"""
    import audioop
    import pyaudiowpatch as pa
    chunks = queue.Queue(maxsize=256)
    overflow = Event()

    def receive(data, frames, timing, status):
        if finish.is_set() or cancel.is_set():
            return None, pa.paComplete
        try:
            if status & pa.paInputOverflow:
                raise queue.Full
            chunks.put_nowait(data)
        except queue.Full:
            overflow.set()
            return None, pa.paAbort
        return None, pa.paContinue

    try:
        with pa.PyAudio() as system, dest.open("wb") as out:
            info = system.get_default_wasapi_loopback()
            channels, rate = info["maxInputChannels"], round(info["defaultSampleRate"])
            if not info["isLoopbackDevice"] or not channels:
                raise UserError("没有找到能录制的播放设备，请选择本地视频。")
            stream = system.open(format=pa.paInt16, channels=channels, rate=rate, input=True,
                                 input_device_index=info["index"], frames_per_buffer=2048,
                                 stream_callback=receive)
            try:
                state = None
                first = time.monotonic()
                last = -1
                while not finish.is_set() or not chunks.empty():
                    ensure_running(cancel)
                    now = int(time.monotonic() - first)
                    if last != now:
                        event("record", f"正在录电脑声音   {timecode(now)}", None)
                        last = now
                    if overflow.is_set():
                        raise UserError("录制跟不上当前播放速度。请关闭其他高负载程序后重试。")
                    try:
                        block = chunks.get(timeout=0.15)
                    except queue.Empty:
                        if not stream.is_active() and not finish.is_set():
                            raise UserError("播放设备已断开，请重新连接后录制。")
                        continue
                    if channels == 2:
                        block = audioop.tomono(block, 2, .5, .5)
                    elif channels > 2:
                        samples = memoryview(block).cast("h")
                        block = array("h", (sum(samples[i:i+channels]) // channels
                                            for i in range(0, len(samples), channels))).tobytes()
                    converted, state = audioop.ratecv(block, 2, 1, rate, RATE, state)
                    out.write(converted)
            finally:
                stream.close()
            ensure_running(cancel)
            if out.tell() < RATE:
                raise UserError("没有录到电脑播放的声音。请确认视频正在播放并已开启声音。")
            return out.tell() // 2
    except (OSError, ValueError, LookupError) as exc:
        raise UserError("无法录制当前播放设备。请确认扬声器或耳机可用，或选择视频文件。") from exc


def _recognize(pcm, frames, cancel, event):
    ensure_running(cancel)
    if frames < RATE // 4:
        raise UserError("音频太短或没有声音，换一条有讲话的视频试试。")
    event("progress", "正在启动本地语音模型…", 18)
    if not MODEL.is_file() or not (CPU / "transcribe.dll").is_file():
        raise UserError("缺少语音模型或运行库。请重新运行安装包修复。")
    os.environ["TRANSCRIBE_LIBRARY"] = str(CPU / "transcribe.dll")
    os.environ["TRANSCRIBE_BACKEND"] = "cpu"
    with os.add_dll_directory(str(CPU)):
        import transcribe_cpp as tc
        n = max(1, min(4, os.cpu_count() or 2))
        lines = []
        with tc.Model(MODEL, backend="cpu") as model, model.session(n_threads=n) as session:
            with pcm.open("rb") as audio:
                for a, b in segments(audio, frames):
                    ensure_running(cancel)
                    event("progress", f"正在转写   {timecode(a/RATE)} / {timecode(frames/RATE)}",
                          20 + int(78 * a / frames))
                    audio.seek(a * 2)
                    samples = memoryview(audio.read((b-a)*2)).cast("h")
                    if len(samples) != b - a:
                        raise UserError("音频不完整，请重新选择文件。")
                    if max(map(abs, samples)) < 12:
                        continue
                    values = array("f", (value / 32768.0 for value in samples))
                    text = session.run(values).text.strip()
                    ensure_running(cancel)
                    if text:
                        lines.append(text)
                        event("text", text, None)
        if not lines:
            raise UserError("没有识别到讲话。请确认视频有清晰的人声。")
        return "\n".join(lines) + "\n"


def _remote(pcm, frames, cancel, event, client):
    lines = []
    with pcm.open("rb") as audio:
        for a,b in segments(audio, frames, cloud=True):
            ensure_running(cancel)
            event("progress", f"DeepSeek 正在转写   {timecode(a/RATE)} / {timecode(frames/RATE)}",
                  20 + int(74*a/frames))
            audio.seek(2*a)
            data = audio.read((b-a)*2)
            if len(data) != (b-a)*2:
                raise UserError("音频分段不完整，已停止上传。")
            if max(map(abs,memoryview(data).cast("h"))) < 12:
                continue
            ensure_running(cancel)
            line = client.recognize(data)
            if line:
                lines.append(line)
                event("text",line,None)
    if not lines:
        raise UserError("没有识别到讲话，请检查原视频。")
    return "\n".join(lines) + "\n"


def save_txt(outdir: Path, title: str, text: str, *, original=None):
    outdir.mkdir(parents=True, exist_ok=True)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ', title)
    name = " ".join(name.split()).encode("utf-16le")[:112].decode("utf-16le", "ignore").strip(" .")
    name = f"{datetime.now():%Y-%m-%d %H%M%S}  {name or '小红书视频'}"
    if original is not None:
        name = original.stem + "（校对稿）"
    temp = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=outdir, delete=False, encoding="utf-8-sig", suffix=".tmp") as f:
            temp = Path(f.name)
            f.write(text)
        i = 1
        while True:
            path = outdir / (name + (f" ({i})" if i > 1 else "") + ".txt")
            try:
                temp.rename(path)  # Windows 上存在同名文件时保留原稿
                return path
            except FileExistsError:
                i += 1
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def run(source: str | Path | None, folder: Path, cancel: Event, finish: Event, event,
        *, speech="local", proof="off", words=None, authorize=None):
    if speech not in ("local","ds") or proof not in ("local","ds","off"):
        raise UserError("请重新选择转写或校稿模式。")
    client = None
    try:
        def recognize(pcm, frames):
            nonlocal client
            ensure_running(cancel)
            if frames < RATE // 4:
                raise UserError("音频太短或没有声音。")
            if speech == "ds":
                key = authorize(frames / RATE, None) if authorize else None
                if not key:
                    raise Cancelled()
                client = deepseek.Client(key, speech=True, proof=proof=="ds")
                return _remote(pcm, frames, cancel, event, client)
            return _recognize(pcm, frames, cancel, event)

        title, text = _prepare(source,cancel,finish,event,recognize)
        ensure_running(cancel)
        original = save_txt(folder,title,text)
        if proof == "off":
            return original
        event("original", original, None)
        try:
            ensure_running(cancel)
            if proof == "ds":
                if not client:
                    key = authorize(None,len(text)) if authorize else None
                    if not key:
                        raise Cancelled()
                    client = deepseek.Client(key, proof=True)
                def progress(done,total):
                    event("progress",f"DeepSeek 正在校稿   {done} / {total} 字",95+int(done*4/total))
                corrected = proofread.smart(text,client.correct,lambda:ensure_running(cancel),progress)
            else:
                event("progress","正在本地校稿…",98)
                corrected = proofread.local(text, words)
            ensure_running(cancel)
            if corrected == text:
                event("notice","已校稿，未发现需要修改的地方。原稿已保存。",None)
                return original
            return save_txt(folder,title,corrected,original=original)
        except Cancelled:
            message = "已取消校稿。"
        except UserError as exc:
            message = str(exc)
        except OSError:
            message = "校对稿保存失败，请检查磁盘空间和文件夹权限。"
        event("notice","原稿已保存。" + message,None)
        return original
    finally:
        if client:
            client.close()


def _prepare(source,cancel,finish,event,recognize):
    with tempfile.TemporaryDirectory(prefix="XHS-Voice-") as temp:
        working = Path(temp)
        pcm = working / "sound.pcm"
        if source is None:
            title = "电脑录音"
            frames = record_loopback(pcm, cancel, finish, event)
        else:
            local = isinstance(source, Path)
            if local:
                media = source
                title = media.stem
                if not media.is_file() or media.suffix.lower() not in FORMATS:
                    raise UserError("请选择电脑上的 MP4、MOV、MP3 或 WAV 等音视频文件。")
            else:
                seconds = 0
                def resolve(url, stop):
                    nonlocal seconds
                    video = note_browser.resolve(url, stop)
                    seconds = video.seconds
                    return video
                def progress(text, value):
                    event("progress", text, 2 if value is None else int(value * .12))
                media, title, _ = download(source, working, cancel, progress, browser=resolve)
            ensure_running(cancel)
            event("progress", "正在提取音频…", 14)
            try:
                frames = win_audio.decode(media, pcm, lambda: ensure_running(cancel))
            except OSError as exc:
                raise UserError("Windows 无法读取音轨。请确认视频有声音，或改用 MP4、MP3、WAV 文件。") from exc
            if not local:
                media.unlink(missing_ok=True)
                if seconds and abs(frames/RATE - seconds) > max(3, seconds*.005):
                    raise UserError("取得的音轨和笔记时长不一致，已停止转写。请重新复制完整分享链接。")
        return title, recognize(pcm, frames)

