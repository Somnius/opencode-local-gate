; The Windows setup of oc: per user, no administrator rights, one fixed folder. Built by build.sh with
;   makensis /DVERSION=0.4.0-beta.1 /DVERSION_NUM=0.4.0 /DSTAGE=<folder with the files> /DOUT=<setup.exe> installer.nsi
; Exit codes of a silent install (/S): 0 done, 2 oc is in use, 3 files could not be written, 4 wrong Windows,
; 5 done, but PATH could not be changed. A silent uninstall gives 0 at once and goes on in the background, as NSIS does; only
; uninstall.exe /S _?=<folder> waits and gives the real code, but leaves uninstall.exe behind.
Unicode true
ManifestDPIAware true
SetCompressor /SOLID lzma
SetCompressorDictSize 64
RequestExecutionLevel user

!include "MUI2.nsh"
!include "nsDialogs.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "FileFunc.nsh"

!define NAME "oc-local-opencode"
!define PUBLISHER "Lefteros.com"
!define HOMEPAGE "https://github.com/Somnius/oc-local-opencode"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${NAME}"

Name "oc (opencode on a local model)"
OutFile "${OUT}"
BrandingText "${NAME} ${VERSION}"
VIProductVersion "${VERSION_NUM}.0"
VIAddVersionKey "ProductName" "${NAME}"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "FileDescription" "oc setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "MIT"

!define MUI_ICON "oc.ico"
!define MUI_UNICON "oc.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "side.bmp"
!define MUI_WELCOMEFINISHPAGE_BITMAP_STRETCH AspectFitHeight
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "side.bmp"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "oc ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "opencode on a model that runs on your own PC. The model loads when you ask something, and frees the graphics card after 5 minutes without a question.$\r$\n$\r$\nThis is a test version: it has not been tried with a real graphics card yet.$\r$\n$\r$\nIt installs for you only, needs no administrator rights and does not start with Windows. opencode, llama.cpp and a model are not included; the readme says where to get them."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${STAGE}\LICENSE.txt"
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "oc is installed"
!define MUI_FINISHPAGE_TEXT_LARGE
!define MUI_FINISHPAGE_TEXT "Open a new window of Terminal or Command Prompt (from the Start menu) and type:$\r$\n$\r$\n    oc model add$\r$\n$\r$\nThen type  oc  in any folder."
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\README.txt"
!define MUI_FINISHPAGE_LINK "${HOMEPAGE}"
!define MUI_FINISHPAGE_LINK_LOCATION "${HOMEPAGE}"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
UninstPage custom un.DataPage un.DataPageLeave
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ; one fixed folder, also against /D=: updates and the uninstaller delete whole subfolders of it
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\${NAME}"
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_OK|MB_ICONSTOP "oc needs 64-bit Windows 10 or newer." /SD IDOK
    SetErrorLevel 4
    Quit
  ${EndIf}
FunctionEnd

; Stop the services of the installed oc. It answers 3 while opencode or a question is using the model. Other trouble
; (a broken old installation, a foreign program on its port) must not block an update or the uninstall.
; Then see that no program of it is still open: a running .exe cannot be opened for writing.
!macro StopOc
  retry:
  StrCpy $2 0
  ${If} ${FileExists} "$INSTDIR\app\oc.py"
  ${AndIf} ${FileExists} "$INSTDIR\py\python.exe"
    nsExec::ExecToLog '"$INSTDIR\py\python.exe" -I "$INSTDIR\app\oc.py" stop'
    Pop $2
  ${EndIf}
  ${For} $3 1 10        ; Windows and virus scanners hold a program a moment longer
    StrCpy $1 0
    !insertmacro CheckFree "bin\oc.exe"
    !insertmacro CheckFree "py\python.exe"
    !insertmacro CheckFree "llama-swap\llama-swap.exe"
    ${If} $1 = 0
    ${OrIf} $2 == 3
      ${ExitFor}
    ${EndIf}
    Sleep 500
  ${Next}
  ${If} $1 != 0
  ${OrIf} $2 == 3
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "oc is in use. Close every window that runs oc or opencode, wait a moment, then press Retry.$\r$\n$\r$\nIf that does not help, restart Windows and try again." /SD IDCANCEL IDRETRY retry
    SetErrorLevel 2
    Abort "oc is in use."
  ${EndIf}
