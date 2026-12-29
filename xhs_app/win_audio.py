"""Decode local files via Windows Media Foundation, without enabling video output."""
from __future__ import annotations

import ctypes as C
from contextlib import contextmanager
from uuid import UUID
from pathlib import Path
from functools import lru_cache

P = C.c_void_p
U = C.c_uint32
OUT = C.POINTER(P)
AUDIO = 0xFFFFFFFD
ALL = 0xFFFFFFFE
BASE = "-0000-0010-8000-00aa00389b71"
MAJOR = "48eba18e-f8c9-4687-bf11-0a74c9f96a8f"
SUBTYPE = "f7e34c9a-42e8-4714-b74b-cb29d72c35e5"
FORMAT = {
    "37e48bf5-645e-4c5b-89de-ada9e29b696a": 1,      # channels
    "5faeeae7-0290-4c31-9e8a-c534f68d9dba": 16000,  # samples/sec
    "f2deb57f-40fa-4764-aa33-ed4f2d1ff669": 16,     # bits/sample
    "322de230-9eeb-43bd-ab7a-ff412251541d": 2,      # block alignment
    "1aab75c8-cfef-451c-ab95-ac034b8e1731": 32000,  # bytes/sec
}


def guid(value):
    return C.create_string_buffer(UUID(value).bytes_le)


def check(hr):
    if hr < 0:
        raise OSError(f"Media Foundation HRESULT 0x{hr & 0xffffffff:08X}")


@lru_cache(None)
def method(slot, *types):
    # COM method numbers from Windows SDK mfobjects.h and mfreadwrite.h.
    proto = C.WINFUNCTYPE(C.c_int32, P, *types)

    def call(obj, *args):
        table = C.cast(obj, C.POINTER(OUT))[0]
        check(proto(table[slot])(obj, *args))
    return call


@contextmanager
def interface():
    pointer = P()
    try:
        yield pointer
    finally:
        if pointer:
            method(2)(pointer)  # IUnknown::Release


@contextmanager
def media_foundation():
    ole = C.WinDLL("ole32.dll")
    platform = C.WinDLL("mfplat.dll")
    check(ole.CoInitializeEx(None, 0))
    try:
        check(platform.MFStartup(0x00020070, 0))
        try:
            yield platform
        finally:
            platform.MFShutdown()
    finally:
        ole.CoUninitialize()


def set_pcm(platform, reader):
    select = method(4, U, U)
    select(reader, ALL, 0)
    select(reader, AUDIO, 1)
    with interface() as fmt:
        check(platform.MFCreateMediaType(C.byref(fmt)))
        put_guid = method(24, P, P)
        put_guid(fmt, guid(MAJOR), guid("73647561" + BASE))
        put_guid(fmt, guid(SUBTYPE), guid("00000001" + BASE))
        for key, value in FORMAT.items():
            method(21, P, U)(fmt, guid(key), value)
        method(7, U, P, P)(reader, AUDIO, None, fmt)


def decode(source: Path, pcm: Path, check_cancel):
    """Write signed 16-bit, mono, 16 kHz PCM. The caller owns the temporary file."""
    with media_foundation() as platform, interface() as reader:
        library = C.WinDLL("mfreadwrite.dll")
        create = library.MFCreateSourceReaderFromURL
        create.argtypes = [C.c_wchar_p, P, OUT]
        check(create(str(source.resolve(strict=True)), None, C.byref(reader)))
        set_pcm(platform, reader)
        read = method(9, U, U, P, P, P, OUT)
        to_buffer = method(41, OUT)
        lock = method(3, OUT, P, P)
        unlock = method(4)
        flags = U()
        with pcm.open("wb") as target:
            while True:
                check_cancel()
                with interface() as sample:
                    read(reader, AUDIO, 0, None, C.byref(flags), None, C.byref(sample))
                    if flags.value & 1:
                        raise OSError("音频流读取失败")
                    if sample:
                        with interface() as buffer:
                            to_buffer(sample, C.byref(buffer))
                            data, length = P(), U()
                            lock(buffer, C.byref(data), None, C.byref(length))
                            try:
                                target.write(C.string_at(data, length.value))
                            finally:
                                unlock(buffer)
                    if flags.value & 2:
                        break
            return target.tell() // 2

