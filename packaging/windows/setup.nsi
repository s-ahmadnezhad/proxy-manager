Unicode true
!include "x64.nsh"
!include "LogicLib.nsh"
Name "Proxy Manager"
OutFile "${OUTPUT}"
InstallDir "$PROGRAMFILES64\Proxy Manager"
RequestExecutionLevel admin
Icon "../../assets/proxy-icon.ico"
UninstallIcon "../../assets/proxy-icon.ico"
SetCompressor /SOLID zlib
ShowInstDetails show
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "This build requires 64-bit Windows."
    Abort
  ${EndIf}
FunctionEnd

!macro StopEngine
  IfFileExists "$INSTDIR\engine\state\process.json" 0 +5
  ExecWait '"$INSTDIR\runtime\pythonw.exe" "$INSTDIR\src\windows_routing.py" stop bnVsbA==' $0
  StrCmp $0 0 +3
  MessageBox MB_ICONSTOP "Could not stop the routing engine. Turn routing off and try again."
  Abort
!macroend

Section
  SetShellVarContext all
  SetRegView 64
  !insertmacro StopEngine
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "/oname=vc_redist.x64.exe" "${PAYLOAD}/vc_redist.x64.exe"
  ExecWait '"$PLUGINSDIR\vc_redist.x64.exe" /install /quiet /norestart' $0
  ${If} $0 != 0
  ${AndIf} $0 != 1638
  ${AndIf} $0 != 3010
    MessageBox MB_ICONSTOP "Visual C++ runtime installation failed ($0)."
    Abort
  ${EndIf}
  SetOutPath "$INSTDIR"
  File /r "${PAYLOAD}/app/*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\Proxy Manager.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\src\main.py"' "$INSTDIR\assets\proxy-icon.ico"
  CreateShortcut "$DESKTOP\Proxy Manager.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\src\main.py"' "$INSTDIR\assets\proxy-icon.ico"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\ProxyManagerDesktop" "DisplayName" "Proxy Manager"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\ProxyManagerDesktop" "DisplayIcon" "$INSTDIR\assets\proxy-icon.ico"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\ProxyManagerDesktop" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd

Section "Uninstall"
  SetShellVarContext all
  SetRegView 64
  !insertmacro StopEngine
  Delete "$SMPROGRAMS\Proxy Manager.lnk"
  Delete "$DESKTOP\Proxy Manager.lnk"
  DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\ProxyManagerDesktop"
  RMDir /r "$INSTDIR\assets"
  RMDir /r "$INSTDIR\engine"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\src"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
