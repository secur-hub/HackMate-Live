; Installatore di prova: finestra con la barra, nessuna domanda. Argomenti: NOME, EXE, USCITA, TIPO (estensione del documento), LENTO (millisecondi, facoltativo),
; APRE (facoltativo): alla fine apre il programma, come «Avvia adesso»
; RESTA (facoltativo): un programma senza finestre che si lascia acceso due volte, con un nome suo e con quello di un programma di Windows
Unicode true
Name "${NOME}"
OutFile "${USCITA}"
InstallDir "$PROGRAMFILES64\${NOME}"
RequestExecutionLevel admin
AutoCloseWindow true
Icon "${ICONA}"
Page instfiles
UninstPage instfiles
!define V "Software\Microsoft\Windows\CurrentVersion\Uninstall\${NOME}"
Section
  SetShellVarContext all
  SetRegView 64
  SetOutPath "$INSTDIR"
  File "/oname=programma.exe" "${EXE}"
  FileOpen $0 "$INSTDIR\leggimi.txt" w
  FileWrite $0 "prova"
  FileClose $0
!ifdef RESTA
  File "/oname=vicino orologio.exe" "${RESTA}"
  File "/oname=lsass.exe" "${RESTA}"
  Exec '"$INSTDIR\vicino orologio.exe"'
  Exec '"$INSTDIR\lsass.exe"'
!endif
!ifdef LENTO
  Sleep ${LENTO}
!endif
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKLM "${V}" "DisplayName" "${NOME}"
  WriteRegStr HKLM "${V}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM "${V}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCR ".${TIPO}" "" "Prova.${TIPO}"
  WriteRegStr HKCR "Prova.${TIPO}\shell\open\command" "" '"$INSTDIR\programma.exe" "%1"'
  CreateDirectory "$SMPROGRAMS\${NOME}"
  CreateShortCut "$SMPROGRAMS\${NOME}\${NOME}.lnk" "$INSTDIR\programma.exe" "/avviato da qui"
  CreateShortCut "$SMPROGRAMS\${NOME}\Disinstalla ${NOME}.lnk" "$INSTDIR\uninstall.exe"
  CreateShortCut "$SMPROGRAMS\${NOME}\Leggimi.lnk" "$INSTDIR\leggimi.txt"
  SetShellVarContext current
  CreateShortCut "$DESKTOP\${NOME}.lnk" "$INSTDIR\programma.exe" "/avviato da qui"
!ifdef APRE
  Exec '"$INSTDIR\programma.exe"'
!endif
SectionEnd
Section un.
  SetAutoClose true
  SetShellVarContext all
  SetRegView 64
  Delete "$INSTDIR\programma.exe"
  Delete "$INSTDIR\leggimi.txt"
  Delete "$INSTDIR\avvii.txt"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  RMDir /r "$SMPROGRAMS\${NOME}"
  DeleteRegKey HKLM "${V}"
  DeleteRegKey HKCR ".${TIPO}"
  DeleteRegKey HKCR "Prova.${TIPO}"
  SetShellVarContext current
  Delete "$DESKTOP\${NOME}.lnk"
SectionEnd
