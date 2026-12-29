Unicode true
!include "MUI2.nsh"
!include "nsDialogs.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!include "WinVer.nsh"

!define NAME "小红书转文字"
!define BIN "小红书转文字.exe"
!define DEST "..\.xhs-build\dist-v2\小红书转文字"
!define REGISTER "Software\Microsoft\Windows\CurrentVersion\Uninstall\NoteVoiceXHS"
Name "${NAME}"
Caption "安装小红书转文字"
OutFile "..\.xhs-build\小红书转文字-2.0-安装包.exe"
InstallDir "$LOCALAPPDATA\Programs\NoteVoiceXHS"
RequestExecutionLevel user
SetCompressor zlib
CRCCheck force
BrandingText "小红书转文字   2.0"
AutoCloseWindow true
ShowInstDetails nevershow
ShowUninstDetails nevershow
InstallButtonText "安装并打开"
VIProductVersion "2.0.0.0"
VIAddVersionKey "ProductName" "${NAME}"
VIAddVersionKey "FileDescription" "小红书转文字离线安装包"
VIAddVersionKey "FileVersion" "2.0.0"
VIAddVersionKey "LegalCopyright" "小红书转文字 · 独立工具"
!define MUI_ICON "assets\note.ico"
!define MUI_UNICON "assets\note.ico"
!define MUI_ABORTWARNING
Page custom Welcome
!insertmacro MUI_PAGE_INSTFILES
!define MUI_UNCONFIRMPAGE_TEXT_TOP "即将移除小红书转文字和随附的本地语音模型。你保存在文档中的逐字稿会继续保留。"
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

!macro RequireClosed
    System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "Local\XHSNoteVoice_Desktop_v1") p.r0'
    ${If} $0 != 0
        System::Call 'kernel32::CloseHandle(p r0)'
        MessageBox MB_OK|MB_ICONINFORMATION "请先关闭正在运行的「小红书转文字」，然后重试。" /SD IDOK
        SetErrorLevel 9
        Abort
    ${EndIf}
!macroend

Function .onInit
    ${IfNot} ${RunningX64}
    ${OrIfNot} ${AtLeastWin10}
        MessageBox MB_OK|MB_ICONSTOP "请在 64 位的 Windows 10 或 Windows 11 电脑上运行。" /SD IDOK
        Abort
    ${EndIf}
    !insertmacro RequireClosed
FunctionEnd

Function Welcome
    !insertmacro MUI_HEADER_TEXT "小红书转文字" "Windows 电脑版    ·    自带离线语音模型"
    nsDialogs::Create 1018
    Pop $0
    ${If} $0 == error
        Abort
    ${EndIf}
    ${NSD_CreateIcon} 3u 11u 26u 26u ""
    Pop $R8
    ${NSD_SetIconFromInstaller} $R8 $R7
    ${NSD_CreateLabel} 36u 9u 260u 22u "点一次安装，就能开始转写"
    Pop $1
    CreateFont $2 "Microsoft YaHei UI" 12 700
    SendMessage $1 ${WM_SETFONT} $2 0
    ${NSD_CreateLabel} 36u 34u 260u 24u "默认免费转写和校稿，无需独立显卡。可选用自己的 DeepSeek 密钥，付费前会再次确认。"
    Pop $1
    ${NSD_CreateLabel} 36u 63u 255u 37u "安装后自动打开。点「登录小红书」扫码，再粘贴链接。稿件保存在文档中的「小红书逐字稿」。"
    Pop $1
    ${NSD_CreateLabel} 36u 106u 259u 25u "请预留约 1 GB 磁盘空间。安装过程无需下载其他文件。"
    Pop $1
    GetDlgItem $3 $HWNDPARENT 1
    SendMessage $3 ${WM_SETTEXT} 0 "STR:安装并打开"
    nsDialogs::Show
    ${NSD_FreeIcon} $R7
FunctionEnd

Section "小红书转文字"
    SetShellVarContext current
    SetOutPath "$INSTDIR"
    File "${DEST}\${BIN}"
    SetOutPath "$INSTDIR\_internal"
    File /r /x "*.gguf" "${DEST}\_internal\*.*"
    SetOutPath "$INSTDIR\_internal\engine"
    SetCompress off
    File "${DEST}\_internal\engine\Qwen3-ASR-0.6B-Q4_K_M.gguf"
    SetCompress auto
    SetOutPath "$INSTDIR\第三方许可"
    File /r "notices\*.*"
    SetOutPath "$INSTDIR"
    WriteUninstaller "$INSTDIR\卸载.exe"
    CreateShortcut "$DESKTOP\${NAME}.lnk" "$INSTDIR\${BIN}" "" "$INSTDIR\${BIN}" 0
    CreateShortcut "$SMPROGRAMS\${NAME}.lnk" "$INSTDIR\${BIN}" "" "$INSTDIR\${BIN}" 0
    WriteRegStr HKCU "${REGISTER}" "DisplayName" "${NAME}"
    WriteRegStr HKCU "${REGISTER}" "DisplayIcon" "$INSTDIR\${BIN}"
    WriteRegStr HKCU "${REGISTER}" "DisplayVersion" "2.0.0"
    WriteRegStr HKCU "${REGISTER}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${REGISTER}" "UninstallString" '$\"$INSTDIR\卸载.exe$\"'
    WriteRegDWORD HKCU "${REGISTER}" "NoModify" 1
    WriteRegDWORD HKCU "${REGISTER}" "NoRepair" 1
    WriteRegDWORD HKCU "${REGISTER}" "EstimatedSize" 702000
SectionEnd

Function .onInstSuccess
    IfSilent +2 0
    Exec '"$INSTDIR\${BIN}"'
FunctionEnd

Function un.onInit
    !insertmacro RequireClosed
FunctionEnd

Section "Uninstall"
    SetShellVarContext current
    Delete "$DESKTOP\${NAME}.lnk"
    Delete "$SMPROGRAMS\${NAME}.lnk"
    DeleteRegKey HKCU "${REGISTER}"
    !include "..\.xhs-build\installed-files.nsh"
    Delete "$INSTDIR\卸载.exe"
    RMDir "$INSTDIR"
SectionEnd
