$ErrorActionPreference='Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
$stage = (Resolve-Path -LiteralPath '..\.xhs-build').Path
$env:PYTHONUTF8='1'
$env:TRANSCRIBE_BACKEND='cpu'
$env:TRANSCRIBE_LIBRARY= Join-Path $stage 'cpu\transcribe.dll'
& .\browser\build.ps1
$lib=(Resolve-Path -LiteralPath '..\.venv\Lib\site-packages').Path
$opts = @(
   '--windowed','--onedir','--name','小红书转文字','--noupx',
   '--distpath',"$stage\dist-v2",'--workpath',"$stage\build-v2",'--specpath',$PSScriptRoot,
   '--hidden-import','_portaudiowpatch','--copy-metadata','transcribe-cpp',
   '--icon','assets\note.ico','--add-data','assets\note.ico;assets','--add-data','assets\note.png;assets',
   '--add-data',"$stage\browser;browser",
   '--add-binary',"$stage\cpu\*.dll;engine\cpu",
   '--exclude-module','tkinter','--exclude-module','imageio_ffmpeg','--exclude-module','PIL',
   '--exclude-module','yt_dlp','--exclude-module','transcribe_cpp_native','--log-level','WARN',
   'window.pyw'
)
& ..\.venv\Scripts\python.exe -B -m PyInstaller @opts
if ($LASTEXITCODE -ne 0) {throw '应用打包失败'}
$app=Join-Path $stage 'dist-v2\小红书转文字'
foreach($name in 'msvcp140.dll','vcruntime140.dll','vcruntime140_1.dll'){
   $to=Join-Path $app "_internal\$name"
   if(-not (Test-Path -LiteralPath $to)) {Copy-Item -LiteralPath "$lib\PySide6\$name" -Destination $to}
}
$source=Join-Path $stage 'Qwen3-ASR-0.6B-Q4_K_M.gguf'
if((Get-FileHash -LiteralPath $source).Hash -ne '5b58f32a58ffa2c8783e0b0963485623e286e6272d953dfc9e28bc3447dee0c0'){throw '本地语音模型校验失败'}
Copy-Item -LiteralPath $source -Destination "$app\_internal\engine"
Get-ChildItem -LiteralPath $app -Name
} finally { Pop-Location }
