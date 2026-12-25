Unicode True

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"

!define MULTIUSER_EXECUTIONLEVEL Highest
!define MULTIUSER_MUI
!define MULTIUSER_INSTALLMODE_DEFAULT_CURRENTUSER
!define MULTIUSER_INSTALLMODE_COMMANDLINE
!define MULTIUSER_INSTALLMODE_INSTDIR "cbcbox"
!define MULTIUSER_INSTALLMODE_FUNCTION PreserveCommandLineInstallDir
!define MULTIUSER_USE_PROGRAMFILES64
!include "MultiUser.nsh"

!define APPKEY "Software\cbcbox"
!define UNINSTALLKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\cbcbox"

Var CommandLineInstallDir

Name "CBC Box ${APP_VERSION}"
OutFile "${OUTPUT_FILE}"
SetCompressor /SOLID lzma

!define MUI_ABORTWARNING
!define MUI_LICENSEPAGE_RADIOBUTTONS
!define MUI_LICENSEPAGE_TEXT_TOP "Please review the applicable component licenses before installing CBC Box."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${LICENSE_FILE}"
!insertmacro MULTIUSER_PAGE_INSTALLMODE
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function PreserveCommandLineInstallDir
  ${If} $CommandLineInstallDir != ""
    StrCpy $INSTDIR $CommandLineInstallDir
  ${EndIf}
FunctionEnd

Function .onInit
  ${IfNot} ${RunningX64}
    IfSilent +2
    MessageBox MB_OK|MB_ICONSTOP "CBC Box requires 64-bit Windows."
    SetErrorLevel 1
    Quit
  ${EndIf}
  SetRegView 64
  StrCpy $CommandLineInstallDir $INSTDIR
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/AllUsers" $1
  ${IfNot} ${Errors}
    UserInfo::GetAccountType
    Pop $1
    ${If} $1 != "Admin"
    ${AndIf} $1 != "Power"
      IfSilent +2
      MessageBox MB_OK|MB_ICONSTOP "Administrator privileges are required for a system-wide installation."
      SetErrorLevel 1
      Quit
    ${EndIf}
  ${EndIf}
  !insertmacro MULTIUSER_INIT
  IfSilent 0 done
    ${GetParameters} $0
    ClearErrors
    ${GetOptions} $0 "/ACCEPTLICENSE" $1
    ${If} ${Errors}
      SetErrorLevel 1
      Quit
    ${EndIf}
  done:
FunctionEnd

