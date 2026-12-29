# 小红书转文字

把小红书视频或本地音视频转成可复制的 TXT 逐字稿。默认使用千问模型在 Windows 电脑上识别语音，无需独立显卡或 API Key。转写与校稿可以分别选择。

![小红书转文字主界面，默认使用本地千问和基础校稿](docs/main.png)

## 使用方法

1. 点 **登录小红书**，在弹出的小红书官网窗口自行登录。确认网页显示头像后点 **完成并返回**。内置浏览器独立保存登录状态，过期后需要重新登录。
2. 在视频笔记里点 **分享 → 复制链接**。回到软件点 **粘贴**，再点 **开始转写**。可以连同文案一起粘贴，一次处理一条笔记。
3. 逐字稿会分段显示，完成后点 **复制全文** 或 **打开 TXT**。文件自动保存到 Windows 文档目录下的 `小红书逐字稿`。
4. 如果校稿有改动，会额外保存一份校对稿。可在界面切换两份稿件，复制和打开操作都针对当前选中的版本。

分享链接可能失效，图文笔记、无法在网页播放或没有完整音轨的内容也可能无法直接处理。可以重新复制链接，或通过 **选择本地视频** 导入已有文件。使用本地文件无需登录。

## 识别与校稿

| 语音转写 | 自动校稿 | 发送给 DeepSeek 的内容 |
| --- | --- | --- |
| 本地千问 | 本地基础或关闭 | 无 |
| 本地千问 | DeepSeek 智能 | 仅逐字稿文本 |
| DeepSeek | 本地基础或关闭 | 分段音频 |
| DeepSeek | DeepSeek 智能 | 分段音频和逐字稿文本 |

- **本地基础校稿**使用常见搭配和自定义词表。例如在「校稿词表」写一行 `集电级电流=集电极电流`。人名、数字和专业术语建议对照原音复核。
- **云端功能**需要自己的密钥。点「DeepSeek 密钥」可选择仅本次使用，或保存到 Windows 凭据管理器。每次任务都会在付费调用前请求确认。长音频自动分段，[语音识别](https://api-docs.deepseek.com/zh-cn/guides/asr/)与[文本校稿](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)分别计费。
- **录电脑声音**会录下当前播放设备的所有声音，包括通知和通话。使用前请关闭其他有声应用，结束时点「结束录音并转写」。程序不会主动打开麦克风。

## 从源码运行

需要 64 位 Windows 10 或 11、[Python 3.12 x64](https://www.python.org/downloads/windows/) 和 Git。网页功能依赖 [Microsoft Edge WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/) 以及 Windows 自带的 .NET Framework 编译器。音频解码使用 Windows Media Foundation。

在 PowerShell 中执行。也可以下载源码 ZIP，解压后进入仓库目录，跳过前两行。

```powershell
git clone https://github.com/Haosen-Yang/xiaohongshu-transcriber.git
Set-Location xiaohongshu-transcriber
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe prepare.py
.\xhs_app\browser\build.ps1
.\.venv\Scripts\pythonw.exe .\xhs_app\window.pyw
```

首次准备会下载约 590 MB 的 [Qwen3-ASR-0.6B Q4_K_M 模型](https://huggingface.co/handy-computer/Qwen3-ASR-0.6B-GGUF/tree/7e7c69a577fa2725dfedbe34b5e999336e30a19b) 和 WebView2 SDK。也可以预先将 `Qwen3-ASR-0.6B-Q4_K_M.gguf` 放到 `.xhs-build`，将 `microsoft.web.webview2.1.0.4402.50.nupkg` 放到 `.xhs-tools\webview2`。`prepare.py` 会核对文件的 SHA-256。

## 测试与构建

以下测试使用本地模拟网页、Windows 合成语音和临时视频。无需小红书账号或付费调用。完整测试需要可用的 Windows 桌面、系统语音和上述本地模型。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\xhs_app\browser\build.ps1 -TestOnly
.\.venv\Scripts\python.exe -m unittest discover -s xhs_app -v
```

生成 Windows 安装包时，在仓库根目录运行以下命令。`--installer` 额外准备 NSIS，输出文件为 `.xhs-build\小红书转文字-2.0-安装包.exe`。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe prepare.py --installer
.\xhs_app\build.ps1
.\xhs_app\package.ps1
```

## 隐私与许可

处理分享链接需要访问小红书网页和媒体服务器。程序在临时目录中处理下载媒体和音频，正常结束时自动清理。内置浏览器另有本机缓存，在「登录小红书」窗口点「清除本机登录」可清除该浏览器的登录和网站数据。请勿在公开问题中粘贴密钥、完整分享参数、登录信息或私人稿件。

请只处理有权使用的内容。本项目独立开发，与小红书无隶属关系。原创代码采用 [MIT](LICENSE) 许可，第三方组件和模型见 [许可与来源](xhs_app/notices/)。

需要批量整理分 P 或课程合集时，可以使用独立的 [B 站转文字](https://github.com/Haosen-Yang/bilibili-transcriber)。
