; Un finto installatore con le stesse pagine di quello di Steam, per provare le prove: alla fine apre da solo il programma.  makensis -DEXE=... -DUSCITA=... finto.nsi
Unicode true
!include MUI2.nsh
Name "Steam"
Caption "Steam Setup"
OutFile "${USCITA}"
InstallDir "$PROGRAMFILES\Steam"
RequestExecutionLevel admin
!define MUI_FINISHPAGE_RUN "$INSTDIR\steam.exe"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${__FILE__}"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "English"
Section
  SetShellVarContext all
  SetOutPath "$INSTDIR"
  File "/oname=steam.exe" "${EXE}"
  Sleep 4000
  CreateDirectory "$SMPROGRAMS\Steam"
  CreateShortCut "$SMPROGRAMS\Steam\Steam.lnk" "$INSTDIR\steam.exe"
SectionEnd
