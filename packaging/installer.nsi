; Instalador do Lazulify para Windows (NSIS 3, Unicode, por usuário, em português).
;
; Não compile este arquivo direto: use packaging\installer.ps1, que lê a versão em
; lazulify\__init__.py, passa os símbolos abaixo e gera o latest.yml ao lado do instalador.
;
;   /DVERSION=0.1.0       versão mostrada e gravada no Windows
;   /DVERSION4=0.1.0.0    a mesma, com quatro números, para o recurso de versão do .exe
;   /DSOURCE=<pasta>      a pasta gerada pelo PyInstaller (dist\Lazulify)
;   /DOUTFILE=<arquivo>   o instalador a gerar
;
; Este arquivo está em UTF-8 sem BOM, por isso o makensis precisa de "/INPUTCHARSET UTF8"
; (sem isso a compilação é interrompida logo abaixo, em vez de sair um instalador com os
; acentos trocados).
;
; O que o LazuliHub espera daqui (src-tauri\src\detect.rs e lib.rs):
; - acha o programa pelo DisplayName "Lazulify" na lista de aplicativos do usuário (HKCU),
;   pega a pasta em InstallLocation (ou no DisplayIcon), confere se Lazulify.exe está nela
;   e lê a versão em DisplayVersion;
; - abre o instalador baixado como num duplo clique, sem argumentos. Por isso a atualização
;   acontece pelo assistente, que já vem com a pasta da instalação anterior.
;
; Códigos de saída: 0 instalou; 1 a pessoa cancelou; 2 o instalador abortou;
; 3 o Lazulify desta pasta está aberto (nada foi alterado).
;
; Os dados da pessoa ficam em %APPDATA%\Lazulify. Nada aqui lê, grava ou apaga essa pasta.

Unicode true
ManifestDPIAware true
SetCompressor /SOLID lzma

!if "é" != "${U+E9}"
  !error "Este arquivo foi lido com a codificação errada. Compile com /INPUTCHARSET UTF8 (packaging\installer.ps1 já faz isso)."
!endif

!macro REQUIRE SYMBOL
  !ifndef ${SYMBOL}
    !error "Falta /D${SYMBOL}=... Gere o instalador com packaging\installer.ps1."
  !endif
!macroend
!insertmacro REQUIRE VERSION
!insertmacro REQUIRE VERSION4
!insertmacro REQUIRE SOURCE
!insertmacro REQUIRE OUTFILE

!define APP_NAME "Lazulify"
!define APP_EXE "Lazulify.exe"
!define APP_PUBLISHER "Lazuli Fool"
!define APP_COPYRIGHT "Copyright (C) 2026 Lazuli Fool"
!define UNINSTALL_EXE "Desinstalar.exe"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lazulify"
; A pasta que muda de uma versão para outra, e o nome que ela ganha enquanto é trocada.
!define BUNDLE_DIR "_internal"
!define OLD_BUNDLE_DIR "_internal.antigo"
!define EXIT_IN_USE 3
; No modo silencioso espera até 5 s pelo fechamento (10 tentativas de meio segundo): dá
; tempo a um Lazulify que acabou de pedir a própria atualização e ainda está saindo.
!define SILENT_TRIES 10

!define ROOT "${__FILEDIR__}\.."
!define ICON "${ROOT}\lazulify\web\icon.ico"
!define LICENSE_FILE "${ROOT}\LICENSE"

!if ! /FileExists "${SOURCE}\${APP_EXE}"
  !error "Não achei ${APP_EXE} em ${SOURCE}. Rode packaging\build.ps1 antes."
!endif
!if ! /FileExists "${SOURCE}\${BUNDLE_DIR}\*.*"
  !error "Não achei a pasta ${BUNDLE_DIR} em ${SOURCE}. Rode packaging\build.ps1 antes."
!endif

!define MSG_IN_USE "O Lazulify está aberto, ou algum arquivo dele está em uso.$\r$\n$\r$\nFeche o Lazulify e tente de novo."

