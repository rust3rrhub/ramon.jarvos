

#define MyAppName "MARK LVII"
#define MyAppVersion "1.0.0"
#define MyAppExeName "MARK-LVII.exe"

[Setup]
AppId={{A72F4D91-6B83-4C2E-9F15-7D8A31B62E40}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\MARK LVII
DefaultGroupName=MARK LVII
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputDir=.
OutputBaseFilename=MARK-LVII-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
DisableProgramGroupPage=yes
SetupIconFile=assets\mark.ico

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"; Flags: unchecked

[Files]
Source: "C:\MARKBUILD\dist\MARK-LVII\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "assets\mark.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\MARK LVII"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\mark.ico"
Name: "{autodesktop}\MARK LVII"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\mark.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Iniciar MARK LVII"; Flags: postinstall nowait skipifsilent
