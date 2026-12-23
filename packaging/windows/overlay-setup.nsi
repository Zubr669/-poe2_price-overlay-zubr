; Windows setup for the PoE2 price overlay. Bundles a private Python runtime.

Unicode true
Name "PoE2 Price Overlay"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\PoE2 Price Overlay"
RequestExecutionLevel user
SetCompressor /SOLID lzma

!include "MUI2.nsh"

!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "Install"
  SetOutPath "$INSTDIR"
  File /r "${PAYLOAD}\*.*"

  WriteUninstaller "$INSTDIR\Uninstall.exe"

  CreateDirectory "$SMPROGRAMS\PoE2 Price Overlay"
  CreateShortCut "$SMPROGRAMS\PoE2 Price Overlay\PoE2 Price Overlay.lnk" \
    "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\overlay.pyw"' \
    "$INSTDIR\assets\tray-icon.ico" 0
  CreateShortCut "$SMPROGRAMS\PoE2 Price Overlay\Uninstall.lnk" \
    "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\PoE2 Price Overlay.lnk" \
    "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\overlay.pyw"' \
    "$INSTDIR\assets\tray-icon.ico" 0

  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PoE2PriceOverlay" \
    "DisplayName" "PoE2 Price Overlay"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PoE2PriceOverlay" \
    "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PoE2PriceOverlay" \
    "DisplayIcon" "$INSTDIR\assets\tray-icon.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PoE2PriceOverlay" \
    "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PoE2PriceOverlay" \
    "Publisher" "PoE2 price overlay"
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PoE2PriceOverlay" \
    "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PoE2PriceOverlay" \
    "NoRepair" 1
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\PoE2 Price Overlay.lnk"
  Delete "$SMPROGRAMS\PoE2 Price Overlay\PoE2 Price Overlay.lnk"
  Delete "$SMPROGRAMS\PoE2 Price Overlay\Uninstall.lnk"
  RMDir "$SMPROGRAMS\PoE2 Price Overlay"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PoE2PriceOverlay"
  RMDir /r "$INSTDIR"
SectionEnd