Name "${APP_NAME}"
OutFile "${OUTFILE}"
BrandingText "${APP_NAME} ${VERSION}"
RequestExecutionLevel user
; Quem já instalou continua na mesma pasta; /D= vale mais que os dois.
InstallDir "$LOCALAPPDATA\Programs\${APP_NAME}"
InstallDirRegKey HKCU "${UNINSTALL_KEY}" "InstallLocation"

!include "MUI2.nsh"
!include "LogicLib.nsh"

Var Updating

; ------------------------------------------------------------------------------ páginas
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING

!define MUI_WELCOMEPAGE_TEXT "Este assistente instala o ${APP_NAME} ${VERSION} só para a sua conta do Windows, sem pedir senha de administrador.$\r$\n$\r$\nSe o ${APP_NAME} já estiver instalado, ele será atualizado. Suas configurações e seus dados ficam como estão.$\r$\n$\r$\n$_CLICK"
!insertmacro MUI_PAGE_WELCOME

!define MUI_LICENSEPAGE_TEXT_BOTTOM "O ${APP_NAME} é software livre, distribuído sob a GNU GPL versão 3 ou posterior. Se você aceita os termos da licença, clique em Eu Concordo para continuar."
!insertmacro MUI_PAGE_LICENSE "${LICENSE_FILE}"

!define MUI_PAGE_CUSTOMFUNCTION_LEAVE DirectoryLeave
!insertmacro MUI_PAGE_DIRECTORY

!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o ${APP_NAME}"
!insertmacro MUI_PAGE_FINISH

!define MUI_UNCONFIRMPAGE_TEXT_TOP "O ${APP_NAME} será removido da pasta abaixo. Suas configurações e seus dados, que ficam em %APPDATA%\${APP_NAME}, não são apagados. $_CLICK"
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "PortugueseBR"

; ---------------------------------------------------------------- dados do arquivo .exe
VIProductVersion "${VERSION4}"
VIFileVersion "${VERSION4}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "ProductName" "${APP_NAME}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "CompanyName" "${APP_PUBLISHER}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "LegalCopyright" "${APP_COPYRIGHT}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "FileDescription" "Instalador do ${APP_NAME}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "FileVersion" "${VERSION}"

; --------------------------------------------------------------- o Lazulify está aberto?
; As duas funções existem no instalador e no desinstalador (com o prefixo "un.").
!macro SHARED_FUNCTIONS UN
  ; Empilha 1 se o Lazulify.exe de $INSTDIR está em execução, senão 0. O Windows não deixa
  ; abrir para escrita um .exe que está rodando; o de outra pasta não entra na conta.
  Function ${UN}AppIsOpen
    Push $0
    ${If} ${FileExists} "$INSTDIR\${APP_EXE}"
      ClearErrors
      FileOpen $0 "$INSTDIR\${APP_EXE}" a
      ${If} ${Errors}
        StrCpy $0 1
      ${Else}
        FileClose $0
        StrCpy $0 0
      ${EndIf}
    ${Else}
      StrCpy $0 0
    ${EndIf}
    Exch $0
  FunctionEnd

  ; Só volta com o Lazulify fechado e a pasta _internal antiga já fora do caminho, com o
  ; nome _internal.antigo. Renomear a pasta falha se qualquer arquivo dela estiver aberto,
  ; então ou a troca inteira é possível ou nada é alterado. Sem isso: no assistente,
  ; pergunta de novo; no modo silencioso, espera um pouco e sai com o código EXIT_IN_USE.
  Function ${UN}SetOldFilesAside
    Push $0
    Push $1
    StrCpy $1 0
    ${Do}
      ; Resto de uma troca interrompida.
      RMDir /r "$INSTDIR\${OLD_BUNDLE_DIR}"
      Call ${UN}AppIsOpen
      Pop $0
      ${If} $0 == 0
        ${IfNot} ${FileExists} "$INSTDIR\${BUNDLE_DIR}\*.*"
          ${ExitDo}
        ${EndIf}
        ClearErrors
        Rename "$INSTDIR\${BUNDLE_DIR}" "$INSTDIR\${OLD_BUNDLE_DIR}"
        ${IfNot} ${Errors}
          ${ExitDo}
        ${EndIf}
      ${EndIf}
      ${If} ${Silent}
        IntOp $1 $1 + 1
        ${If} $1 > ${SILENT_TRIES}
          SetErrorLevel ${EXIT_IN_USE}
          Quit
        ${EndIf}
        Sleep 500
      ${ElseIf} ${Cmd} `MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "${MSG_IN_USE}" IDCANCEL`
        SetErrorLevel ${EXIT_IN_USE}
        Quit
      ${EndIf}
    ${Loop}
    Pop $1
    Pop $0
  FunctionEnd
