$ErrorActionPreference='Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
$source=(Resolve-Path -LiteralPath '..\.xhs-build\dist-v2\小红书转文字').Path
$licenses=(Resolve-Path -LiteralPath '.\notices').Path
$paths = @{}
foreach($f in Get-ChildItem -LiteralPath $source -File -Recurse){$paths[$f.FullName.Substring($source.Length+1)]=$true}
foreach($f in Get-ChildItem -LiteralPath $licenses -File -Recurse){$paths[('第三方许可\'+$f.FullName.Substring($licenses.Length+1))]=$true}
$dirs = @{}
$manifest = foreach ($file in $paths.Keys) {
    $dir=Split-Path -Path $file -Parent
    while($dir){$dirs[$dir]=$true; $dir=Split-Path -Path $dir -Parent}
    'Delete "$INSTDIR\'+$file.Replace('$','$$')+'"'
}
foreach ($dir in $dirs.Keys | Sort-Object Length -Descending) {
    $manifest+='RMDir "$INSTDIR\'+$dir.Replace('$','$$')+'"'
}
[System.IO.File]::WriteAllLines((Join-Path $PSScriptRoot '..\.xhs-build\installed-files.nsh'), [string[]]$manifest, [System.Text.UTF8Encoding]::new($true))
& '..\.xhs-tools\nsis-3.13\Bin\makensis.exe' /INPUTCHARSET UTF8 /V3 '.\installer.nsi'
if ($LASTEXITCODE -ne 0) {throw '安装包编译失败'}
} finally { Pop-Location }
