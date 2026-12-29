; Un finto Office: programmi nostri con gli stessi nomi, posti, collegamenti, tipi di file, servizio e librerie di quello vero. Argomenti: DA, USCITA
Unicode true
!include x64.nsh
Name "Office finto"
OutFile "${USCITA}"
RequestExecutionLevel admin
AutoCloseWindow true
Page instfiles
!define O "$PROGRAMFILES64\Microsoft Office\root\Office16"
!define T "$COMMONFILES64\microsoft shared\ClickToRun"
!define V "Software\Microsoft\Windows\CurrentVersion\Uninstall\O365ProPlusRetail - it-it"
!macro libreria DOVE TESTO
  FileOpen $0 "${DOVE}" w
  FileWrite $0 "MZ ${TESTO}"
  FileClose $0
!macroend
!macro programma EXE NOME TIPO CLASSE
  File "/oname=${EXE}.EXE" "${DA}\${EXE}.exe"
  CreateShortCut "$SMPROGRAMS\${NOME}.lnk" "${O}\${EXE}.EXE" "" "${O}\${EXE}.EXE" 0
  WriteRegStr HKLM "Software\Classes\.${TIPO}" "" "${CLASSE}"
  WriteRegStr HKLM "Software\Classes\${CLASSE}\shell\Open\command" "" '"$PROGRAMFILES64\Microsoft Office\Root\Office16\${EXE}.EXE" /n "%1" /o "%u"'
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\App Paths\${EXE}.EXE" "" "${O}\${EXE}.EXE"
!macroend
Section
  SetShellVarContext all
  SetRegView 64
  SetOutPath "${T}"
  File "/oname=OfficeClickToRun.exe" "${DA}\servizio.exe"
  !insertmacro libreria "${T}\AppvIsvSubsystems64.dll" "appv uno"
  !insertmacro libreria "${T}\AppvIsvStream64.dll" "appv due"
  !insertmacro libreria "${T}\C2R64.dll" "c2r uno"
  !insertmacro libreria "${T}\C2RUI.it-it.dll" "da non copiare"
  SetOutPath "${O}"
  !insertmacro programma WINWORD Word docx Word.Document.12
  !insertmacro programma EXCEL Excel xlsx Excel.Sheet.12
  !insertmacro programma POWERPNT PowerPoint pptx PowerPoint.Show.12
  ; un file di Windows sostituito dall'installatore: «Ripara» non deve rimettere quello di Wine
  ${DisableX64FSRedirection}
  !insertmacro libreria "$WINDIR\system32\msvcp140.dll" "messo da Office"
  ${EnableX64FSRedirection}
  !insertmacro libreria "$WINDIR\syswow64\msvcp140.dll" "messo da Office"
  WriteRegStr HKLM "${V}" "DisplayName" "Microsoft 365 Apps, finto"
  WriteRegStr HKLM "${V}" "InstallLocation" "$PROGRAMFILES64\Microsoft Office"
  WriteRegStr HKLM "${V}" "UninstallString" '"${T}\OfficeClickToRun.exe" scenario=install scenariosubtype=ARP sourcetype=None productstoremove=O365ProPlusRetail.16_it-it_x-none culture=it-it version.16=16.0'
  ExecWait '"${T}\OfficeClickToRun.exe" /installa'
  Sleep 6000
SectionEnd