!macroend
!insertmacro SHARED_FUNCTIONS ""
!insertmacro SHARED_FUNCTIONS "un."

; Ao sair da página da pasta: avisa antes de começar, e a pessoa continua no assistente.
Function DirectoryLeave
  ${Do}
    Call AppIsOpen
    Pop $0
    ${If} $0 == 0
      ${ExitDo}
    ${EndIf}
    ${If} ${Cmd} `MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "${MSG_IN_USE}" IDCANCEL`
      Abort
    ${EndIf}
  ${Loop}
FunctionEnd

; --------------------------------------------------------------------------- instalação
Section "${APP_NAME}" SecApp
  SectionIn RO

  ; Só mexe em arquivos antigos numa pasta que já é do Lazulify.
  StrCpy $Updating 0
  ${If} ${FileExists} "$INSTDIR\${APP_EXE}"
  ${OrIf} ${FileExists} "$INSTDIR\${UNINSTALL_EXE}"
    StrCpy $Updating 1
  ${EndIf}

  ${If} $Updating == 1
    Call SetOldFilesAside
    ; A versão anterior sai inteira antes da nova entrar. O desinstalador fica até ser
    ; regravado no fim: é ele que marca a pasta como do Lazulify se a cópia falhar.
    RMDir /r "$INSTDIR\${OLD_BUNDLE_DIR}"
    RMDir /r "$INSTDIR\licenses"
    Delete "$INSTDIR\LICENSE.txt"
    Delete "$INSTDIR\${APP_EXE}"
  ${EndIf}

  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*.*"
  WriteUninstaller "$INSTDIR\${UNINSTALL_EXE}"

  ; Atalhos. O da área de trabalho nasce na primeira instalação; numa atualização só é
  ; refeito se ainda existir, para não voltar depois que a pessoa o apagou.
  CreateShortcut "$SMPROGRAMS\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
  ${If} $Updating == 0
  ${OrIf} ${FileExists} "$DESKTOP\${APP_NAME}.lnk"
    CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
  ${EndIf}

  ; A entrada em "Aplicativos instalados", que é também onde o LazuliHub procura.
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE},0"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\${UNINSTALL_EXE}"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\${UNINSTALL_EXE}" /S'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  SectionGetSize ${SecApp} $0
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "EstimatedSize" $0
SectionEnd

; ------------------------------------------------------------------------ desinstalação
Section "Uninstall"
  Call un.SetOldFilesAside

  ; Só o que o instalador pôs; a pasta em si só sai se ficar vazia.
  RMDir /r "$INSTDIR\${OLD_BUNDLE_DIR}"
  RMDir /r "$INSTDIR\licenses"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\${APP_EXE}"
  Delete "$INSTDIR\${UNINSTALL_EXE}"
  RMDir "$INSTDIR"

  Delete "$SMPROGRAMS\${APP_NAME}.lnk"
  Delete "$DESKTOP\${APP_NAME}.lnk"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
SectionEnd
