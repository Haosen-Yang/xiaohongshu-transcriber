"""Prepare verified local dependencies for Windows. No sign-in or API key required."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil
import sys
import sysconfig
from zipfile import ZipFile

import requests

ROOT = Path(__file__).resolve().parent
REVISION = "7e7c69a577fa2725dfedbe34b5e999336e30a19b"
MODEL_BASE = f"https://huggingface.co/handy-computer/Qwen3-ASR-0.6B-GGUF/resolve/{REVISION}/"


def require_file(path: Path, url: str, checksum: str) -> Path:
    """Accept a pre-positioned file or download to a temporary path before validation."""
    path.parent.mkdir(exist_ok=True, parents=True)
    candidate = path if path.exists() else path.with_suffix(path.suffix + ".part")
    if candidate != path:
        print(f"正在下载 {path.name} …", flush=True)
        with requests.get(url, stream=True, timeout=(15, 90)) as r:
            r.raise_for_status()
            with candidate.open("wb") as out:
                for data in r.iter_content(1024 * 1024):
                    out.write(data)
    with candidate.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != checksum:
        raise SystemExit(f"{candidate} 校验失败。请从 {url} 重新获取对应版本。")
    if candidate != path:
        candidate.replace(path)
    print(f"已校验 {path.name}", flush=True)
    return path


STAGE = ROOT / ".xhs-build"
TOOLS = ROOT / ".xhs-tools"
MODEL = "Qwen3-ASR-0.6B-Q4_K_M.gguf"
SDK = "1.0.4402.50"


def prepare_cpu():
    native = Path(sysconfig.get_path("purelib")) / "transcribe_cpp_native" / "_native"
    dest = STAGE / "cpu"
    dest.mkdir(exist_ok=True, parents=True)
    for name in ("ggml.dll", "ggml-base.dll", "transcribe.dll"):
        shutil.copy2(native / name, dest / name)
    for library in native.glob("ggml-cpu-*.dll"):
        shutil.copy2(library, dest / library.name)


def prepare_browser():
    folder = TOOLS / "webview2"
    name = f"microsoft.web.webview2.{SDK}.nupkg"
    package = require_file(folder / name,
                           f"https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/{SDK}/{name}",
                           "ce932a5fc2e49a050839434eec3d31f8ff0b7cb8e2ffcc79cb541b256f4b1f2b")
    with ZipFile(package) as archive:
        for path in ("build/native/x64/WebView2Loader.dll",
                     "lib/net462/Microsoft.Web.WebView2.Core.dll",
                     "lib/net462/Microsoft.Web.WebView2.WinForms.dll"):
            (folder / Path(path).name).write_bytes(archive.read(path))


def prepare_installer():
    package = require_file(TOOLS / "nsis-3.13.zip",
                           "https://downloads.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip",
                           "ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8")
    with ZipFile(package) as archive:
        archive.extractall(TOOLS)


if __name__ == "__main__":
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise SystemExit("请用 64 位 Windows 和 Python 3.12 运行。")
    parser = argparse.ArgumentParser()
    parser.add_argument("--installer", action="store_true", help="同时准备 NSIS 安装包编译工具")
    args = parser.parse_args()
    prepare_cpu()
    prepare_browser()
    require_file(STAGE / MODEL, MODEL_BASE + MODEL,
                 "5b58f32a58ffa2c8783e0b0963485623e286e6272d953dfc9e28bc3447dee0c0")
    if args.installer:
        prepare_installer()
    print(r"请在 PowerShell 中运行 .\xhs_app\browser\build.ps1 编译内置浏览器。")