Section "CBC Box"
  ReadRegStr $2 SHCTX "${APPKEY}" "InstallDir"
  ${If} $2 != ""
    IfSilent +2
    MessageBox MB_OK|MB_ICONSTOP "CBC Box is already installed in this scope. Uninstall it before installing another version."
    SetErrorLevel 1
    Abort
  ${EndIf}
  ${If} $MultiUser.InstallMode == "AllUsers"
    ReadRegStr $0 HKCU "${APPKEY}" "InstallDir"
    StrCpy $1 "/AllUsers"
  ${Else}
    ReadRegStr $0 HKLM "${APPKEY}" "InstallDir"
    StrCpy $1 "/CurrentUser"
  ${EndIf}
  ${If} $0 != ""
  ${AndIf} $0 == $INSTDIR
    IfSilent +2
    MessageBox MB_OK|MB_ICONSTOP "The other installation scope already uses this directory. Choose a different directory."
    SetErrorLevel 1
    Abort
  ${EndIf}
  IfFileExists "$INSTDIR\." 0 directory_empty
    IfSilent +2
    MessageBox MB_OK|MB_ICONSTOP "Choose a new installation directory to avoid overwriting existing files."
    SetErrorLevel 1
    Abort
  directory_empty:

  SetOutPath "$INSTDIR"
  ClearErrors
  File /r "${PAYLOAD_GLOB}"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  ${If} ${Errors}
    IfSilent +2
    MessageBox MB_OK|MB_ICONSTOP "Failed to write the installation or uninstaller."
    SetErrorLevel 1
    Abort
  ${EndIf}

  ClearErrors
  WriteRegStr SHCTX "${APPKEY}" "InstallDir" "$INSTDIR"
  ${If} ${Errors}
    IfSilent +2
    MessageBox MB_OK|MB_ICONSTOP "Failed to register CBC Box. Remove the installation files from $INSTDIR manually."
    SetErrorLevel 1
    Abort
  ${EndIf}
  ClearErrors
  WriteRegStr SHCTX "${UNINSTALLKEY}" "DisplayName" "CBC Box ${APP_VERSION}"
  WriteRegStr SHCTX "${UNINSTALLKEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr SHCTX "${UNINSTALLKEY}" "Publisher" "cbcbox contributors"
  WriteRegStr SHCTX "${UNINSTALLKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr SHCTX "${UNINSTALLKEY}" "UninstallString" '$\"$INSTDIR\uninstall.exe$\" $1'
  WriteRegStr SHCTX "${UNINSTALLKEY}" "QuietUninstallString" '$\"$INSTDIR\uninstall.exe$\" /S $1'
  WriteRegDWORD SHCTX "${UNINSTALLKEY}" "NoModify" 1
  WriteRegDWORD SHCTX "${UNINSTALLKEY}" "NoRepair" 1
  ${If} ${Errors}
    IfSilent +2
    MessageBox MB_OK|MB_ICONSTOP "Failed to register CBC Box. Run the uninstaller in the installation directory to remove it."
    SetErrorLevel 1
    Abort
  ${EndIf}

  ClearErrors
  CreateDirectory "$SMPROGRAMS\CBC Box"
  CreateShortcut "$SMPROGRAMS\CBC Box\CBC Solver.lnk" \
    "$WINDIR\System32\cmd.exe" '/K $\"$\"$INSTDIR\generic\bin\cbc.exe$\"$\"'
  CreateShortcut "$SMPROGRAMS\CBC Box\CBC Parameter Reference.lnk" \
    "$INSTDIR\generic\share\doc\cbcbox\cbc-parameters.pdf"
  CreateShortcut "$SMPROGRAMS\CBC Box\Uninstall CBC Box.lnk" \
    "$INSTDIR\uninstall.exe" "$1"
  ${If} ${Errors}
    IfSilent +2
    MessageBox MB_OK|MB_ICONSTOP "Failed to create the Start menu shortcuts."
    SetErrorLevel 1
    Abort
  ${EndIf}
SectionEnd

Function un.onInit
  SetRegView 64
  ${un.GetParameters} $0
  ClearErrors
  ${un.GetOptions} $0 "/AllUsers" $1
  ${IfNot} ${Errors}
    UserInfo::GetAccountType
    Pop $1
    ${If} $1 != "Admin"
    ${AndIf} $1 != "Power"
      IfSilent +2
      MessageBox MB_OK|MB_ICONSTOP "Administrator privileges are required to uninstall the system-wide installation."
      SetErrorLevel 1
      Quit
    ${EndIf}
  ${EndIf}
  !insertmacro MULTIUSER_UNINIT
  ReadRegStr $0 HKLM "${APPKEY}" "InstallDir"
  ${If} $0 != ""
  ${AndIf} $0 == $INSTDIR
    ${If} $MultiUser.Privileges != "Admin"
      IfSilent +2
      MessageBox MB_OK|MB_ICONSTOP "Administrator privileges are required to uninstall the system-wide installation."
      SetErrorLevel 1
      Quit
    ${EndIf}
    Call un.MultiUser.InstallMode.AllUsers
  ${Else}
    ReadRegStr $0 HKCU "${APPKEY}" "InstallDir"
    ${If} $0 == ""
    ${OrIf} $0 != $INSTDIR
      IfSilent +2
      MessageBox MB_OK|MB_ICONSTOP "This installation is not registered for the current user or this computer."
      SetErrorLevel 1
      Quit
    ${EndIf}
    Call un.MultiUser.InstallMode.CurrentUser
  ${EndIf}
FunctionEnd

Section "Uninstall"
  Delete "$SMPROGRAMS\CBC Box\CBC Solver.lnk"
  Delete "$SMPROGRAMS\CBC Box\CBC Parameter Reference.lnk"
  Delete "$SMPROGRAMS\CBC Box\Uninstall CBC Box.lnk"
  RMDir "$SMPROGRAMS\CBC Box"
  !include "${UNINSTALL_LIST}"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey SHCTX "${UNINSTALLKEY}"
  DeleteRegKey SHCTX "${APPKEY}"
SectionEnd