!macroend

!macro CheckFree FILE
  ${If} ${FileExists} "$INSTDIR\${FILE}"
    ClearErrors
    FileOpen $0 "$INSTDIR\${FILE}" a
    ${If} ${Errors}
      StrCpy $1 1
    ${Else}
      FileClose $0
    ${EndIf}
  ${EndIf}
!macroend

; An update moves the old folders aside as a whole. Windows refuses that while any file in them is open, and then
; everything is moved back, so the old version keeps working.
!macro Aside DIR
  ${If} ${FileExists} "$INSTDIR\${DIR}\*.*"
    Rename "$INSTDIR\${DIR}" "$INSTDIR\old\${DIR}"
  ${EndIf}
!macroend
!macro Back DIR
  ${If} ${FileExists} "$INSTDIR\old\${DIR}\*.*"
    Rename "$INSTDIR\old\${DIR}" "$INSTDIR\${DIR}"
  ${EndIf}
!macroend
!macro Each WHAT
  !insertmacro ${WHAT} "app"
  !insertmacro ${WHAT} "py"
  !insertmacro ${WHAT} "llama-swap"
  !insertmacro ${WHAT} "licenses"
  !insertmacro ${WHAT} "bin"
!macroend
!macro Place DIR
  Rename "$INSTDIR\new\${DIR}" "$INSTDIR\${DIR}"
!macroend

Section "oc"
  !insertmacro StopOc
  ; copy everything next to the old version first, so a full disk or a locked file leaves that one working
  RMDir /r "$INSTDIR\new"
  ClearErrors
  SetOutPath "$INSTDIR\new"
  File /r "${STAGE}\*.*"
  ${If} ${Errors}
    SetOutPath "$INSTDIR"
    RMDir /r "$INSTDIR\new"
    MessageBox MB_OK|MB_ICONSTOP "The files could not be written. Is the disk full? Nothing was changed." /SD IDOK
    SetErrorLevel 3
    Abort "The files could not be written."
  ${EndIf}
  SetOutPath "$INSTDIR"
  ; "old" is only there if an update was cut off: put back what is missing, the rest of it is outdated
  ${If} ${FileExists} "$INSTDIR\old\*.*"
    !insertmacro Each Back
    RMDir /r "$INSTDIR\old"
  ${EndIf}
  ClearErrors
  CreateDirectory "$INSTDIR\old"
  !insertmacro Each Aside
  ${If} ${Errors}
    !insertmacro Each Back
    RMDir "$INSTDIR\old"
    RMDir /r "$INSTDIR\new"
    MessageBox MB_OK|MB_ICONSTOP "Another program has a file in $INSTDIR open, so nothing was changed. Restart Windows and run this setup again." /SD IDOK
    SetErrorLevel 3
    Abort "A file is in use; nothing was changed."
  ${EndIf}
  !insertmacro Each Place
  Delete "$INSTDIR\README.txt"
  Rename "$INSTDIR\new\README.txt" "$INSTDIR\README.txt"
  Delete "$INSTDIR\LICENSE.txt"
  Rename "$INSTDIR\new\LICENSE.txt" "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\oc.ico"
  Rename "$INSTDIR\new\oc.ico" "$INSTDIR\oc.ico"
  RMDir "$INSTDIR\new"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  ${If} ${Errors}
    MessageBox MB_OK|MB_ICONSTOP "Some files in $INSTDIR could not be replaced. Restart Windows and run this setup again." /SD IDOK
    SetErrorLevel 3
    Abort "Some files could not be replaced."
  ${EndIf}
  RMDir /r "$INSTDIR\old"

  nsExec::ExecToLog '"$INSTDIR\py\python.exe" -I "$INSTDIR\app\winsetup.py" path-add "$INSTDIR\bin"'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_OK|MB_ICONEXCLAMATION "oc is installed, but this folder could not be added to your PATH. Add it yourself, or start oc with its full path:$\r$\n$\r$\n$INSTDIR\bin" /SD IDOK
    SetErrorLevel 5
  ${EndIf}

  ; a window that stays open and shows what oc can do
  SetOutPath "$PROFILE"
  CreateShortcut "$SMPROGRAMS\oc (local opencode).lnk" "$SYSDIR\cmd.exe" '/k ""$INSTDIR\bin\oc.exe" help"' "$INSTDIR\oc.ico" 0
  SetOutPath "$INSTDIR"

  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "oc (opencode on a local model)"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "URLInfoAbout" "${HOMEPAGE}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\oc.ico"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  SectionGetSize 0 $0
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "EstimatedSize" $0
SectionEnd

