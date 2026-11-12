

#define MyAppName "MARK LVII DIAGNOSTICO"
#define MyAppVersion "1.0.0"
#define MyAppExeName "MARK-LVII-GUI.exe"

[Setup]
AppId={{C15B8B90-42C1-4F71-9B3D-6E5A1D0F7C22}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\MARK LVII Diagnostico
DefaultGroupName=MARK LVII Diagnostico
UninstallDisplayIcon={app}\{#MyAppExeName}

; Guardar el instalador en la misma carpeta del archivo ISS
OutputDir=.
OutputBaseFilename=MARK-LVII-DIAGNOSTICO-Setup

; Configuración del instalador
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
DisableProgramGroupPage=yes

; Icono personalizado del instalador
SetupIconFile=assets\mark.ico

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"; Flags: unchecked

[Files]
; Archivos completos de MARK LVII
Source: "C:\MARKDIAG\dist-gui\MARK-LVII-GUI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; Icono personalizado
Source: "assets\mark.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Acceso directo del menú Inicio
Name: "{group}\MARK LVII DIAGNOSTICO"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\mark.ico"

; Acceso directo del escritorio
Name: "{autodesktop}\MARK LVII DIAGNOSTICO"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\mark.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Iniciar MARK LVII DIAGNOSTICO"; Flags: postinstall nowait skipifsilent

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Iniciar MARK LVII DIAGNOSTICO"; Flags: postinstall nowait skipifsilent