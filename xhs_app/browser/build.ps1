param([switch]$TestOnly)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
$sdk=(Resolve-Path -LiteralPath '..\..\.xhs-tools\webview2').Path
$folder=if($TestOnly){'wv-test'}else{'browser'}
$out=Join-Path (Resolve-Path -LiteralPath '..\..\.xhs-build').Path $folder
New-Item -ItemType Directory -Path $out -Force | Out-Null
foreach($dll in 'WebView2Loader.dll','Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll'){
  Copy-Item -LiteralPath (Join-Path $sdk $dll) -Destination $out -Force
}
$opts=@('/nologo','/target:winexe','/platform:x64','/optimize+','/utf8output',"/out:$out\NoteBrowser.exe",
    '/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:System.Web.Extensions.dll',
    "/r:$sdk\Microsoft.Web.WebView2.Core.dll","/r:$sdk\Microsoft.Web.WebView2.WinForms.dll",
    '/resource:player.js,player.js','/win32icon:..\assets\note.ico')
if($TestOnly){$opts+='/define:WEBVIEW_TEST'}
& "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe" @opts 'NoteBrowser.cs'
if ($LASTEXITCODE -ne 0) {throw '内置浏览器编译失败'}
Get-Item -LiteralPath "$out\NoteBrowser.exe" | Select-Object Name,Length
} finally { Pop-Location }