Var RemoveData
Var RemoveDataBox

Function un.onInit
  ; only ever from the folder this setup made: a copy of uninstall.exe elsewhere must not delete its neighbours
  ${If} $INSTDIR != "$LOCALAPPDATA\Programs\${NAME}"
    MessageBox MB_OK|MB_ICONSTOP "This is not the folder oc was installed in. Use Settings > Apps." /SD IDOK
    SetErrorLevel 4
    Quit
  ${EndIf}
  ; uninstall.exe /S /FORGET: a silent uninstall with the box ticked
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/FORGET" $1
  ${IfNot} ${Errors}
    StrCpy $RemoveData ${BST_CHECKED}
  ${EndIf}
FunctionEnd

Function un.DataPage
  !insertmacro MUI_HEADER_TEXT "Remove oc" "Your model files (.gguf) are never deleted."
  nsDialogs::Create 1018
  Pop $0
  ${NSD_CreateLabel} 0 0 100% 48u "oc keeps a list of your models, and opencode's settings name the local model. Keep both if you want to install oc again. Without oc the local model does not answer in opencode."
  Pop $0
  ${NSD_CreateCheckbox} 0 54u 100% 12u "Also remove oc's settings and logs, and its entry in opencode's settings"
  Pop $RemoveDataBox
  ${NSD_SetState} $RemoveDataBox $RemoveData
  nsDialogs::Show
FunctionEnd

Function un.DataPageLeave
  ${NSD_GetState} $RemoveDataBox $RemoveData
FunctionEnd

Section "Uninstall"
  !insertmacro StopOc
  ${If} $RemoveData == ${BST_CHECKED}
    nsExec::ExecToLog '"$INSTDIR\py\python.exe" -I "$INSTDIR\app\winsetup.py" forget'
    Pop $0
    ${If} $0 != 0
      MessageBox MB_OK|MB_ICONEXCLAMATION "Not all settings could be removed. Look in your user folder: .config\oc and .local\state\oc belong to oc, and .config\opencode may still name the provider $\"local$\"." /SD IDOK
    ${EndIf}
  ${EndIf}
  nsExec::ExecToLog '"$INSTDIR\py\python.exe" -I "$INSTDIR\app\winsetup.py" path-remove "$INSTDIR\bin"'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_OK|MB_ICONEXCLAMATION "Your PATH may still name this folder. You can take it out under Settings > System > About > Advanced system settings > Environment Variables:$\r$\n$\r$\n$INSTDIR\bin" /SD IDOK
    SetErrorLevel 5
  ${EndIf}
  RMDir /r "$INSTDIR\new"
  RMDir /r "$INSTDIR\old"
  ClearErrors
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\py"
  RMDir /r "$INSTDIR\llama-swap"
  RMDir /r "$INSTDIR\licenses"
  Delete "$INSTDIR\bin\oc.exe"
  RMDir "$INSTDIR\bin"
  Delete "$INSTDIR\README.txt"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\oc.ico"
  ${If} ${Errors}      ; keep the uninstaller and its entry, so it can be tried again
    MessageBox MB_OK|MB_ICONEXCLAMATION "Some files in $INSTDIR could not be removed. Restart Windows and uninstall oc again." /SD IDOK
    SetErrorLevel 3
    Abort "Some files could not be removed."
  ${EndIf}
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\oc (local opencode).lnk"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
SectionEnd
